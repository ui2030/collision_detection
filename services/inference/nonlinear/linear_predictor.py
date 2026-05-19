"""
File: services/inference/nonlinear/linear_predictor.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LinearPredictor — 기존 extrapolation.compute_predicted_path 의 직선 외삽을
Predictor 인터페이스로 wrap 한 얇은 어댑터. 자체 로직 없음.

왜 wrap 인가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. 기본값 (PREDICTOR=linear) 에서 기존 동작 100% 보존 — IMM 도입의 안전망.
2. compute_predicted_path 코드는 그대로 둠 — 정지 트랙 임계값 등 검증된 로직
   재구현 위험 회피. extrapolation.py 자체는 commit 1 에서 1줄도 안 건드림.
3. 인터페이스 통합 — server.py 가 분기 없이 동일 호출로 linear/imm 사용.

상태 (Statelessness)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
track_id 인자를 받지만 무시한다. 매 호출마다 (cx, cy, vx, vy) 만으로 계산하므로
인스턴스 1개를 카메라/트랙 전체가 공유해도 race 없음 (asyncio 단일 루프 환경).

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/base.py            ← Predictor Protocol (이 클래스가 구현)
- services/inference/extrapolation.py             ← 실제 외삽 로직 (compute_predicted_path)
- services/inference/nonlinear/tests/test_linear.py ← wrap 결과가 원 함수와 동일한지 검증
"""

from __future__ import annotations

from extrapolation import compute_predicted_path
from schemas import PredictedPoint

from .base import DEFAULT_HORIZON_SEC


class LinearPredictor:
    """기존 직선 외삽을 Predictor 인터페이스로 노출하는 어댑터."""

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
        # track_id 는 stateless 구현이라 무시.
        # 기존 compute_predicted_path 의 정지 트랙 임계값 / frame_offset 계산 / seconds 정렬
        # 모두 그대로 위임 — 동작 변경 0 가 commit 1 의 핵심 invariant.
        del track_id
        return compute_predicted_path(cx=cx, cy=cy, vx=vx, vy=vy, fps=fps, seconds=seconds)
