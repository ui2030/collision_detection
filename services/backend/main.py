import os
import uuid

from fastapi import FastAPI
from schemas import VideoResultResponse, VideoUploadResponse

# 추론 서버 주소. docker-compose 에서 INFERENCE_URL 환경변수로 주입.
# 컨테이너 내부 네트워크에서는 서비스명(inference)으로 DNS 해석됨.
# 예: docker-compose.yml → environment: INFERENCE_URL=http://inference:8000
INFERENCE_URL = os.getenv("INFERENCE_URL", "http://localhost:8000")

app = FastAPI(title="Collision Detection Backend")

# MVP 단계: DB 없이 메모리 딕셔너리로 영상 상태 관리.
# 컨테이너 재시작 시 데이터 소멸 — Phase 3 이후 PostgreSQL 로 교체 예정.
# key: video_id (UUID str), value: {"status": VideoStatus, "events": list}
_videos: dict[str, dict] = {}


@app.get("/health")
def health() -> dict:
    """컨테이너 헬스체크. docker-compose healthcheck 및 frontend 가 사용."""
    return {"status": "ok", "service": "backend"}


@app.post("/videos", response_model=VideoUploadResponse)
def upload_video() -> VideoUploadResponse:
    """영상 업로드 접수. 현재는 ID 발급만 하고 실제 파일 수신은 stub.

    TODO: multipart/form-data 로 파일 받아서 로컬 또는 S3 에 저장 후
          inference 서버에 비동기로 분석 요청 (httpx.AsyncClient).
    """
    video_id = str(uuid.uuid4())
    _videos[video_id] = {"status": "queued", "events": []}
    return VideoUploadResponse(video_id=video_id, status="queued")


@app.get("/videos/{video_id}", response_model=VideoResultResponse)
def get_video(video_id: str) -> VideoResultResponse:
    """영상 처리 결과 조회. frontend 가 폴링하거나 WebSocket 대신 사용."""
    info = _videos.get(video_id, {"status": "failed", "events": []})
    return VideoResultResponse(
        video_id=video_id,
        status=info["status"],
        events=info["events"],
        total_frames=0,
        fps=0.0,
    )
