from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Collision Detection Inference")


class InferRequest(BaseModel):
    """추론 요청 바디. backend 가 POST /infer 로 전달."""

    video_path: str  # 컨테이너 내부에서 접근 가능한 영상 파일 경로


@app.get("/health")
def health() -> dict:
    """컨테이너 헬스체크. backend 와 docker-compose healthcheck 가 사용."""
    return {"status": "ok", "service": "inference"}


@app.post("/infer")
def infer(req: InferRequest) -> dict:
    """영상 파일을 받아 YOLO + DeepSORT 로 충돌 위험 이벤트를 반환.

    현재 stub 상태 — 아래 TODO 를 순서대로 구현:
      1. video_path 에서 OpenCV VideoCapture 로 프레임 읽기
      2. ultralytics YOLOv8 으로 프레임별 bounding box 검출
      3. deep-sort-realtime 으로 객체 tracking (track_id 부여)
      4. TTC(Time-to-Collision) 또는 거리 임계값으로 충돌 위험 판정
      5. CollisionEvent 형식으로 결과 조합 후 반환
    """
    # TODO: YOLO + DeepSORT + 충돌 판정 통합 (추론 담당자)
    return {"events": [], "total_frames": 0, "fps": 0.0, "video_path": req.video_path}
