"""
File: services/inference/nonlinear/tests/test_ctrv.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ctrv.py 의 pure-function (운동 + Jacobian + EKF 헬퍼) 단독 검증.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
이 모듈의 두 핵심 리스크 (핸드오프 §6):
  1. Jacobian 부호/계수 실수 → 필터 발산.
  2. ω → 0 근방 NaN.
둘 다 합성 trajectory (직진/좌회전/우회전) 로 사전 검증 가능 — IMM 통합 이전에 잡는다.

검증 전략
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 운동방정식: 알려진 입력 → 알려진 출력 직접 비교 (직진은 손계산, 회전은 원호 위치).
- ω→0 분기: ω = 0 / ω 부동소수 노이즈 / ω = epsilon 경계에서 NaN 없음 + 직진과 연속.
- Jacobian: 유한차분 (∂f/∂x ≈ (f(x+h) − f(x−h)) / 2h) 으로 수치 미분 후 분석 미분과 비교.

import 경로 메모
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
test_linear.py 와 동일 — services/inference/ 를 sys.path 에 추가.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/ctrv.py ← SUT.
- docs/learning/28-yaw-rate-omega-explained.md ← ω 분기 의미.
- docs/learning/27-filterpy-imm-ekf-api.md ← EKF 헬퍼 사용 의도.
"""

from __future__ import annotations

import sys
from pathlib import Path

# services/inference/ 를 sys.path 에 추가 — schemas/extrapolation 과 같은 패턴.
_INFERENCE_DIR = Path(__file__).resolve().parents[2]
if str(_INFERENCE_DIR) not in sys.path:
    sys.path.insert(0, str(_INFERENCE_DIR))

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from nonlinear.ctrv import (  # noqa: E402
    H_MATRIX,
    OMEGA_EPSILON,
    H_jacobian,
    Hx,
    ctrv_jacobian_F,
    ctrv_motion,
)

# ──────────────────────────────────────────────────────────────────────────
# 운동 방정식 직접 검증 — 알려진 입력 → 알려진 출력
# ──────────────────────────────────────────────────────────────────────────


def test_motion_straight_along_x_axis() -> None:
    """ψ = 0 (오른쪽 방향), ω = 0 → 1 frame 후 x 만 +v 만큼.

    가장 단순한 sanity check. ω = 0 직진 분기 확인.
    """
    x = np.array([0.0, 0.0, 5.0, 0.0, 0.0])  # cx=0, cy=0, v=5, ψ=0, ω=0
    nxt = ctrv_motion(x, dt=1.0)
    assert nxt[0] == pytest.approx(5.0)  # x → 5
    assert nxt[1] == pytest.approx(0.0)  # y 변화 없음
    assert nxt[2] == pytest.approx(5.0)  # v 상수
    assert nxt[3] == pytest.approx(0.0)  # ψ 상수
    assert nxt[4] == pytest.approx(0.0)


def test_motion_straight_along_y_axis() -> None:
    """ψ = π/2 (위쪽), ω = 0 → 1 frame 후 y 만 +v."""
    x = np.array([0.0, 0.0, 3.0, np.pi / 2, 0.0])
    nxt = ctrv_motion(x, dt=1.0)
    assert nxt[0] == pytest.approx(0.0, abs=1e-9)
    assert nxt[1] == pytest.approx(3.0)


def test_motion_omega_epsilon_no_nan() -> None:
    """|ω| = OMEGA_EPSILON 직전/직후 모두 NaN 아닌 유한값.

    부동소수 노이즈 시나리오 — division-by-zero 회피의 핵심.
    """
    # 직진 분기 (|ω| < epsilon) 직전
    x_below = np.array([10.0, 20.0, 2.0, 0.3, OMEGA_EPSILON / 2])
    out = ctrv_motion(x_below, dt=1.0)
    assert np.isfinite(out).all(), f"|ω| < ε 에서 NaN/Inf: {out}"

    # 일반 분기 (|ω| > epsilon) 직후
    x_above = np.array([10.0, 20.0, 2.0, 0.3, OMEGA_EPSILON * 2])
    out2 = ctrv_motion(x_above, dt=1.0)
    assert np.isfinite(out2).all()

    # 두 분기의 결과가 epsilon 경계에서 연속적 (점프 없음) — 정확한 값은 다르지만 가까워야 함.
    diff = np.abs(out - out2).max()
    # epsilon = 1e-3 라 한 frame 차이 < 약간의 픽셀. 5 px 이내면 매끄럽다고 본다.
    assert diff < 5.0, f"ω 경계 점프가 너무 큼: {diff}"


def test_motion_zero_omega_exact() -> None:
    """ω 가 정확히 0 — 직진 분기로 빠져 NaN 안 나옴 (가장 위험한 케이스)."""
    x = np.array([100.0, 200.0, 2.0, np.pi / 4, 0.0])
    out = ctrv_motion(x, dt=1.0)
    assert np.isfinite(out).all()


