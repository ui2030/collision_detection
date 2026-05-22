"""
File: services/inference/schemas.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
inference 가 backend 로 push 하는 DetectionFrame 메시지 모델.
services/backend/schemas.py 의 Streaming 섹션과 1:1 미러 — 한쪽 바뀌면 양쪽 같이.

왜 별도 파일인가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
inference 컨테이너는 backend 컨테이너의 src 트리를 직접 import 하지 못한다
(Dockerfile 이 services/inference/ 만 svc/ 로 복사). 그래서 같은 모델 정의를
inference 쪽에도 둬야 Pydantic 직렬화/검증으로 backend 와 정합 보장이 된다.

이상적으로는 src/collision_detection/schemas.py 같은 공유 패키지로 끌어내야 하지만
(둘 다 src/ 는 마운트하니까), 그건 별도 PR 의 리팩터로 미룬다 — 이번엔 가장 작은
단위로 inference→backend 흐름만 살리는 게 목적.

backend 의 Batch 섹션 (CollisionEvent, VideoUploadResponse 등) 은 inference 가
사용 안 하므로 여기 미포함. Phase 6 에 inference /infer 엔드포인트가 batch 결과
반환하게 되면 그때 추가.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/server.py — rtsp_loop 가 매 frame 마다 DetectionFrame 만들어서
  backend WS (/internal/ingest) 로 push.

동기화 규칙 (When — schema 가 바뀔 때)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
schema 변경 시 세 곳을 동시 갱신:
  1. services/backend/schemas.py        (Pydantic, source of truth)
  2. services/inference/schemas.py      (이 파일 — backend 미러)
  3. services/frontend/src/types/detection.ts  (TypeScript 미러)

CI lint/test 가 잡지 못함 — 코드 리뷰에서 셋 다 묶어서 변경됐는지 확인.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/schemas.py                 ← 원본 (Streaming + Batch)
- services/frontend/src/types/detection.ts    ← TS 미러
- services/inference/server.py                ← 이 schemas 사용처 (DetectionFrame 생성)
"""

from typing import Literal

from pydantic import BaseModel, Field

# ════════════════════════════════════════════════════════════════════════════
# Streaming schemas — services/backend/schemas.py 와 1:1 미러
# ════════════════════════════════════════════════════════════════════════════
# 데이터 흐름:
#   inference (이 파일 사용)
#     → DetectionFrame.model_dump_json(exclude_none=True)
#     → ws://backend:8080/internal/ingest 로 push
#     → backend 가 fan-out
#     → frontend useDetectionStream 수신


class BBox(BaseModel):
    """객체의 bounding box. 영상 원본 해상도 기준 픽셀 좌표.

    좌표계: (0, 0) = 좌상단, x 양수 = 오른쪽, y 양수 = 아래쪽 (DOM/SVG 와 동일).
    float 인 이유: YOLO 출력이 subpixel 정밀도 → int 변환 시 정보 손실.
    """

    x: float
    y: float
    width: float
    height: float


class FrameSize(BaseModel):
    """프레임 원본 해상도 (px). bbox 좌표가 이 좌표계 기준 — frontend SVG viewBox 용."""

    w: int
    h: int


class Direction(BaseModel):
    """객체 진행방향 — DeepSORT 가 추정한 속도 벡터 (px/frame).

    초당 속도 대신 프레임당 속도를 쓰는 이유: 영상 fps 환경마다 달라서 frame 단위가 환경 무관.
    """

    vx: float
    vy: float


class PredictedPoint(BaseModel):
    """미래 시점의 예측 좌표.

    frame_offset: 현재 frame_id 로부터 +N 프레임 뒤. 1 이상.
    """

    x: float
    y: float
    frame_offset: int = Field(..., ge=1)


class Track(BaseModel):
    """DeepSORT 트래킹 결과 — 같은 객체에 시간 흘러도 같은 track_id 유지.

    risk / direction / predicted_path 가 Optional 인 이유는 backend/schemas.py 헤더 참고.
    """

    track_id: int
    class_name: str
    bbox: BBox
    direction: Direction | None = None
    confidence: float
    risk: float | None = None
    predicted_path: list[PredictedPoint] = Field(default_factory=list)
    state: Literal["active", "predict", "lost"] | None = None
    """트래커 내부 상태 — frontend 가 박스 스타일 분기에 사용.
    active=실선, predict=점선(외삽), lost=흐림(삭제 임박). None=구버전 호환 (active fallback).
    backend/schemas.py 와 동기화."""


class CollisionAlert(BaseModel):
    """두 객체 간 충돌 위험 알림 — 임계값 초과 시 발생.

    "1 이벤트 = 1 쌍" 원칙 — 3개 동시 위험 → 3 개의 CollisionAlert (쌍 단위 분해).
    """

    track_ids: tuple[int, int]
    track_classes: tuple[str, str] | None = None
    """두 객체 클래스명 (예: ("forklift", "person")) — alert 카드의 "지게차 ↔ 사람"
    표시용. track_ids 와 같은 순서. asset_id (운영번호) 와 별개 — 단순 class_name
    노출이라 자산관리 시스템 의존성 없음. backend/schemas.py 와 동기화."""
    risk: float = Field(..., ge=0.0, le=1.0)
    reason: str | None = None
    ttc_seconds: float | None = None
    predicted_point: PredictedPoint | None = None
    prediction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    distance_px: float | None = Field(default=None, ge=0.0)
    """두 객체 bbox 중심 간 현재 픽셀 거리. TTC/risk 계산의 raw 입력값을 노출.
    frontend 가 상세 설명/디버깅에 사용. backend/schemas.py 와 동기화."""


class DetectionFrame(BaseModel):
    """한 프레임의 모든 검출/추적/예측 결과 — WS 한 메시지 = 이 객체 1개.

    snapshot 패턴: 매 프레임 모든 tracks 통째로 송출. 클라이언트 재연결 시 마지막
    1개 메시지만 받아도 정확한 상태 복원 가능 → 단순함이 큰 장점.
    """

    cam_id: str = Field(
        ...,
        description="카메라 식별자 (예: 'cam-01'). inference 가 RTSP_URLS 순서대로 부여. "
        "frontend 가 cam_id 별 overlay 라우팅에 사용. backend/schemas.py 와 동기화.",
    )
    frame_id: int = Field(..., ge=0)
    timestamp: int = Field(..., description="unix epoch milliseconds (절대 시각)")
    frame_size: FrameSize = Field(
        ...,
        description="원본 해상도. bbox 좌표가 이 좌표계 기준. frontend 가 viewBox 설정에 사용.",
    )
    tracks: list[Track] = Field(default_factory=list)
    alerts: list[CollisionAlert] = Field(default_factory=list)
    ring_buffer: list[dict] | None = Field(
        default=None,
        description="충돌 에피소드 종료 프레임에만 채워지는 직전 N초 추론 결과 스냅샷 배열. "
        "각 원소: {frame_id, timestamp, tracks:[{track_id, class_name, bbox, risk, vx, vy}]}. "
        "backend/schemas.py 와 동기화.",
    )
    episode_id: str | None = Field(
        default=None,
        description="충돌 에피소드 ID (UUID4). 같은 에피소드에 속한 모든 프레임이 동일한 ID. "
        "에피소드 시작 시 server.py 의 hysteresis 머신이 생성하고 종료 전까지 매 프레임에 실어 보냄. "
        "Pydantic 모델 외 필드는 model_copy(update=...) 시 silently 버려지므로 필드 정의 필수. "
        "backend/schemas.py 와 동기화.",
    )
