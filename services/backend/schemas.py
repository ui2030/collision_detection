"""
API 요청/응답 스키마 정의 (Pydantic).

설계 원칙: "이벤트 1건 = 위험 쌍 1쌍"
  지게차 A(id=5), B(id=12), C(id=7) 세 대가 동시에 가까워지면 이벤트를 3건 생성:
    CollisionEvent(track_ids=(5, 12), risk_score=0.9)   ← A-B 쌍
    CollisionEvent(track_ids=(5,  7), risk_score=0.7)   ← A-C 쌍
    CollisionEvent(track_ids=(12, 7), risk_score=0.5)   ← B-C 쌍

  track_ids 가 항상 2개인 이유:
    risk_score 는 "이 두 객체 사이의 위험도"이므로 쌍으로 관리해야 점수가 의미 있음.
    3개를 한 이벤트에 묶으면 risk_score 를 무엇으로 정의할지 모호해짐.

전체 흐름:
  [프론트] POST /videos
      → [백엔드] VideoUploadResponse(video_id="abc-123", status="queued") 반환
      → [백엔드→추론] 추론 서버에 영상 경로 전달 (TODO)
      → [추론] 영상 분석 후 events 목록 완성
      → [프론트] GET /videos/abc-123 폴링
      → [백엔드] VideoResultResponse(status="done", events=[...]) 반환
"""

from typing import Literal

from pydantic import BaseModel

# 영상 처리 상태. 이 4가지 이외의 값은 Pydantic 이 요청/응답 단계에서 자동 거부.
VideoStatus = Literal["queued", "processing", "done", "failed"]


class CollisionEvent(BaseModel):
    """추론 서버가 감지한 충돌 위험 이벤트 1건 (항상 객체 2개 쌍).

    예시 — 영상 3.2초 지점에서 지게차 5번과 12번이 충돌 위험:
        CollisionEvent(
            timestamp_sec=3.2,
            track_ids=(5, 12),
            bbox_a=(120, 80, 60, 90),   # 지게차 5번: 좌상단(120,80), 너비60, 높이90
            bbox_b=(170, 85, 55, 88),   # 지게차 12번
            risk_score=0.87,            # 임계값(예: 0.7) 이상이면 경보 발령
        )
    """

    timestamp_sec: float  # 영상 내 발생 시점 (초 단위, 소수점 포함)
    track_ids: tuple[int, int]  # 충돌 위험 객체 쌍의 DeepSORT track ID (항상 2개)
    bbox_a: tuple[int, int, int, int]  # 첫 번째 객체 bounding box (x, y, w, h) 픽셀
    bbox_b: tuple[int, int, int, int]  # 두 번째 객체 bounding box
    risk_score: float  # 충돌 위험도 (0.0 ~ 1.0). 임계값 이상만 이벤트로 기록


class VideoUploadResponse(BaseModel):
    """POST /videos 응답.

    예시:
        {"video_id": "550e8400-e29b-41d4-a716", "status": "queued"}

    클라이언트는 video_id 를 저장해두고 GET /videos/{video_id} 로 결과를 폴링.
    """

    video_id: str  # UUID v4. 이후 GET /videos/{video_id} 에 사용
    status: VideoStatus  # 업로드 직후는 항상 "queued"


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
        {"video_id": "...", "status": "processing", "events": [], "total_frames": 0, "fps": 0.0}
    """

    video_id: str
    status: VideoStatus
    events: list[CollisionEvent]  # 처리 중이면 빈 리스트, 완료 시 감지된 이벤트 목록
    total_frames: int  # 영상 전체 프레임 수 (추론 완료 후 채워짐)
    fps: float  # 영상 원본 fps (추론 완료 후 채워짐)
