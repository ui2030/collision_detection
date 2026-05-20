"""
File: services/inference/nonlinear/ctrv.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CTRV (Constant Turn Rate and Velocity) 운동모델의 *pure-function* 구현.
- `ctrv_motion(x, dt)` : 5 차원 상태 (x, y, v, ψ, ω) 의 다음 step 위치.
- `ctrv_jacobian_F(x, dt)` : 5×5 상태 전이 Jacobian (∂f/∂x).
- `H_JACOBIAN`, `Hx` : 측정 함수 / Jacobian (x, y 만 관측).
- `make_ctrv_ekf(...)` : filterpy ExtendedKalmanFilter 인스턴스 생성 헬퍼.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CTRV 는 IMM 의 "회전 모드" 담당 (CV/CA 가 못 잡는 좌·우회전 시나리오).
filterpy 의 ExtendedKalmanFilter 는 우리에게 `f(x, dt)` 와 `F = ∂f/∂x` 를 넘기게
하는 인터페이스만 제공 — *운동 방정식 자체와 Jacobian 은 우리가 구현*.

핵심 리스크는 두 가지 (handoff_nonlinear.md §6):
  1. Jacobian 부호 실수 → 필터 발산. 자율주행 표준 공식 그대로 사용 + 합성
     trajectory 단위 테스트로 부호 검증 (tests/test_ctrv.py).
  2. ω → 0 근방에서 `v/ω` 가 ∞ → NaN → 필터 발산. `|ω| < OMEGA_EPSILON` 분기로
     직진 운동방정식으로 대체.

상태 벡터 약속 (5 차원)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    x[0] = cx      현재 중심 x 좌표 (픽셀)
    x[1] = cy      현재 중심 y 좌표 (픽셀)
    x[2] = v       속도 크기 (px/frame, ≥ 0)
    x[3] = psi     heading angle (rad, -π..π 권장; wrap 처리는 EKF 후처리에서)
    x[4] = omega   yaw rate (rad/frame, 부호 = 회전 방향)

측정 벡터: z = [cx, cy] (2 차원, 박스 중심 좌표만 관측).

단위 체계
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 시간: frame 단위. `dt` 는 step 사이 frame 수 (보통 1.0 = 1 frame).
- 거리: 픽셀.
- 각도: 라디안.
→ 호출자(imm_predictor.py)가 horizon "초" → "frame_offset" 변환을 담당.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- docs/learning/27-filterpy-imm-ekf-api.md ← filterpy EKF API 의미.
- docs/learning/28-yaw-rate-omega-explained.md ← ω 가 뭔지, ω→0 분기 의미.
- services/inference/nonlinear/imm_predictor.py ← 이 모듈 사용처 (commit 2b).
- services/inference/nonlinear/tests/test_ctrv.py ← motion / Jacobian 단독 검증.
- handoff_nonlinear.md §4, §6 ← 결정값 (epsilon, Q 초기값 등) + 리스크.
"""

from __future__ import annotations

import numpy as np

# ω → 0 근방 분기 임계값 (rad/frame).
# |ω| < OMEGA_EPSILON 이면 직진(CV) 운동방정식으로 대체 → v/ω = ∞ 회피.
# 핸드오프 §4 의 결정값. 30fps 환경에서 약 1.7°/s ≈ "거의 회전 안 함" 임계.
OMEGA_EPSILON: float = 1e-3

# Process noise Q 초기값 — diag(σ²_x, σ²_y, σ²_v, σ²_ψ, σ²_ω).
# 핸드오프 §4 의 결정값. 실측 후 튜닝 대상. CTRV 단독 사용 시.
# IMM 모드별로 별도 Q 를 두므로 imm_predictor.py 가 모드별로 다시 정의.
DEFAULT_Q_DIAG: tuple[float, float, float, float, float] = (0.1, 0.1, 0.5, 0.05, 0.05)

# Measurement noise R 초기값 — diag(σ²_x, σ²_y) (픽셀²).
# 박스 중심 좌표의 검출 노이즈 + BoT-SORT 평활화 잔차를 합한 사전 추정.
DEFAULT_R_DIAG: tuple[float, float] = (1.0, 1.0)

# 초기 공분산 P. 첫 관측 시 EKF 에 "이만큼 불확실하다" 알려주는 값.
# 위치는 ±√10 ≈ 3 px, 속도/각도/ω 는 약하게 + 정보 부족 표현.
DEFAULT_P_DIAG: tuple[float, float, float, float, float] = (10.0, 10.0, 5.0, 0.5, 0.5)

# 측정 행렬 H — z = [cx, cy] 이므로 상태에서 0,1 인덱스만 뽑음.
# 선형이라 Jacobian 도 자기 자신. 상수.
H_MATRIX: np.ndarray = np.array(
    [
        [1.0, 0.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0, 0.0],
    ],
    dtype=float,
)