def test_motion_quarter_turn_position() -> None:
    """v=1, ω=π/4 (rad/frame), 2 frame → ψ 가 π/4·2 = π/2 만큼 회전.

    초기 ψ=0 (오른쪽 향함), ω 양수 → 좌회전. 정확한 호 위치 손계산 후 비교.
    R = v/ω = 1/(π/4) = 4/π. 중심이 (0, R) 위에 있는 반지름 R 인 원의 호.
    """
    v = 1.0
    omega = np.pi / 4  # 1 frame 당 45도 회전
    x = np.array([0.0, 0.0, v, 0.0, omega])

    # 1 step (dt=1.0): ψ = π/4 로 회전. 위치는 (R sin π/4, R - R cos π/4) = R·(sin, 1-cos)
    R = v / omega
    expected_step1_x = R * np.sin(np.pi / 4)
    expected_step1_y = R * (1.0 - np.cos(np.pi / 4))

    nxt = ctrv_motion(x, dt=1.0)
    assert nxt[0] == pytest.approx(expected_step1_x, rel=1e-6)
    assert nxt[1] == pytest.approx(expected_step1_y, rel=1e-6)
    assert nxt[3] == pytest.approx(np.pi / 4)
    assert nxt[2] == pytest.approx(v)  # v 상수
    assert nxt[4] == pytest.approx(omega)  # ω 상수


def test_motion_right_turn_negative_omega() -> None:
    """ω < 0 → 우회전. y 가 음수 방향으로 휨 (좌회전과 반대 부호)."""
    x_left = np.array([0.0, 0.0, 1.0, 0.0, np.pi / 4])
    x_right = np.array([0.0, 0.0, 1.0, 0.0, -np.pi / 4])

    nxt_left = ctrv_motion(x_left, dt=1.0)
    nxt_right = ctrv_motion(x_right, dt=1.0)

    # x 변위는 같음 (대칭)
    assert nxt_left[0] == pytest.approx(nxt_right[0])
    # y 변위는 부호 반대
    assert nxt_left[1] == pytest.approx(-nxt_right[1])


def test_motion_full_circle_period() -> None:
    """ω 일정 → 같은 step 을 N 번 반복하면 출발점으로 돌아옴.

    R = v/ω 인 원을 그리므로 ω·T = 2π 가 되는 T frame 후 원점.
    합성 trajectory 닫힘 검증 — Jacobian/운동방정식 모두 정상이면 통과.
    """
    v = 2.0
    omega = 0.1
    x = np.array([0.0, 0.0, v, 0.0, omega])

    # 2π / omega = 약 62.83 frame. dt=0.01 의 작은 step 으로 누적해 적분 오차 줄임.
    total_frames = 2 * np.pi / omega
    n_steps = 6283
    dt = total_frames / n_steps

    state = x.copy()
    for _ in range(n_steps):
        state = ctrv_motion(state, dt=dt)

    # 한 바퀴 후 원점 근처로 복귀해야 함. 적분 오차로 정확히 0 은 아니지만 R 의 ~1% 이내.
    R = v / omega
    assert abs(state[0]) < R * 0.05, f"x 복귀 실패: {state[0]} (R={R})"
    assert abs(state[1]) < R * 0.05, f"y 복귀 실패: {state[1]} (R={R})"


# ──────────────────────────────────────────────────────────────────────────
# Jacobian — 분석 미분 vs 유한차분 수치 미분
# ──────────────────────────────────────────────────────────────────────────


def _numerical_jacobian(x: np.ndarray, dt: float, h: float = 1e-5) -> np.ndarray:
    """중앙 차분 (central difference) 으로 5×5 Jacobian 추정.

    ∂f_i/∂x_j ≈ (f(x + h·e_j)[i] − f(x − h·e_j)[i]) / (2h)
    """
    n = x.size
    J = np.zeros((n, n))
    for j in range(n):
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[j] += h
        x_minus[j] -= h
        J[:, j] = (ctrv_motion(x_plus, dt) - ctrv_motion(x_minus, dt)) / (2.0 * h)
    return J


@pytest.mark.parametrize(
    "state",
    [
        np.array([0.0, 0.0, 5.0, 0.0, 0.05]),  # 우향 약한 좌회전
        np.array([10.0, 20.0, 2.0, np.pi / 4, -0.1]),  # 대각 우회전
        np.array([100.0, 50.0, 3.0, np.pi, 0.2]),  # 좌향 좌회전
    ],
)
def test_jacobian_matches_finite_difference(state: np.ndarray) -> None:
    """분석 Jacobian 이 수치 미분과 일치 — 부호/계수 실수 즉시 탐지."""
    analytical = ctrv_jacobian_F(state, dt=1.0)
    numerical = _numerical_jacobian(state, dt=1.0)
    np.testing.assert_allclose(analytical, numerical, rtol=1e-4, atol=1e-5)


