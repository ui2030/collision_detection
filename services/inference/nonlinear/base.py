"""
File: services/inference/nonlinear/base.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Predictor — 미래 위치를 예측하는 모든 구현이 따라야 할 Protocol.
LinearPredictor (직선), IMMPredictor (commit 2 에서 추가) 가 이 인터페이스를 구현.

왜 Protocol 인가 (Why structural typing)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ABC (abstract base class) 대신 typing.Protocol 사용:
- 상속 관계 강제 없음 — duck typing 기반.
- 구현체가 Predictor 를 import 할 필요 없음 (순환 의존 방지).
- mypy 가 정적으로 인터페이스 일치 검사.
- 테스트에서 fake Predictor 만들 때 mock 라이브러리 없이 그냥 클래스 하나 정의로 끝.

단위 체계 — 단위 혼동이 이 모듈의 가장 큰 리스크
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
좌표/속도: 픽셀 단위. vx/vy 는 px/frame (BoT-SORT Kalman 출력 그대로).
horizon (seconds 인자): 초 단위. 내부에서 fps 로 frame_offset 변환.
즉, 단위 변환은 이 인터페이스의 구현체 내부에서 1회만 수행 — 호출자는 항상 초만 본다.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/linear_predictor.py ← Protocol 구현 1: 기존 직선 외삽 wrap
- services/inference/extrapolation.py              ← LinearPredictor 가 호출하는 원 함수
- services/inference/schemas.py                    ← PredictedPoint 반환 타입
- handoff_nonlinear.md §1.4                        ← horizon 결정 근거
"""

from __future__ import annotations

from typing import Protocol

from schemas import PredictedPoint

# 기본 horizon — 기존 compute_predicted_path 동작과 동일 (1초/2초).
# IMM 도입 시 (commit 2~3) 호출자가 더 dense 한 horizon
# (0.25, 0.5, ..., 3.0) 을 명시적으로 넘겨 사용. 인터페이스 자체는 호환.
DEFAULT_HORIZON_SEC: tuple[float, ...] = (1.0, 2.0)


class Predictor(Protocol):
    """미래 위치 예측기의 공통 인터페이스 (Protocol).

    구현체는 이 메서드 시그니처만 맞추면 됨 — Predictor 를 import / 상속할 필요 없음.

    상태성 (Stateless vs Stateful)
    ────────────────────────────────────────────────────────────────────────
    - LinearPredictor: stateless. track_id 무시. 매 호출마다 (cx,cy,vx,vy) 만으로 계산.
    - IMMPredictor    : stateful.  track_id 별 EKF 상태 보관, 매 호출 시 갱신 후 예측.
    인터페이스가 track_id 를 받는 이유는 후자를 가능하게 하기 위함.
    """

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
        """현재 관측값을 받아 N 초 후 위치들을 예측해서 반환.

        인자:
            track_id: 추적 객체 ID. stateful 구현이 객체별 상태 키로 사용.
                      stateless 구현 (LinearPredictor) 은 무시.
            cx, cy:   현재 track 중심 좌표 (픽셀).
            vx, vy:   BoT-SORT Kalman state — px/frame.
            fps:      영상 fps. seconds → frame_offset 변환에만 사용.
            seconds:  예측할 미래 시점들 (초). 기본 (1.0, 2.0) — 기존 동작 동일.

        반환:
            PredictedPoint 리스트. 정지 트랙 등으로 예측 불가 시 빈 리스트.
            frame_offset 은 1 이상의 정수 (스키마 제약).
        """
        ...
