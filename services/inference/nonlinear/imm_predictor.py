"""
File: services/inference/nonlinear/imm_predictor.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IMMPredictor — Predictor 인터페이스를 IMM (Interacting Multiple Model) 로 구현.
3 모드 (CV / CA / CTRV) 를 동시에 굴리고 베이지안 가중평균 → 직진/가속/회전 자동 분기.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- LinearPredictor (직선 외삽) 의 한계: 좌·우회전 객체의 미래 경로를 직선으로 그려서
  빗나가고, TTC/위험점수 부정확.
- 단일 CTRV 만 쓰면 직진 객체도 ω 노이즈로 미세하게 휘어짐. IMM 으로 시나리오별
  모드가 자동 우세해지면 if 분기 코드 없이 깔끔.

설계 결정 (handoff_nonlinear.md §1, §4)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1) **5d 통일 상태 (cx, cy, v, ψ, ω)** — IMM mixing 호환을 위해 모든 모드 동일 차원.
2) **3 모드 모두 동일 CTRV motion 사용** — 모드 차이는 *Q (process noise) 만*.
   - CV : σ²_v 작음, σ²_ω ≈ 0  → "변화 거의 없는 직진" 가정
   - CA : σ²_v 큼,  σ²_ω ≈ 0  → "v 크게 변할 수 있는 가속" 가정
   - CTRV: σ²_v 보통, σ²_ω 큼  → "ω 가 변할 수 있는 회전" 가정
   같은 운동방정식 + 다른 노이즈 분포 = 다른 likelihood = IMM 자동 가중.
   (수학적 정당성: docs/learning/27-filterpy-imm-ekf-api.md §4.5)
3) **초기 상태**: psi = atan2(vy, vx), v = |v|, ω = 0. BoT-SORT 의 vx/vy 가 출처.
4) **Warm-up**: 처음 WARMUP_FRAMES (5) 프레임은 IMM 결과 신뢰 어려움 →
   linear fallback (LinearPredictor 와 동일 결과).
5) **TTL**: 60 프레임 동안 안 보인 트랙의 IMM state 제거 (메모리 누수 방지).
   ID switch 시 이전 state 가 누적되는 것도 자연스럽게 해결.
6) **NaN 방어**: IMM 사이클에서 LinAlgError 발생 또는 imm.x 가 NaN/Inf 면 linear fallback.

filterpy IMM 한계와 우회
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
filterpy 의 ExtendedKalmanFilter.predict() 는 x = F·x 라 비선형엔 부적합.
→ _CTRVFilter 가 ExtendedKalmanFilter 를 상속하면서 predict() 를 override 해
   ctrv_motion (비선형) 으로 x 전파 + F·P·Fᵀ + Q 로 P 전파.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/base.py    ← Predictor Protocol.
- services/inference/nonlinear/ctrv.py    ← motion / Jacobian / measurement 함수.
- services/inference/extrapolation.py     ← linear fallback (compute_predicted_path).
- services/inference/nonlinear/tests/test_imm.py ← 시나리오 sanity check.
- docs/learning/27-filterpy-imm-ekf-api.md ← filterpy IMM 의미.
- docs/learning/28-yaw-rate-omega-explained.md ← ω 가 들어가는 이유.
- handoff_nonlinear.md §1, §4, §6 ← 설계 결정 + 리스크.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from extrapolation import MIN_SPEED_PER_FRAME, compute_predicted_path
from filterpy.kalman import ExtendedKalmanFilter, IMMEstimator
from schemas import PredictedPoint

from .base import DEFAULT_HORIZON_SEC
from .ctrv import (
    DEFAULT_P_DIAG,
    DEFAULT_R_DIAG,
    H_jacobian,
    Hx,
    ctrv_jacobian_F,
    ctrv_motion,
)

# ────────────────────────────────────────────────────────────────────────────
# IMM 모드별 Q (process noise) — 같은 motion, 다른 noise 분포
# ────────────────────────────────────────────────────────────────────────────
# 모든 모드 동일 5d 상태 (cx, cy, v, ψ, ω). Q diag 의 의미:
#   [σ²_cx, σ²_cy, σ²_v, σ²_ψ, σ²_ω]
# 핸드오프 §4 의 기본값을 베이스로 모드별 조정. 실측 후 튜닝 대상.

# CV (Constant Velocity) — "변화 거의 없는 직진"
# v 노이즈 작게 (가속 안 함), ω 노이즈 매우 작게 (회전 안 함).
Q_CV: tuple[float, float, float, float, float] = (0.1, 0.1, 0.1, 0.01, 0.0001)

# CA (Constant Acceleration) — "v 가 변할 수 있는 가속"
# v 노이즈 크게 (실제로는 v 가 자유롭게 변함), ω 는 여전히 작음.
Q_CA: tuple[float, float, float, float, float] = (0.1, 0.1, 2.0, 0.01, 0.0001)

# CTRV — "ω 가 변할 수 있는 회전" — 핸드오프 §4 의 기본값.
Q_CTRV: tuple[float, float, float, float, float] = (0.1, 0.1, 0.5, 0.05, 0.05)

# ────────────────────────────────────────────────────────────────────────────
# IMM 초기 모드 확률 + 전이 확률 행렬
# ────────────────────────────────────────────────────────────────────────────
# 직진이 가장 흔하므로 CV 무겁게 — 한두 프레임으로도 likelihood 가 시나리오에 적응함.
INITIAL_MU: np.ndarray = np.array([0.6, 0.2, 0.2], dtype=float)

# 모드는 *대부분 유지* 가 자연스러움. 대각이 큰 행렬.
# M[i][j] = "지금 모드 i 에서 다음 step 모드 j 로 전환될 확률"
TRANSITION_MATRIX: np.ndarray = np.array(
    [
        [0.94, 0.03, 0.03],  # from CV
        [0.03, 0.94, 0.03],  # from CA
        [0.03, 0.03, 0.94],  # from CTRV
    ],
    dtype=float,
)

# ────────────────────────────────────────────────────────────────────────────
# State 관리 파라미터 (handoff §4)
# ────────────────────────────────────────────────────────────────────────────

# 처음 N 프레임은 IMM 신뢰 어려움 (P 가 크고 mu 가 prior 그대로) → linear fallback.
WARMUP_FRAMES: int = 5

# 안 보인 트랙의 state 보관 한계 (frame). 초과 시 dict 에서 제거.
# 60 프레임 = 30fps 기준 2초. ID switch / occlusion 복귀 시간 대비 넉넉.
STALE_TTL_FRAMES: int = 60

# 매 N frame 마다 stale 트랙 정리 — 매 frame 돌면 비용 ↑.
CLEANUP_INTERVAL: int = 30


# ────────────────────────────────────────────────────────────────────────────
# Custom EKF — filterpy 의 predict() 가 선형이라 override 필요
# ────────────────────────────────────────────────────────────────────────────


class _CTRVFilter(ExtendedKalmanFilter):
    """ExtendedKalmanFilter 의 predict() 를 비선형 CTRV motion 으로 override.

    filterpy 기본 predict(): x = F·x  (선형) ← 우리 비선형 운동방정식에 부적합.
    우리 override: x = ctrv_motion(x, dt), P = F·P·Fᵀ + Q, F = ctrv_jacobian_F(x_old, dt).

    IMMEstimator 가 각 모드의 .predict() 와 .update() 만 호출하므로 인터페이스 호환.
    """

    def __init__(
        self,
        q_diag: tuple[float, float, float, float, float],
        r_diag: tuple[float, float] = DEFAULT_R_DIAG,
        p_diag: tuple[float, float, float, float, float] = DEFAULT_P_DIAG,
    ):
        super().__init__(dim_x=5, dim_z=2)
        self.Q = np.diag(q_diag).astype(float)
        self.R = np.diag(r_diag).astype(float)
        self.P = np.diag(p_diag).astype(float)
        self.F = np.eye(5, dtype=float)  # 매 predict 시 갱신

    def predict(self, u: float = 0.0) -> None:  # noqa: ARG002 — filterpy 인터페이스
        # 1) F 는 *현재 상태* 의 Jacobian — P 전파에 사용
        f_jac = ctrv_jacobian_F(self.x, dt=1.0)
        # 2) x 는 비선형 운동방정식으로 직접 전파
        self.x = ctrv_motion(self.x, dt=1.0)
        # 3) P 는 표준 EKF 공식: F·P·Fᵀ + Q
        self.P = f_jac @ self.P @ f_jac.T + self.Q
        # 4) self.F 도 다음 update 가 참조할 수 있도록 보존
        self.F = f_jac

    def update(self, z: np.ndarray, *args: Any, **kwargs: Any) -> None:
        """filterpy IMMEstimator 가 `f.update(z)` 만 호출 → HJacobian/Hx 자동 주입.

        ExtendedKalmanFilter.update(z, HJacobian, Hx, R=None, ...) 시그니처라 HJacobian
        과 Hx 가 위치인자처럼 보이지만 kwargs 로 넘겨도 동작. IMMEstimator 가 추가
        인자를 안 넘기므로 우리가 H_jacobian/Hx 채워서 부모 호출.
        """
        kwargs.setdefault("HJacobian", H_jacobian)
        kwargs.setdefault("Hx", Hx)
        super().update(z, *args, **kwargs)


def _make_imm(initial_state: np.ndarray) -> IMMEstimator:
    """초기 상태로 3-mode IMMEstimator 생성. 트랙별 state 초기화 시 호출."""
    filters: list[Any] = []
    for q in (Q_CV, Q_CA, Q_CTRV):
        f = _CTRVFilter(q)
        f.x = initial_state.astype(float).copy()
        filters.append(f)
    return IMMEstimator(filters, INITIAL_MU.copy(), TRANSITION_MATRIX.copy())


# ────────────────────────────────────────────────────────────────────────────
# 트랙별 state
# ────────────────────────────────────────────────────────────────────────────


@dataclass
class _TrackState:
    """한 트랙의 IMM 인스턴스 + 메타 (warm-up 카운터, TTL 용 last-seen)."""

    imm: IMMEstimator
    frames_since_init: int = 0
    last_seen_frame: int = field(default=0)


# ────────────────────────────────────────────────────────────────────────────
# 헬퍼 — linear fallback + forward roll
# ────────────────────────────────────────────────────────────────────────────


def _linear_fallback(
    cx: float,
    cy: float,
    vx: float,
    vy: float,
    fps: int,
    seconds: tuple[float, ...],
) -> list[PredictedPoint]:
    """LinearPredictor 와 byte 단위 동일 결과 — extrapolation.compute_predicted_path 위임.

    호출 경로:
        1) 트랙 첫 등장 또는 정지 트랙 (MIN_SPEED_PER_FRAME 미만)
        2) WARMUP_FRAMES 이내
        3) IMM 사이클에서 LinAlgError / NaN 발생
    """
    return compute_predicted_path(cx=cx, cy=cy, vx=vx, vy=vy, fps=fps, seconds=seconds)


def _roll_forward(
    state_x: np.ndarray, fps: int, seconds: tuple[float, ...]
) -> list[PredictedPoint]:
    """IMM 가중평균 상태 x 에서 ctrv_motion 을 dt=1.0 으로 누적 적용 → horizon 포인트.

    closed-form 으로 한 번에 계산하지 않는 이유: ω·dt 가 큰 step (예: 30fps 에서 1초 = 30 frame)
    이면 1차 근사 오차 누적이 커진다. dt=1 로 frame 단위 누적이 가장 안전.
    horizon 별 frame_offset 차이만큼만 step 추가 → 중복 계산 없음.
    """
    points: list[PredictedPoint] = []
    current = state_x.astype(float).copy()
    last_frame_offset = 0
    for t in sorted(seconds):
        frame_offset = max(1, int(round(t * fps)))
        steps = frame_offset - last_frame_offset
        for _ in range(steps):
            current = ctrv_motion(current, dt=1.0)
        # PredictedPoint.frame_offset 은 ≥ 1 (스키마 제약).
        points.append(
            PredictedPoint(
                x=float(current[0]),
                y=float(current[1]),
                frame_offset=frame_offset,
            )
        )
        last_frame_offset = frame_offset
    return points


# ────────────────────────────────────────────────────────────────────────────
# 메인 클래스
# ────────────────────────────────────────────────────────────────────────────


class IMMPredictor:
    """Predictor Protocol 구현 — 트랙별 IMM state 관리 + 비선형 미래 예측.

    stateful: 같은 인스턴스를 카메라/트랙 전체가 공유. asyncio 단일 루프라 race 없음.
    track_id 별로 별도 IMM 인스턴스 보관 → 한 트랙의 회전이 다른 트랙 예측 오염 안 됨.
    """

    def __init__(self) -> None:
        self._states: dict[int, _TrackState] = {}
        # 전역 frame 카운터. 각 트랙의 last_seen 비교 기준점.
        # 매 predict() 호출마다 +1 — 실 frame 번호는 외부에서 알 수 없으므로 자체 카운트.
        self._frame_counter: int = 0

    def predict(
        self,
        track_id: int,
        cx: float,
        cy: float,
        vx: float,
        vy: float,
        fps: int,
        seconds: tuple[float, ...] = DEFAULT_HORIZON_SEC,
    ) -> list[PredictedPoint]:
        """관측 흡수 + 미래 위치 N 개 반환. Predictor Protocol 의 핵심 메서드.

        흐름:
            1) frame 카운터 ++, 주기적으로 stale 정리
            2) 트랙 첫 등장 → state 초기화 (정지 트랙이면 빈 리스트 반환)
            3) IMM predict + update (LinAlgError/NaN 발생 시 linear fallback)
            4) warm-up 동안 linear fallback
            5) 안정화된 IMM 상태로 horizon 만큼 ctrv_motion 누적 → PredictedPoint 리스트
        """
        self._frame_counter += 1
        if self._frame_counter % CLEANUP_INTERVAL == 0:
            self._cleanup_stale()

        state = self._states.get(track_id)

        # ── 트랙 첫 등장 — IMM 초기화 ─────────────────────────────────────
        if state is None:
            v_mag = (vx * vx + vy * vy) ** 0.5
            # 정지 트랙은 LinearPredictor 와 동일하게 빈 리스트 반환.
            # state 도 만들지 않음 — 다음 frame 에 v 가 살아나면 그때 init.
            if v_mag < MIN_SPEED_PER_FRAME:
                return []
            psi = float(np.arctan2(vy, vx))  # 초기 heading — BoT-SORT vx/vy 로부터
            initial_x = np.array([cx, cy, v_mag, psi, 0.0], dtype=float)
            state = _TrackState(
                imm=_make_imm(initial_x),
                frames_since_init=0,
                last_seen_frame=self._frame_counter,
            )
            self._states[track_id] = state
            # 첫 frame 은 update 할 게 없음 — 바로 linear fallback (init 상태 그대로)
            return _linear_fallback(cx, cy, vx, vy, fps, seconds)

        # ── 기존 트랙 — IMM 사이클 ───────────────────────────────────────
        state.last_seen_frame = self._frame_counter
        state.frames_since_init += 1

        try:
            state.imm.predict()
            # IMMEstimator.update(z) 는 z 만 받음 — 각 filter 의 update 가 H_jacobian/Hx 주입.
            state.imm.update(np.array([cx, cy], dtype=float))
        except (np.linalg.LinAlgError, ValueError, RuntimeError):
            # 필터 발산 — 안전한 직선 fallback (state 는 유지: 다음 frame 에 회복 가능)
            return _linear_fallback(cx, cy, vx, vy, fps, seconds)

        # warm-up: IMM 의 mu 와 P 가 안정화될 시간 부여
        if state.frames_since_init < WARMUP_FRAMES:
            return _linear_fallback(cx, cy, vx, vy, fps, seconds)

        # NaN 방어 — imm.x 가 비정상이면 fallback
        if not np.isfinite(state.imm.x).all():
            return _linear_fallback(cx, cy, vx, vy, fps, seconds)

        # IMM 가중평균 상태에서 horizon 만큼 forward roll
        return _roll_forward(state.imm.x, fps, seconds)

    def _cleanup_stale(self) -> None:
        """STALE_TTL_FRAMES 동안 안 보인 트랙의 state 제거."""
        threshold = self._frame_counter - STALE_TTL_FRAMES
        stale = [tid for tid, s in self._states.items() if s.last_seen_frame < threshold]
        for tid in stale:
            del self._states[tid]
