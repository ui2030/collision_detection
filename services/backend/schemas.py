"""
File: services/backend/schemas.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
backend 가 주고받는 모든 데이터의 형태(schema) 정의 모음. Pydantic 모델 사용.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. 타입 안전성 — 잘못된 JSON 들어오면 Pydantic 이 자동으로 422 응답.
   (예: track_id 에 문자열이 들어오면 거부)
2. 자동 문서화 — FastAPI 가 이 모델들 읽어서 http://localhost:8080/docs 에
   Swagger UI 자동 생성. 프론트 담당자가 별도 문서 없이 API 모양 파악 가능.
3. 단일 진실 원천 — frontend (TypeScript) / inference (예정) 가 모두 이
   모양과 정합돼야 함. 한쪽 바뀌면 양쪽 같이 업데이트.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/main.py     — REST 엔드포인트 응답 모델 (`response_model=...`)
- services/backend/streaming.py — WebSocket 메시지 직렬화 (frame.model_dump_json())
- services/frontend/src/types/detection.ts — TypeScript 미러. **수동 동기화 필요**.

어떤 상황 / 두 가지 다른 흐름 (When — 가장 헷갈리는 부분, 주의!)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
이 파일은 **두 가지 데이터 흐름** 의 schema 를 함께 담고 있다. 섞지 말 것.

  ┌─ Batch (REST API) ──────────────────────────────────────────────────┐
  │ 시나리오: 사용자가 mp4 업로드 → 백그라운드 분석 → 결과 폴링        │
  │ 흐름:    POST /videos → GET /videos/{id} (status="done" 될 때까지)  │
  │ 스키마:  VideoUploadResponse / VideoResultResponse / CollisionEvent │
  │ 시간:    timestamp_sec (영상 내 발생 시점, 초 단위)                  │
  └──────────────────────────────────────────────────────────────────────┘

  ┌─ Streaming (WebSocket) ─────────────────────────────────────────────┐
  │ 시나리오: 실시간 CCTV 스트림 → 매 프레임 즉시 표시                  │
  │ 흐름:    /ws/detect 구독 → 매 프레임 DetectionFrame 수신            │
  │ 스키마:  DetectionFrame / Track / CollisionAlert / BBox / Direction │
  │          / PredictedPoint                                            │
  │ 시간:    timestamp (unix epoch ms, 절대 시각)                         │
  └──────────────────────────────────────────────────────────────────────┘

두 흐름의 차이가 schema 차이를 만든다:
- Batch 는 영상 파일을 통째로 분석하므로 "영상 시작 후 N 초" 형태 시간이 자연스럽다.
- Streaming 은 실시간 카메라라 영상의 "시작" 개념이 약함 → 절대 시각 (epoch ms) 사용.

사용법 (How — 사용 예시)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WebSocket 메시지 송신 (streaming.py 등에서):

    from schemas import DetectionFrame, Track, BBox, Direction
    frame = DetectionFrame(
        frame_id=42,
        timestamp=1747800000000,
        tracks=[
            Track(
                track_id=5,
                class_name="forklift",
                bbox=BBox(x=120.0, y=80.0, width=60.0, height=90.0),
                direction=Direction(vx=2.0, vy=-1.0),
                confidence=0.92,
                risk=0.0,
                predicted_path=[],
            ),
        ],
        alerts=[],
    )
    await websocket.send_text(frame.model_dump_json())

REST 응답 (main.py 등에서):

    @app.post("/videos", response_model=VideoUploadResponse)
    def upload(): ...

설계 원칙: "이벤트 1건 = 위험 쌍 1쌍"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
지게차 A(id=5), B(id=12), C(id=7) 세 대가 동시에 가까워지면 이벤트를 3건 생성:
    (5, 12, risk=0.9)   ← A-B 쌍
    (5,  7, risk=0.7)   ← A-C 쌍
    (12, 7, risk=0.5)   ← B-C 쌍

track_ids 가 항상 2개인 이유:
    risk 는 "이 두 객체 사이의 위험도" 라 쌍으로 관리해야 점수가 의미 있음.
    3개를 한 이벤트에 묶으면 risk 를 무엇으로 정의할지 모호해짐 (3 개 중 가장
    위험한 쌍? 평균? 최소?). 쌍 단위로 쪼개면 명확.

이 원칙은 batch 의 CollisionEvent / streaming 의 CollisionAlert 둘 다 동일 적용.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/frontend/src/types/detection.ts ← TS 미러. 이 파일과 1:1 동기화.
- services/backend/main.py                 ← REST 엔드포인트 (Batch 사용)
- services/backend/streaming.py            ← WebSocket 핸들러 (Streaming 사용)
- services/inference/schemas.py            ← inference 미러 (producer 가 정의).
                                            dummy/real 양쪽 모두 inference 가 생성.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# ════════════════════════════════════════════════════════════════════════════
# Streaming schemas (실시간 WebSocket — /ws/detect)
# ════════════════════════════════════════════════════════════════════════════
# 데이터 흐름:
#   inference (YOLO + DeepSORT + 위험도 계산)
#       → DetectionFrame (한 메시지 = 한 프레임 전체 상태)
#       → backend broadcast → /ws/detect → frontend
#
# frontend 의 services/frontend/src/types/detection.ts 와 정합돼야 함.
# 한쪽 바꾸면 양쪽 반드시 같이 업데이트.


class BBox(BaseModel):
    """객체의 bounding box. 영상 원본 해상도 기준 픽셀 좌표.

    좌표계 주의:
        - 원점 (0, 0) = 영상 좌상단
        - x 양수 = 오른쪽, y 양수 = 아래쪽
        - DOM/SVG 와 동일 (수학 좌표계와 y 가 반대)

    예시 (1920x1080 영상에서):
        BBox(x=120.0, y=80.0, width=60.0, height=90.0)
        → 좌상단 (120, 80) 에서 60x90 크기 박스

    float 인 이유:
        YOLO 출력이 보통 float (subpixel 정밀도). int 로 변환하면 정보 손실.
    """

    x: float  # 좌상단 x 좌표 (px)
    y: float  # 좌상단 y 좌표 (px)
    width: float  # 박스 너비 (px)
    height: float  # 박스 높이 (px)


class FrameSize(BaseModel):
    """프레임의 원본 해상도 (픽셀 단위). bbox 좌표가 이 좌표계 기준.

    frontend 가 SVG viewBox 또는 영상 컨테이너 크기에 맞춰 박스를 그릴 때 사용.
    하드코딩 1280x720 가정 없이 카메라/영상 해상도가 다양해도 정확히 표시.

    예시:
        FrameSize(w=1920, h=1080)  # FHD
        FrameSize(w=640, h=480)    # mp4 다운샘플링 등
    """

    w: int  # frame width (px)
    h: int  # frame height (px)


class Direction(BaseModel):
    """객체 진행방향 — DeepSORT 가 추정한 속도 벡터 (px/frame).

    사용처:
        - frontend DetectionOverlay 에서 화살표로 시각화 (atan2(vy, vx) 로 각도)
        - 충돌 예측 알고리즘 입력 (두 객체의 direction 으로 TTC 계산)

    예시:
        Direction(vx=2.5, vy=-1.0)
        → 매 프레임 오른쪽으로 2.5px, 위쪽으로 1.0px 이동 중

    초당 속도가 아닌 프레임당 속도인 이유:
        영상 fps 가 환경마다 다름 (15/30/60). 프레임 단위로 다루면 fps 무관.
        "초당 몇 m" 같은 물리량 계산은 별도 calibration (px/m, fps) 필요.
    """

    vx: float  # x 방향 속도 (px/frame, 양수 = 오른쪽)
    vy: float  # y 방향 속도 (px/frame, 양수 = 아래쪽)


class PredictedPoint(BaseModel):
    """미래 시점의 예측 좌표 — Track.predicted_path 와 CollisionAlert.predicted_point 에 사용.

    frame_offset 의미:
        현재 프레임 (DetectionFrame.frame_id) 으로부터 +N 프레임 뒤.
        즉 frame_offset=10 이면 "10 프레임 후 위치 예상".
        실제 시간으로 환산하려면 영상 fps 곱하기 (예: 30fps → 333ms 후).

    예시 (Track 의 0.5초 후, 1초 후 위치 — 30fps 가정):
        Track.predicted_path = [
            PredictedPoint(x=200, y=150, frame_offset=15),  # 0.5초 후
            PredictedPoint(x=240, y=160, frame_offset=30),  # 1.0초 후
        ]
    """

    x: float
    y: float
    frame_offset: int = Field(
        ...,
        ge=1,
        description="현재 frame 으로부터 +N 프레임 뒤. 1 이상 정수.",
    )


class Track(BaseModel):
    """DeepSORT 트래킹 결과 — 같은 객체에 시간이 흘러도 같은 track_id 유지.

    YOLO 검출 (Detection) 과의 차이:
        Detection 은 단일 프레임의 "지금 보이는 것". track_id 없음.
        Track 는 시간 누적 정보 — 어제 지나간 그 차가 오늘도 같은 차임을 안다.
        → DeepSORT 가 Detection 을 받아서 track_id 를 붙이고 direction 을 계산.

    risk 가 Optional 인 이유:
        - inference 가 위험도 계산 안 한 단계에선 None
        - 임계값 미만이라 굳이 보낼 필요 없을 때 None 으로 절약 가능

    predicted_path 가 빈 리스트 가능한 이유:
        - 첫 프레임은 direction 추정 불가 → 예측도 불가 → []
        - 정지 객체 (vx, vy ≈ 0) 는 예측 의미 없음 → []
        - 단순 알고리즘 (직선 외삽) 은 1-2 점만 채워도 OK
    """

    track_id: int  # DeepSORT 가 할당한 고유 ID
    class_name: str  # YOLO 클래스명 ("person", "car", "forklift" 등)
    bbox: BBox  # 현재 프레임의 위치/크기
    direction: Direction | None = None  # 진행방향. 첫 프레임은 None.
    confidence: float  # YOLO 검출 신뢰도 (0.0 ~ 1.0)
    risk: float | None = None  # 충돌 위험도 (0.0 ~ 1.0). 없으면 None.
    predicted_path: list[PredictedPoint] = Field(
        default_factory=list,
        description="미래 N 프레임의 예측 좌표 리스트. frontend 가 점선으로 시각화.",
    )
    state: Literal["active", "predict", "lost"] | None = None
    """트래커 내부 상태 — frontend 가 박스 스타일 분기에 사용.
    active: 이번 프레임에서 YOLO 검출됨 → 실선 박스.
    predict: 검출 안 됐지만 tracker 가 위치 외삽 중 → 점선 박스 (occlusion 회복 대기).
    lost: tracker 가 곧 삭제 예정 (max_age 임박) → 투명/흐림 표시.
    None: inference 가 상태 분류 안 한 구버전 호환 — frontend 는 active 로 fallback."""


class CollisionAlert(BaseModel):
    """두 객체 간 충돌 위험 알림 — 임계값 (예: risk >= 0.5) 초과 시 발생.

    track_ids 가 tuple[int, int] 인 이유 (모듈 헤더의 "1쌍 1이벤트" 원칙 참고):
        충돌 위험은 항상 "쌍 사이의 관계" — 한 객체 단독으로는 위험도 정의 불가.
        세 객체 동시 위험은 3 개의 CollisionAlert 로 쪼개서 표현.

    예측 필드들 (ttc / predicted_point / prediction_confidence):
        - 단순 거리 기반 위험도 만 있으면 셋 다 None
        - 진행방향 외삽으로 계산하면 ttc 와 predicted_point 채울 수 있음
        - ML 기반 trajectory prediction 도입 시 prediction_confidence 도 의미 있음

    실시간 표시:
        frontend 가 alerts 받아서:
        - risk > 0.8 → 빨간 배너 + 사운드
        - predicted_point 있으면 영상 위에 ⚠ 마커
        - ttc < 2초 → 카운트다운 표시
    """

    track_ids: tuple[int, int] = Field(
        ...,
        description="충돌 위험 객체 쌍의 track_id (항상 2개).",
    )
    track_classes: tuple[str, str] | None = None
    """두 객체의 클래스명 두 개를 묶어둔 것 (예: ("forklift", "person")).
    track_ids 와 같은 순서로 들어감 — track_ids[0]=10 이면 track_classes[0] 은
    10번 트랙의 class_name (forklift/person 같은 단순 종류).

    왜 따로 두나? Track.class_name 에도 이미 있는 정보인데?
        Track.class_name 은 *그 프레임에 화면에 있는* 트랙의 종류 — 트랙이 화면에서
        사라지면 함께 사라짐. CollisionAlert.track_classes 는 *이 알림이 발생한
        그 순간* 의 종류를 알림 안에 같이 박아두는 것. 알림이 DB 에 저장되거나
        과거 이력으로 조회될 때 (= 트랙이 이미 사라진 후에도) "지게차랑 사람의
        충돌이었구나" 가 알림 자체만 봐도 보임.

    어디에 쓰나?
        - frontend 알림 카드의 "지게차 ↔ 사람" 표시
        - 지난 알림 목록 (RecentAlertsList) — 그 시점 트랙 정보 없이 카드 단독 표시
        - 통계 (forklift↔person vs forklift↔forklift 비율 등)

    asset_id (운영번호 "FK-007" 같은 영구 식별자) 와는 다른 개념 — 여긴 단순
    종류만 노출이라 자산관리 시스템 없이도 채울 수 있음.

    동기화: inference/schemas.py + frontend/src/types/detection.ts 의 같은 필드와
    항상 같은 모양 유지. 한 곳 바꾸면 세 곳 다 바꾸기."""

    risk: float = Field(..., ge=0.0, le=1.0)
    reason: str | None = None
    """위험 판단 사유. 'fast_approach' | 'collision_path' | 'sudden_stop' 등.
    None 이면 기본 임계값 초과만으로 발생한 알림."""

    ttc_seconds: float | None = None
    """Time-to-Collision (초). 현재 속도/방향 유지 시 충돌까지 남은 시간.
    None 이면 미계산 또는 평행/멀어지는 궤적 (충돌 없음)."""

    predicted_point: PredictedPoint | None = None
    """예상 충돌 지점 (영상 픽셀 좌표). None 이면 미계산.
    frontend 에서 ⚠ 아이콘 위치 결정에 사용."""

    prediction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    """예측 자체의 신뢰도. 관측 프레임 수가 적거나 궤적이 불규칙하면 낮음.
    risk 와 다른 개념: risk = '얼마나 위험한가', prediction_confidence = '예측 자체가 얼마나 정확한가'."""

    distance_px: float | None = Field(default=None, ge=0.0)
    """두 객체 bbox 중심 간 현재 픽셀 거리.
    inference 가 TTC/risk 계산 시 사용한 raw 거리값을 그대로 노출 — frontend 는
    '왜 이 알람이 위험한지' 상세 설명/디버깅에 사용.
    None: inference 가 미계산. 픽셀→실세계(미터) 환산은 카메라 캘리브레이션 이후 작업."""


class DetectionFrame(BaseModel):
    """한 프레임의 모든 검출/추적/예측 결과 — WebSocket 한 메시지 = 이 객체 1개.

    snapshot 패턴 (delta 가 아님):
        매 프레임마다 모든 tracks 를 통째로 보냄. 변화분만 보내는 delta 패턴
        보다 조금 더 무겁지만, 클라이언트 재연결 시 마지막 메시지 한 건만 받으면
        정확한 상태 복원 가능 → 단순함이 큰 장점.

    frame_id vs timestamp 둘 다 필요한 이유:
        - frame_id: 영상 내 순서 (드롭 감지, predicted_path frame_offset 기준)
        - timestamp: 절대 시각 (UI 시간 표시, 다중 카메라 동기화)

    alerts 가 tracks 안이 아닌 별도 리스트인 이유:
        - tracks 는 객체 단위, alerts 는 쌍 단위 — 단위가 다름
        - alert 가 없는 프레임이 대부분 → tracks 안에 None 으로 넣으면 낭비
        - frontend 가 alerts 만 따로 모아 배너 표시 시 효율적
    """

    cam_id: str = Field(
        ...,
        description="카메라 식별자 (예: 'cam-01', 'cam-02'). inference 가 RTSP_URLS 순서대로 부여. "
        "frontend 가 cam_id 별 overlay/DB 조회 라우팅에 사용. 한 메시지 = 한 카메라 한 프레임.",
    )
    frame_id: int = Field(..., ge=0)
    timestamp: int = Field(..., description="unix epoch milliseconds (절대 시각)")
    frame_size: FrameSize = Field(
        ...,
        description="이 프레임의 원본 해상도 (픽셀). bbox 좌표가 이 좌표계 기준. "
        "frontend 가 SVG viewBox 설정 / 화면 크기 변환에 사용. "
        "다양한 카메라/영상 해상도 대응 — 하드코딩 1280x720 가정 X.",
    )
    tracks: list[Track] = Field(default_factory=list)
    alerts: list[CollisionAlert] = Field(default_factory=list)
    ring_buffer: list[dict] | None = Field(
        default=None,
        description="충돌 알림 발생 시에만 채워지는 직전 N초 추론 결과 스냅샷 배열. "
        "각 원소: {frame_id, timestamp, tracks:[{track_id, class_name, bbox, risk, vx, vy}]}",
    )
    episode_id: str | None = Field(
        default=None,
        description="충돌 에피소드 ID (UUID4). 같은 에피소드에 속한 모든 프레임이 동일한 ID를 가짐. "
        "에피소드 시작 시 inference 가 생성하고, 종료 전까지 매 프레임에 실어 보낸다.",
    )


# ════════════════════════════════════════════════════════════════════════════
# Batch schemas (REST API — /videos 엔드포인트)
# ════════════════════════════════════════════════════════════════════════════
# 데이터 흐름:
#   사용자 mp4 업로드 → backend 가 inference 에 분석 요청 → 결과 누적
#       → 사용자가 GET /videos/{id} 폴링 → 분석 완료 시 events 목록 반환
#
# 위 streaming 과 별개의 데이터 모델 — 시간 표현 (timestamp_sec) 부터 다름.

# 영상 처리 상태. 4가지 외 값은 Pydantic 이 요청/응답 단계에서 자동 거부.
VideoStatus = Literal["queued", "processing", "done", "failed"]


class CollisionEvent(BaseModel):
    """Batch 분석에서 감지된 충돌 위험 이벤트 1건 (항상 객체 2개 쌍).

    streaming 의 CollisionAlert 와 비슷하지만:
        - timestamp 가 'sec' (영상 내 시점) — streaming 은 epoch ms
        - bbox 가 tuple[int, int, int, int] — streaming 은 BBox 객체
        - 충돌 예측 필드 없음 (batch 분석은 사후 결과만 봄)

    예시 — 영상 3.2 초 지점에서 지게차 5번과 12번 위험:
        CollisionEvent(
            timestamp_sec=3.2,
            track_ids=(5, 12),
            bbox_a=(120, 80, 60, 90),
            bbox_b=(170, 85, 55, 88),
            risk_score=0.87,
        )
    """

    timestamp_sec: float  # 영상 내 발생 시점 (초, 소수점 포함)
    track_ids: tuple[int, int]  # 충돌 위험 쌍의 DeepSORT track ID
    bbox_a: tuple[int, int, int, int]  # 첫 번째 객체 bbox (x, y, w, h) 픽셀
    bbox_b: tuple[int, int, int, int]  # 두 번째 객체 bbox
    risk_score: float  # 위험도 (0.0 ~ 1.0). 임계값 이상만 기록.


class VideoUploadResponse(BaseModel):
    """POST /videos 응답.

    예시:
        {"video_id": "550e8400-e29b-41d4-a716", "status": "queued"}

    클라이언트는 video_id 저장 후 GET /videos/{video_id} 로 결과 폴링.
    """

    video_id: str  # UUID v4. 이후 GET /videos/{video_id} 에 사용.
    status: VideoStatus  # 업로드 직후는 항상 "queued".


class VideoResultResponse(BaseModel):
    """GET /videos/{video_id} 응답.

    처리 완료 예시:
        {
            "video_id": "550e8400-...",
            "status": "done",
            "events": [
                {"timestamp_sec": 3.2, "track_ids": [5, 12], "risk_score": 0.87, ...},
                {"timestamp_sec": 7.8, "track_ids": [5, 12], "risk_score": 0.91, ...},
            ],
            "total_frames": 450,
            "fps": 15.0
        }

    처리 중 예시:
        {"video_id": "...", "status": "processing", "events": [],
         "total_frames": 0, "fps": 0.0}
    """

    video_id: str
    status: VideoStatus
    events: list[CollisionEvent]  # 처리 중이면 [], 완료 시 감지된 이벤트 목록.
    total_frames: int  # 영상 전체 프레임 수 (추론 완료 후 채워짐).
    fps: float  # 영상 원본 fps (추론 완료 후 채워짐).


# ════════════════════════════════════════════════════════════════════════════
# Dashboard REST schemas (GET /events, GET /stats/summary)
# ════════════════════════════════════════════════════════════════════════════
# 위험도(risk) 를 3단계 레이블로 변환하는 기준:
#   주의 (caution)   : 0.3 이상 0.6 미만
#   경고 (warning)   : 0.6 이상 0.8 미만
#   위험 (danger)    : 0.8 이상
#
# 이 기준은 main.py 의 RISK_THRESHOLDS 상수와 동기화돼야 한다.
# 바꿀 일 생기면 두 곳 함께 수정.

RiskLevel = Literal["주의", "경고", "위험"]


class EventItem(BaseModel):
    """GET /events 응답의 이벤트 1건.

    DB 의 CollisionEvent ORM row 에서 파생.
    level 은 DB 에 저장하지 않고 risk 값에서 런타임에 계산 — 기준값 바꿔도 과거 데이터 자동 반영.
    """

    id: int
    created_at: datetime
    frame_id: int
    # 어느 카메라에서 발생했나 ("cam-01", "cam-02" 등). multi-camera 환경에서
    # frontend 가 카메라별 알림 필터링에 사용.
    # None: 이 컬럼 추가 이전에 저장된 row (= 단일 카메라 시절 데이터).
    cam_id: str | None = None
    track_ids: list[int]  # 위험 쌍 [track_id_a, track_id_b]
    risk: float
    level: RiskLevel  # risk 에서 파생된 위험 단계
    reason: str | None  # 위험 판단 사유. 없으면 None.
    ttc_seconds: float | None  # 예상 충돌까지 남은 초. 없으면 None.
    tracks_snapshot: list[dict] | None = None  # 경고 시점 트랙 bbox/speed 스냅샷.
    ring_buffer: list[dict] | None = None  # 이벤트 직전 N초 추론 결과 스냅샷 배열.
    episode_id: str | None = None  # 충돌 에피소드 ID. 같은 에피소드 행은 동일 ID 공유.


class EventsResponse(BaseModel):
    """GET /events 페이지네이션 응답."""

    items: list[EventItem]
    total: int  # 필터 조건 포함 전체 건수 (페이지네이션 UI 에서 총 페이지 수 계산용)
    limit: int
    offset: int


class EpisodeItem(BaseModel):
    """GET /events/episodes 응답의 사건 1건.

    같은 episode_id 의 collision_events row 들을 집계해 1줄로 반환.
    "최근 알림" 같은 운영자 UI 가 사건 단위로 표시할 때 사용.

    EventItem (frame 단위) 와의 관계:
        EventItem    = 사건 안의 frame 1개 row (디버깅 / 학습용)
        EpisodeItem  = 사건 전체를 1줄로 집계 (운영 화면용)

    자세한 spec / 화면 매핑 가이드: docs/api-contract/recent-alerts-episode-api.md
    """

    episode_id: str  # 사건 UUID — 같은 사건의 모든 frame row 가 공유
    cam_id: str | None  # 카메라 식별자 ("cam-01" 등). null = 옛 데이터
    started_at: datetime  # 사건 첫 frame 시각 (= MIN(created_at))
    ended_at: datetime  # 사건 마지막 frame 시각 (= MAX(created_at))
    max_risk: float  # 사건 동안 가장 큰 risk (= MAX(risk))
    level: RiskLevel  # max_risk → 주의/경고/위험 매핑
    # 사건의 두 트랙 ID (예: [10, 20]). 사건 첫 row 의 track_ids 그대로.
    # frontend "최고 위험 객체" 카드의 "지게차 #7" 같은 표시에 사용.
    # ⚠ track_id 는 *세션 식별자* — 영구 ID 아님 (BoT-SORT 재검출 시 새 번호).
    # 영구 운영번호 (asset_id) 가 필요하면 자산관리 시스템 도입 후 backend 가 매핑.
    # null = tracks_snapshot 이 비어있는 비정상 케이스 (드뭄).
    track_ids: list[int] | None = None
    # 충돌 관련 두 객체 종류 — tracks_snapshot 에서 추출.
    # 예: ("forklift", "person"). null = 첫 row 의 snapshot 이 비어있는 케이스 (드뭄).
    track_classes: tuple[str, str] | None = None
    reason: str | None  # 사건 첫 row 의 reason 영어 코드 ("imminent" / "approach" / "proximity")
    frame_count: int  # 이 episode 의 DB row 수 (= COUNT(*)). 참고용.


class EpisodesResponse(BaseModel):
    """GET /events/episodes 페이지네이션 응답."""

    items: list[EpisodeItem]
    total: int  # 필터 조건 포함 전체 사건 수
    limit: int
    offset: int


class LevelCounts(BaseModel):
    """위험 단계별 건수."""

    주의: int
    경고: int
    위험: int


class StatsSummaryResponse(BaseModel):
    """GET /stats/summary 응답 — 대시보드 KPI 카드 통합.

    *모든 수치는 사건(episode) 단위*. frame 단위가 아님. 같은 사고가 30 fps ×
    5초 = 150 row 로 흘러와도 *1 사건* 으로 카운트.
    episode_id NULL row (단발성 alert) 는 통계에서 제외.

    today_total: 오늘 자정 UTC 이후 발생한 *사건* 수 (= 고유 episode_id 수).
    by_level: 사건의 max_risk 기준 단계별 분류 — *한 사건은 한 단계에만* 카운트
              (예: risk 0.5 → 0.9 변화한 사건은 max=0.9 라 "위험" 에만).
    latest_risk: 가장 최근 *사건* 의 max_risk. DB 가 비어있으면 None.
    top_risk_episode: 오늘의 *최고 위험* 사건 1개 — "최고 위험 객체" 카드용.
                     DB 가 비어있으면 None.
    """

    today_total: int
    by_level: LevelCounts
    latest_risk: float | None
    top_risk_episode: EpisodeItem | None = None


class HourlyBucket(BaseModel):
    """GET /stats/hourly 응답의 시간대별 버킷 1개.

    hour: 해당 시간의 시작점 (UTC, 분/초 = 0).
    예: "2026-05-13T14:00:00+00:00" → 14:00~14:59 사이 발생 이벤트.
    """

    hour: datetime
    count: int


class StatsHourlyResponse(BaseModel):
    """GET /stats/hourly 응답 — 바 차트용 시간대별 집계."""

    buckets: list[HourlyBucket]  # 이벤트 없는 시간대는 포함되지 않음 (프론트에서 0 채움)
    hours: int  # 조회 범위 (과거 몇 시간)


class DetectionCountBucket(BaseModel):
    """GET /stats/detection-counts 응답의 감지 건수 버킷 1개.

    bucket_start: interval_minutes 기준으로 잘린 시작 시각.
    interval_minutes=30이면 00:00, 00:30, 01:00 같은 단위로 내려간다.
    """

    bucket_start: datetime
    count: int


class StatsDetectionCountsResponse(BaseModel):
    """GET /stats/detection-counts 응답 — 위험 추세 그래프용 감지 건수 집계."""

    buckets: list[DetectionCountBucket]
    hours: int
    interval_minutes: int


class RiskTypeResponse(BaseModel):
    """GET /stats/risk-type 응답 — 도넛 차트용 위험 유형별 분포.

    reason 필드 값 → 한국어 레이블 매핑:
        fast_approach  → 접근
        collision_path → 교차
        sudden_stop    → 추월
        collision      → 충돌
        None / 기타    → 기타
    """

    접근: int
    교차: int
    추월: int
    충돌: int
    기타: int
    total: int


# ════════════════════════════════════════════════════════════════════════════
# System / Camera schemas (GET /cameras, GET /system/status, GET /heatmap)
# ════════════════════════════════════════════════════════════════════════════

CameraStatus = Literal["online", "offline"]


class CameraInfo(BaseModel):
    """GET /cameras 응답의 카메라 1대 정보.

    현재는 docker-compose 의 mock-camera 기반. 실제 카메라 관리는 카메라 등록
    API (POST/PATCH/DELETE) 구현 후 DB 로 이관 예정.
    """

    id: str  # 카메라 식별자 (예: "cam-01")
    name: str  # UI 헤더의 짧은 이름 (예: "CAM 01")
    # 카메라 설치 위치 라벨 (예: "1층 자재창고 입구"). frontend 가 카메라 목록 /
    # 알림 위치 표시에 사용. 옛 데이터 / 미설정 시 None — frontend 가 cam_id 자체 표시.
    location: str | None = None
    # frontend 가 바로 표시 가능한 *MJPEG endpoint 경로* (예: "/stream/cam-01.mjpg").
    # 옛 시그니처는 RTSP URL 이었으나, 브라우저는 RTSP 직접 못 봐서 MJPEG 경로로 통일.
    # Vite proxy / Nginx 가 이 경로를 inference 컨테이너로 forward.
    stream_url: str
    status: CameraStatus


class CamerasResponse(BaseModel):
    """GET /cameras 응답."""

    cameras: list[CameraInfo]
    total: int


class SystemStatusResponse(BaseModel):
    """GET /system/status 응답 — 대시보드 시스템 상태 카드.

    uptime_seconds: backend 프로세스 시작 후 경과 초.
    camera_count: 현재 등록된 카메라 수.
    """

    uptime_seconds: int
    camera_count: int


class HeatmapPoint(BaseModel):
    """GET /heatmap 응답의 위험 좌표 1점.

    x, y: 영상 원본 픽셀 좌표 (collision_events.predicted_point 에서 집계).
    weight: 해당 좌표 근방에서 발생한 이벤트 수 — 히트맵 색상 강도에 사용.
    """

    x: float
    y: float
    weight: int


class HeatmapResponse(BaseModel):
    """GET /heatmap 응답 — 충돌 예측 좌표 히트맵 데이터."""

    points: list[HeatmapPoint]
    total_events: int  # predicted_point 가 있는 이벤트 총 수


# ════════════════════════════════════════════════════════════════════════════
# Risk history schema (GET /stats/risk-history)
# ════════════════════════════════════════════════════════════════════════════


class RiskHistoryPoint(BaseModel):
    """GET /stats/risk-history 응답의 시계열 데이터 포인트 1개.

    timestamp: 이벤트 발생 시각 (UTC).
    risk: 해당 시각의 위험도 점수 (0.0 ~ 1.0).
    """

    timestamp: datetime
    risk: float


class RiskHistoryResponse(BaseModel):
    """GET /stats/risk-history 응답 — 라인 차트용 위험도 추세."""

    points: list[RiskHistoryPoint]  # 오래된 것 → 최신 순 정렬
    minutes: int  # 조회 범위 (과거 몇 분)


class RiskTrendBucket(BaseModel):
    """GET /stats/risk-trend 응답의 시간 bucket 1개 — 시간대별 위험 추세 차트용.

    *사건(episode) 단위 집계*. raw frame row 카운트가 아님.
    """

    start_at: datetime  # bucket 시작 시각 (UTC, 분 단위로 floor — 30분이면 00:00, 00:30, ...)
    max_risk: float  # 이 bucket 안 사건들의 *max(max_risk)* — 가장 위험했던 사건의 점수
    episode_count: int  # 이 bucket 안에 *시작한 사건 수* (고유 episode_id 수)


class RiskTrendResponse(BaseModel):
    """GET /stats/risk-trend 응답 — 시간대별 위험 추세 (사건 단위).

    frontend "시간대별 위험 추세" 라인 차트용. 두 라인:
        위험 점수 = bucket 의 max_risk (× 100 으로 표시)
        위험 감지 건수 = bucket 의 episode_count

    bucket_minutes 로 단위 조정 (기본 30분). 빈 bucket 은 응답에 포함 안 됨 —
    frontend 가 *00:00 ~ 24:00 연속 라인* 으로 그릴 때 빈 곳 0 채우기.
    """

    buckets: list[RiskTrendBucket]
    hours: int  # 조회 범위 (과거 몇 시간)
    bucket_minutes: int  # bucket 크기 (분)


# ════════════════════════════════════════════════════════════════════════════
# Zone schemas (GET /zones)
# ════════════════════════════════════════════════════════════════════════════

ZoneRiskLevel = Literal["정상", "주의", "위험", "긴급"]


class ZoneStatus(BaseModel):
    """GET /zones 응답의 구역 1개 상태.

    level 기준 (해당 구역 최근 N분 이벤트의 최대 risk 기반):
        max_risk < 0.3  → 정상
        0.3 ~ 0.6      → 주의
        0.6 ~ 0.8      → 위험
        0.8 이상        → 긴급

    event_count: 최근 N분 이내 해당 구역에서 발생한 이벤트 수.

    구현 메모:
        현재 CollisionEvent 에 zone_id 컬럼이 없어서 predicted_point.x 좌표로
        구역을 분류한다. 영상 폭 ~640px 기준 4등분 (160px 단위).
        zone_id 컬럼 추가 후 DB GROUP BY 로 전환 예정.
    """

    id: str  # 구역 식별자 (예: "zone-01")
    name: str
    level: ZoneRiskLevel
    event_count: int


class ZonesResponse(BaseModel):
    """GET /zones 응답 — 전체 구역 목록 + 상태."""

    zones: list[ZoneStatus]
    total: int  # 전체 구역 수


# ════════════════════════════════════════════════════════════════════════════
# Admin schemas (POST /admin/cleanup)
# ════════════════════════════════════════════════════════════════════════════


class CleanupResponse(BaseModel):
    """POST /admin/cleanup 응답 — 데이터 보존 정책 실행 결과.

    deleted: 실제 삭제된 이벤트 수.
    retention_days: 적용된 보존 기간 (governance.EVENT_RETENTION_DAYS).
    cutoff: 이 시각 이전 이벤트가 삭제됨 (UTC ISO 8601).
    """

    deleted: int
    retention_days: int
    cutoff: datetime
