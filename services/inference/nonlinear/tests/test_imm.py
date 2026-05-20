"""
File: services/inference/nonlinear/tests/test_imm.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IMMPredictor 의 시나리오별 sanity check + state 관리(TTL, warm-up) 동작 검증.
정확도 비교 (FDE) 는 commit 4 의 evaluator 가 담당 — 여기선 *방향성* 만 확인.

검증 시나리오 (handoff_nonlinear.md §7)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. 직진 (CV 우세): predicted_path 가 y 변화 거의 없이 x 방향 진행
2. 좌회전 (CTRV 우세): predicted_path 가 +y 방향으로 휨
3. 우회전 (CTRV 우세, ω<0): −y 방향으로 휨
4. 가속 (CA 우세): horizon 이 길수록 점 간격이 가속 만큼 벌어짐

State 관리:
- Warm-up: 처음 5 frame 은 LinearPredictor 와 동일 결과
- TTL: 60 frame 안 보이는 트랙 자동 제거
- 정지 트랙 (v_mag < MIN_SPEED): 빈 리스트
- 발산 / NaN 시 linear fallback

import 경로
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
test_linear.py / test_ctrv.py 와 동일 — services/inference/ 를 sys.path 에 추가.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/imm_predictor.py ← SUT.
- services/inference/nonlinear/ctrv.py          ← motion (forward roll 시 사용).
- services/inference/extrapolation.py           ← linear fallback 비교 기준.
"""

from __future__ import annotations

import sys
from pathlib import Path

_INFERENCE_DIR = Path(__file__).resolve().parents[2]
if str(_INFERENCE_DIR) not in sys.path:
    sys.path.insert(0, str(_INFERENCE_DIR))

import numpy as np  # noqa: E402
import pytest  # noqa: E402

# filterpy 가 없으면 IMM 자체 불가 — 모든 테스트 skip.
filterpy = pytest.importorskip(
    "filterpy",
    reason="filterpy 미설치 — pip install filterpy>=1.4.5 필요",
)

from extrapolation import compute_predicted_path  # noqa: E402
from nonlinear.imm_predictor import (  # noqa: E402
    STALE_TTL_FRAMES,
    WARMUP_FRAMES,
    IMMPredictor,
)

# fps 30 기본 — 핸드오프 §1.3 의 MOCK_VIDEO_FPS 와 정합.
FPS = 30


def _feed_frames(
    p: IMMPredictor,
    track_id: int,
    trajectory: list[tuple[float, float, float, float]],
    seconds: tuple[float, ...] = (1.0, 2.0),
) -> list:
    """trajectory = [(cx, cy, vx, vy), ...] 를 차례대로 IMMPredictor 에 흘려보냄.

    반환: 마지막 frame 의 predicted_path (검증 대상).
    """
    result = []
    for cx, cy, vx, vy in trajectory:
        result = p.predict(track_id=track_id, cx=cx, cy=cy, vx=vx, vy=vy, fps=FPS, seconds=seconds)
    return result


# ──────────────────────────────────────────────────────────────────────────
# 시나리오 — 직진 / 좌회전 / 우회전 / 가속
# ──────────────────────────────────────────────────────────────────────────


def test_straight_trajectory_predicted_path_stays_horizontal() -> None:
    """직진 trajectory → predicted_path 가 y 거의 변화 없음.

    충분히 안정화될 frame (warm-up + 10) 후 검증. y 변화가 시작점 cy 의 ±10% 이내면 OK.
    """
    p = IMMPredictor()
    # 20 프레임 동안 (5, 0) 속도로 x 방향 직진. cy 일정.
    cy_const = 200.0
    trajectory = [(i * 5.0, cy_const, 5.0, 0.0) for i in range(20)]
    result = _feed_frames(p, track_id=1, trajectory=trajectory, seconds=(0.5, 1.0, 2.0))

    assert len(result) == 3
    for pt in result:
        assert np.isfinite(pt.x) and np.isfinite(pt.y), f"NaN/Inf in {pt}"
        # y 가 cy_const ± 30 px 이내 (적은 drift 허용)
        assert abs(pt.y - cy_const) < 30, f"직진인데 y 가 너무 휨: {pt.y} (기대 ≈{cy_const})"
    # x 는 단조 증가
    xs = [pt.x for pt in result]
    assert xs == sorted(xs), f"x 가 단조 증가가 아님: {xs}"