def ctrv_motion(x: np.ndarray, dt: float) -> np.ndarray:
    """CTRV 운동 방정식 — 현재 상태에서 dt frame 뒤 상태 예측.

    ω 가 충분히 크면 (`|ω| ≥ OMEGA_EPSILON`):
        x'  = x + (v/ω) · (sin(ψ + ω·dt) − sin(ψ))
        y'  = y + (v/ω) · (cos(ψ) − cos(ψ + ω·dt))
        v'  = v
        ψ'  = ψ + ω·dt
        ω'  = ω

    ω 가 0 근방 (`|ω| < OMEGA_EPSILON`): 직진 운동방정식으로 분기 (v/ω 발산 회피)
        x' = x + v · cos(ψ) · dt
        y' = y + v · sin(ψ) · dt
        v', ψ', ω' 동일

    인자:
        x: shape (5,) 의 ndarray. 위 "상태 벡터 약속" 참고.
        dt: step 사이 frame 수 (float). 보통 1.0.

    반환:
        shape (5,) 의 다음 step 상태.

    관련: docs/learning/28-yaw-rate-omega-explained.md §4.
    """
    cx, cy, v, psi, omega = x[0], x[1], x[2], x[3], x[4]

    if abs(omega) < OMEGA_EPSILON:
        # 직진 분기 — ω ≈ 0 → 회전 안 함 → CV 와 동일 운동방정식
        new_cx = cx + v * np.cos(psi) * dt
        new_cy = cy + v * np.sin(psi) * dt
    else:
        # 일반 CTRV — 회전 운동
        psi_next = psi + omega * dt
        new_cx = cx + (v / omega) * (np.sin(psi_next) - np.sin(psi))
        new_cy = cy + (v / omega) * (np.cos(psi) - np.cos(psi_next))

    return np.array(
        [
            new_cx,
            new_cy,
            v,  # v 는 상수 가정 (CTRV)
            psi + omega * dt,  # heading 누적
            omega,  # ω 도 상수 가정
        ],
        dtype=float,
    )


def ctrv_jacobian_F(x: np.ndarray, dt: float) -> np.ndarray:
    """CTRV 상태 전이 Jacobian (∂f/∂x) — 5×5 행렬.

    EKF 가 매 step 이 행렬을 받아 공분산 P 를 전파.
    부호 한 줄 틀리면 필터 발산하므로 자율주행 표준 (Schubert 2008 / Probabilistic
    Robotics §7) 공식을 그대로 사용 — 직접 미분 검산 + 합성 trajectory 테스트로 검증.

    행렬 구조 (행 = ∂f_i, 열 = ∂x_j):
        f_x:   x 갱신 운동방정식
        f_y:   y 갱신
        f_v:   v 상수
        f_psi: ψ 갱신
        f_omega: ω 상수

    인자/반환: ctrv_motion 과 동일 의미 + 결과는 (5, 5) 행렬.
    """
    _, _, v, psi, omega = x[0], x[1], x[2], x[3], x[4]

    F = np.eye(5, dtype=float)

    if abs(omega) < OMEGA_EPSILON:
        # 직진 분기 — f_x = x + v·cos(ψ)·dt, f_y = y + v·sin(ψ)·dt 의 부분 미분.
        # v 항: ∂f_x/∂v = cos(ψ)·dt,  ∂f_y/∂v = sin(ψ)·dt
        F[0, 2] = np.cos(psi) * dt
        F[1, 2] = np.sin(psi) * dt
        # ψ 항: ∂f_x/∂ψ = −v·sin(ψ)·dt,  ∂f_y/∂ψ = v·cos(ψ)·dt
        F[0, 3] = -v * np.sin(psi) * dt
        F[1, 3] = v * np.cos(psi) * dt
        # ω 항: 직진 분기에선 v/ω 가 없어 ω 가 위치에 영향 X → 0 유지.
        # (단, ψ' = ψ + ω·dt 의 ω 항만 F[3,4] 에 들어감 — 아래)
    else:
        # 일반 CTRV 분기 — 매개변수 미리 계산해서 가독성 ↑
        psi_next = psi + omega * dt
        sin_p, cos_p = np.sin(psi), np.cos(psi)
        sin_pn, cos_pn = np.sin(psi_next), np.cos(psi_next)

        # ∂f_x/∂v = (1/ω) · (sin(ψ_next) − sin(ψ))
        F[0, 2] = (sin_pn - sin_p) / omega
        # ∂f_y/∂v = (1/ω) · (cos(ψ) − cos(ψ_next))
        F[1, 2] = (cos_p - cos_pn) / omega

        # ∂f_x/∂ψ = (v/ω) · (cos(ψ_next) − cos(ψ))
        F[0, 3] = (v / omega) * (cos_pn - cos_p)
        # ∂f_y/∂ψ = (v/ω) · (sin(ψ_next) − sin(ψ))
        F[1, 3] = (v / omega) * (sin_pn - sin_p)

        # ∂f_x/∂ω — 곱 미분으로 두 항:
        #   (1) ∂(v/ω)/∂ω · (sin(ψ_next) − sin(ψ)) = (−v/ω²) · (sin(ψ_next) − sin(ψ))
        #   (2) (v/ω) · ∂(sin(ψ_next))/∂ω = (v/ω) · cos(ψ_next) · dt
        F[0, 4] = (-v / (omega * omega)) * (sin_pn - sin_p) + (v / omega) * cos_pn * dt
        # ∂f_y/∂ω — 대칭적으로:
        F[1, 4] = (-v / (omega * omega)) * (cos_p - cos_pn) + (v / omega) * sin_pn * dt

    # ψ' = ψ + ω·dt → ∂f_ψ/∂ω = dt (직진/일반 공통)
    F[3, 4] = dt

    # v', ω' 는 상수라 자기 자신만 → eye(5) 의 (2,2), (4,4) = 1 그대로.
    return F