def test_jacobian_straight_branch_no_nan() -> None:
    """직진 분기 (|ω| < ε) 의 Jacobian 도 유한값 + 수치 미분과 일치.

    직진 분기 코드 경로가 ω 미분에서 0 만 채워도 위치-속도-ψ 항은 정확해야 함.
    """
    state = np.array([10.0, 20.0, 3.0, np.pi / 6, 0.0])  # ω 정확히 0
    F = ctrv_jacobian_F(state, dt=1.0)
    assert np.isfinite(F).all()

    # 직진 분기에서도 위치/속도/ψ 미분은 유한차분과 맞아야 함 (ω 컬럼은 분기 차이로 약간 다를 수 있음)
    numerical = _numerical_jacobian(state, dt=1.0, h=1e-4)
    # ω 컬럼(4) 제외하고 비교 — 분기 경계 미분은 정확히 일치 안 함 (한쪽은 직진, 다른쪽은 일반)
    np.testing.assert_allclose(F[:, :4], numerical[:, :4], rtol=1e-3, atol=1e-4)


# ──────────────────────────────────────────────────────────────────────────
# 측정 함수 + Jacobian
# ──────────────────────────────────────────────────────────────────────────


def test_Hx_returns_position_only() -> None:
    """h(x) = (cx, cy) — 상태에서 첫 두 컴포넌트만 반환."""
    x = np.array([100.0, 200.0, 5.0, 1.0, 0.1])
    z = Hx(x)
    assert z.shape == (2,)
    assert z[0] == pytest.approx(100.0)
    assert z[1] == pytest.approx(200.0)


def test_H_jacobian_is_constant() -> None:
    """H 가 상수 행렬 (h 가 선형이라). 어떤 상태에서도 동일 행렬."""
    x1 = np.array([0.0, 0.0, 0.0, 0.0, 0.0])
    x2 = np.array([1000.0, 500.0, 10.0, 3.0, -0.5])
    np.testing.assert_array_equal(H_jacobian(x1), H_MATRIX)
    np.testing.assert_array_equal(H_jacobian(x2), H_MATRIX)


def test_H_matrix_shape_and_values() -> None:
    """H 가 2×5 이고 위치만 1, 나머지는 0."""
    assert H_MATRIX.shape == (2, 5)
    expected = np.array([[1, 0, 0, 0, 0], [0, 1, 0, 0, 0]], dtype=float)
    np.testing.assert_array_equal(H_MATRIX, expected)


# ──────────────────────────────────────────────────────────────────────────
# EKF 헬퍼 — filterpy 의존성 있는 부분만 별도 (선택적 skip)
# ──────────────────────────────────────────────────────────────────────────

filterpy = pytest.importorskip(
    "filterpy",
    reason="filterpy 미설치 환경 — pip install filterpy>=1.4.5 필요",
)


def test_make_ctrv_ekf_basic_shape() -> None:
    """make_ctrv_ekf 가 5d 상태 + 2d 측정 EKF 인스턴스 정상 생성."""
    from nonlinear.ctrv import make_ctrv_ekf

    x0 = np.array([100.0, 200.0, 2.0, 0.5, 0.05])
    ekf = make_ctrv_ekf(x0)

    assert ekf.x.shape == (5,)
    assert ekf.P.shape == (5, 5)
    assert ekf.Q.shape == (5, 5)
    assert ekf.R.shape == (2, 2)
    np.testing.assert_array_equal(ekf.x, x0)


def test_make_ctrv_ekf_wrong_shape_raises() -> None:
    """initial_state shape 가 (5,) 가 아니면 ValueError."""
    from nonlinear.ctrv import make_ctrv_ekf

    with pytest.raises(ValueError, match="must be shape"):
        make_ctrv_ekf(np.array([1.0, 2.0]))


def test_ekf_one_predict_update_cycle_no_nan() -> None:
    """EKF 한 사이클 (predict + update) 후 상태가 유한값 유지.

    실제 trajectory 정확도 검증은 test_imm.py 가 하지만, 여기선 적어도 NaN 안 나는지만.
    """
    from nonlinear.ctrv import make_ctrv_ekf

    x0 = np.array([100.0, 200.0, 2.0, 0.0, 0.05])
    ekf = make_ctrv_ekf(x0)

    # filterpy EKF 의 predict() 는 x = F·x (선형) 라 우리 비선형 f(x) 와 안 맞음.
    # → x 는 ctrv_motion 으로 직접 갱신, P 는 표준 EKF 공식 F·P·Fᵀ + Q 로 수동 전파.
    dt = 1.0
    ekf.F = ctrv_jacobian_F(ekf.x, dt)
    ekf.x = ctrv_motion(ekf.x, dt)
    ekf.P = ekf.F @ ekf.P @ ekf.F.T + ekf.Q
    # 다음 측정 (실제 BoT-SORT 가 줄 박스 중심) — 약간의 노이즈 가정
    z = np.array([102.0, 200.1])
    ekf.update(z=z, HJacobian=H_jacobian, Hx=Hx)

    assert np.isfinite(ekf.x).all()
    assert np.isfinite(ekf.P).all()