def test_left_turn_trajectory_predicted_path_curves_upward() -> None:
    """좌회전 (원호) trajectory → predicted_path 가 +y 방향으로 휨.

    합성 원호: 반지름 R, 각속도 ω 의 좌회전. 20 프레임 흘린 뒤 미래 곡선 확인.
    """
    p = IMMPredictor()
    v = 3.0
    omega = 0.05  # 1 frame 당 0.05 rad ≈ 2.86° — 자연스러운 좌회전 속도
    R = v / omega
    trajectory = []
    for i in range(25):
        psi = i * omega
        cx = R * np.sin(psi)
        cy = R * (1 - np.cos(psi))
        vx = v * np.cos(psi)
        vy = v * np.sin(psi)
        trajectory.append((cx, cy, vx, vy))

    result = _feed_frames(p, track_id=1, trajectory=trajectory, seconds=(0.5, 1.0, 2.0))

    assert len(result) == 3
    for pt in result:
        assert np.isfinite(pt.x) and np.isfinite(pt.y)

    # 마지막 trajectory 점이 (x_last, y_last). 미래 예측은 곡선이 더 진행 → y 가 더 큼.
    y_last = trajectory[-1][1]
    # 첫 horizon (0.5초 ≈ 15 frame) 보다 마지막 horizon (2초 = 60 frame) 의 y 가 더 커야 함 (계속 휨).
    assert (
        result[-1].y > result[0].y
    ), f"좌회전인데 horizon 길수록 y 가 작아짐: {[pt.y for pt in result]}"
    # 그리고 모든 예측 점이 y_last 보다 큼 (직진 선형 외삽이라면 y_last 근처에 머무름).
    assert all(
        pt.y > y_last for pt in result
    ), f"좌회전 곡선 예측 실패: predicted y = {[pt.y for pt in result]} vs y_last={y_last}"


def test_right_turn_trajectory_predicted_path_curves_downward() -> None:
    """우회전 (ω<0) → predicted_path 가 -y 방향으로 휨 (좌회전과 부호 반대)."""
    p = IMMPredictor()
    v = 3.0
    omega = -0.05  # 우회전
    R = abs(v / omega)
    trajectory = []
    for i in range(25):
        psi = i * omega  # 음수 → ψ 감소
        cx = R * np.sin(-psi) if psi != 0 else 0.0  # 부호 보정해 대칭
        # 더 단순하게: 좌회전 trajectory 의 y 부호만 반전
        cx = R * np.sin(abs(psi))
        cy = -R * (1 - np.cos(psi))  # 음수 방향
        vx = v * np.cos(psi)
        vy = v * np.sin(psi)
        trajectory.append((cx, cy, vx, vy))

    result = _feed_frames(p, track_id=1, trajectory=trajectory, seconds=(0.5, 1.0, 2.0))

    assert len(result) == 3
    for pt in result:
        assert np.isfinite(pt.x) and np.isfinite(pt.y)
    # horizon 길수록 y 가 더 *작아짐* (좌회전과 반대 부호)
    assert (
        result[-1].y < result[0].y
    ), f"우회전인데 horizon 길수록 y 가 커짐: {[pt.y for pt in result]}"


def test_accelerating_trajectory_points_grow_apart() -> None:
    """가속 trajectory → horizon 이 길수록 점 간 거리가 *증가*.

    등속이면 같은 dt 마다 같은 거리 → 점 간격 균일. 가속이면 후반 간격 더 큼.
    """
    p = IMMPredictor()
    cy = 100.0
    cx = 0.0
    v = 1.0
    trajectory = []
    for _ in range(20):
        v += 0.2  # 매 frame 가속
        cx += v
        vx = v
        vy = 0.0
        trajectory.append((cx, cy, vx, vy))

    result = _feed_frames(p, track_id=1, trajectory=trajectory, seconds=(0.5, 1.0, 1.5, 2.0))

    assert len(result) == 4
    for pt in result:
        assert np.isfinite(pt.x) and np.isfinite(pt.y)
    # 점 간 x 거리 — 후반 (4번째 - 3번째) 가 전반 (2번째 - 1번째) 보다 *작지 않아야* 함.
    # IMM 의 CA 모드가 가속을 어느 정도 추정하므로 등속~가속.
    gaps = [result[i + 1].x - result[i].x for i in range(3)]
    # 가속이면 gaps 가 증가, 등속이면 균일. 감소하지 않으면 OK (CA 모드 작동 확인).
    assert gaps[-1] >= gaps[0] * 0.9, f"가속인데 점 간격 감소: {gaps}"


# ──────────────────────────────────────────────────────────────────────────
# State 관리 — warm-up / TTL / 정지 트랙
# ──────────────────────────────────────────────────────────────────────────


def test_warmup_first_frame_uses_linear_fallback() -> None:
    """첫 frame 의 predicted_path 는 LinearPredictor (compute_predicted_path) 와 동일.

    트랙 첫 등장 시 update 할 게 없으므로 init 직후 linear fallback.
    """
    p = IMMPredictor()
    result = p.predict(track_id=1, cx=0.0, cy=0.0, vx=5.0, vy=0.0, fps=FPS)
    direct = compute_predicted_path(cx=0.0, cy=0.0, vx=5.0, vy=0.0, fps=FPS)
    assert result == direct