def Hx(x: np.ndarray) -> np.ndarray:
    """측정 함수 h(x) = (cx, cy). 박스 중심만 관측.

    filterpy EKF 가 update 시 `Hx(x_predicted)` 로 호출 → 측정 잔차 (z - h(x)) 계산.
    """
    return x[:2].copy()


def H_jacobian(_x: np.ndarray) -> np.ndarray:
    """측정 Jacobian ∂h/∂x — 상수 행렬 (h 가 선형이라).

    filterpy EKF.update 가 (state) 를 인자로 넘기지만 우린 무시.
    """
    return H_MATRIX


def make_ctrv_ekf(
    initial_state: np.ndarray,
    q_diag: tuple[float, float, float, float, float] = DEFAULT_Q_DIAG,
    r_diag: tuple[float, float] = DEFAULT_R_DIAG,
    p_diag: tuple[float, float, float, float, float] = DEFAULT_P_DIAG,
):
    """CTRV 운동모델을 사용하는 filterpy ExtendedKalmanFilter 인스턴스 생성.

    이 함수는 imm_predictor.py 의 IMM 구성요소로 호출. CTRV 단독 사용에도 OK.

    인자:
        initial_state: shape (5,) 의 ndarray — (cx, cy, v, psi, omega).
        q_diag, r_diag, p_diag: 각각 process / measurement / initial covariance 의 대각.

    반환:
        filterpy.kalman.ExtendedKalmanFilter — 호출자가 predict/update 직접 호출.

    사용 예 (predict + update 한 사이클):
        ekf = make_ctrv_ekf(np.array([100.0, 200.0, 2.0, 0.5, 0.05]))
        # 매 frame:
        # 1) F 를 현재 상태의 Jacobian 으로 세팅 (P 전파에 필요)
        ekf.F = ctrv_jacobian_F(ekf.x, dt=1.0)
        # 2) x 를 비선형 운동방정식으로 직접 전파 — filterpy 의 predict() 는 x = F·x (선형)
        #    이라 EKF 에는 부적합. f(x) 를 수동 적용한다.
        ekf.x = ctrv_motion(ekf.x, dt=1.0)
        # 3) P 도 표준 EKF 공식으로 직접 전파.
        ekf.P = ekf.F @ ekf.P @ ekf.F.T + ekf.Q
        # 4) 측정값 흡수 — Hx / H_jacobian 은 이 모듈 함수 그대로 넘김.
        ekf.update(z=np.array([px, py]), HJacobian=H_jacobian, Hx=Hx)
    """
    # 지연 import — filterpy 는 inference 컨테이너에만 있음. 테스트에서 우회 가능.
    from filterpy.kalman import ExtendedKalmanFilter

    if initial_state.shape != (5,):
        raise ValueError(
            f"initial_state must be shape (5,), got {initial_state.shape}. "
            "Expected (cx, cy, v, psi, omega)."
        )

    ekf = ExtendedKalmanFilter(dim_x=5, dim_z=2)
    ekf.x = initial_state.astype(float).copy()
    ekf.P = np.diag(p_diag).astype(float)
    ekf.Q = np.diag(q_diag).astype(float)
    ekf.R = np.diag(r_diag).astype(float)
    # F 는 매 step ctrv_jacobian_F 로 새로 계산 — 여기선 단위행렬 placeholder.
    ekf.F = np.eye(5, dtype=float)
    return ekf