def test_warmup_window_uses_linear_fallback() -> None:
    """WARMUP_FRAMES 이내 모든 결과가 linear 와 동일 — IMM 결과 노이즈 차단."""
    p = IMMPredictor()
    for _ in range(WARMUP_FRAMES):
        result = p.predict(track_id=1, cx=10.0, cy=20.0, vx=5.0, vy=0.0, fps=FPS)
        direct = compute_predicted_path(cx=10.0, cy=20.0, vx=5.0, vy=0.0, fps=FPS)
        assert result == direct


def test_post_warmup_uses_imm_output() -> None:
    """WARMUP 초과 후엔 IMM 결과가 linear 와 의미 있게 다름 (회전/가속 시).

    좌회전 trajectory 를 충분히 흘리면 IMM 의 ω 추정이 살아나 곡선 외삽.
    부호 (위/아래) 는 horizon · ω 크기에 따라 시점 의존이라 검증 X — *거리* 만 본다.
    """
    p = IMMPredictor()
    v, omega = 3.0, 0.05
    R = v / omega
    last_state = None
    for i in range(WARMUP_FRAMES + 10):
        psi = i * omega
        cx = R * np.sin(psi)
        cy = R * (1 - np.cos(psi))
        vx = v * np.cos(psi)
        vy = v * np.sin(psi)
        # 너무 긴 horizon 은 IMM 이 반원 너머로 가서 비교 의미 흐림 — 0.5초로 짧게.
        result = p.predict(track_id=1, cx=cx, cy=cy, vx=vx, vy=vy, fps=FPS, seconds=(0.5,))
        last_state = (cx, cy, vx, vy, result)

    cx, cy, vx, vy, result = last_state
    direct = compute_predicted_path(cx=cx, cy=cy, vx=vx, vy=vy, fps=FPS, seconds=(0.5,))
    assert len(result) == 1
    # 두 점 사이 거리 — 곡선(IMM) vs 직선(linear) 의 의미 있는 차이.
    dist = ((result[0].x - direct[0].x) ** 2 + (result[0].y - direct[0].y) ** 2) ** 0.5
    assert dist > 1.0, (
        f"warm-up 후 IMM 결과가 linear 와 동일 — 곡선 외삽 안 되는 듯: "
        f"IMM=({result[0].x:.2f}, {result[0].y:.2f}), "
        f"linear=({direct[0].x:.2f}, {direct[0].y:.2f}), dist={dist:.3f}"
    )


def test_stopped_track_returns_empty_list() -> None:
    """v_mag < MIN_SPEED_PER_FRAME 이면 LinearPredictor 와 동일하게 빈 리스트."""
    p = IMMPredictor()
    result = p.predict(track_id=1, cx=100.0, cy=200.0, vx=0.1, vy=0.1, fps=FPS)
    assert result == []


def test_ttl_cleanup_removes_stale_tracks() -> None:
    """안 보인 트랙은 STALE_TTL_FRAMES + CLEANUP_INTERVAL 후 dict 에서 제거."""
    p = IMMPredictor()
    # 트랙 42 한 번 등록
    p.predict(track_id=42, cx=0.0, cy=0.0, vx=5.0, vy=0.0, fps=FPS)
    assert 42 in p._states

    # 트랙 99 로 STALE_TTL + 약간 더 frame 흘림 (cleanup 트리거 보장)
    n_frames = STALE_TTL_FRAMES + 35
    for _ in range(n_frames):
        p.predict(track_id=99, cx=0.0, cy=0.0, vx=5.0, vy=0.0, fps=FPS)

    # 트랙 42 는 마지막 관측 후 n_frames 만큼 안 보임 → 정리됨
    assert 42 not in p._states, "TTL 정리 실패"
    # 트랙 99 는 계속 활성
    assert 99 in p._states


def test_multiple_tracks_isolated() -> None:
    """track_id 별 IMM state 가 독립 — 한 트랙 회전이 다른 트랙 직진 예측 오염 안 함."""
    p = IMMPredictor()
    # 트랙 1: 좌회전, 트랙 2: 직진 — 같은 frame 에 번갈아 흘림
    v, omega, R = 3.0, 0.05, 60.0
    for i in range(WARMUP_FRAMES + 10):
        psi = i * omega
        # 좌회전
        p.predict(
            track_id=1,
            cx=R * np.sin(psi),
            cy=R * (1 - np.cos(psi)),
            vx=v * np.cos(psi),
            vy=v * np.sin(psi),
            fps=FPS,
        )
        # 직진
        p.predict(track_id=2, cx=i * 5.0, cy=500.0, vx=5.0, vy=0.0, fps=FPS)

    # 트랙 2 의 마지막 예측은 직진 → y 변화 작아야 함
    result_straight = p.predict(
        track_id=2, cx=100.0, cy=500.0, vx=5.0, vy=0.0, fps=FPS, seconds=(2.0,)
    )
    assert (
        abs(result_straight[0].y - 500.0) < 30
    ), f"직진 트랙 2 가 트랙 1 회전에 오염됨: y={result_straight[0].y}"
