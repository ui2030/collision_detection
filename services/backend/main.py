"""
File: services/backend/main.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
backend 컨테이너의 FastAPI 진입점. 모든 라우트 등록 + 앱 lifespan 관리.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 단일 진입점 — uvicorn 이 이 파일의 `app` 객체를 import 해서 서버 시작.
- 라우트들을 모듈별로 분리해두고 (streaming.py 등) 여기서 통합 등록 → 책임 분리.
- lifespan 에서 백그라운드 task 시작/종료 → graceful shutdown 보장.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/Dockerfile 의 CMD 가 `uvicorn main:app --port 8080` 로 실행
  (정확히는 services/backend/Dockerfile 안에서 path 조정).
- docker-compose.override.yml 의 backend.command 가 dev 모드 hot-reload 로 실행.

엔드포인트 목록
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REST (영상 batch 분석):
  GET  /health             컨테이너 헬스체크
  POST /videos             영상 업로드 (현재 stub, ID 만 발급)
  GET  /videos/{video_id}  영상 처리 결과 조회

WebSocket (실시간 streaming):
  WS   /ws/detect          실시간 DetectionFrame 구독 — streaming.py 에 정의

자동 생성:
  GET  /docs               Swagger UI (Pydantic 모델 기반 자동 문서)
  GET  /openapi.json       OpenAPI 스펙

어떤 상황 (When)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 컨테이너 시작 시 lifespan startup → broadcast_loop 백그라운드 task 생성
- frontend 가 /api/health 로 헬스체크
- frontend 가 /ws/detect 로 실시간 구독 (vite proxy / nginx 경유)
- (예정) frontend 가 /api/videos 로 mp4 업로드

사용법 (How — 로컬 실행)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
docker compose up backend  # 표준 — override.yml 의 hot-reload 적용
또는:
cd services/backend && uvicorn main:app --reload --port 8080

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/schemas.py    ← Pydantic 모델 — REST 응답 + WS 메시지
- services/backend/streaming.py  ← /ws/detect 라우터 + ConnectionManager
- services/backend/dummy_data.py ← 더미 frame 생성기 (inference 미구현 동안)
- services/backend/Dockerfile    ← 컨테이너 빌드/실행 정의
- docker-compose.yml             ← 포트 매핑 8080
"""

import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from schemas import VideoResultResponse, VideoUploadResponse
from streaming import router as streaming_router
from streaming import start_broadcast_loop, stop_broadcast_loop

# ── 설정 ──────────────────────────────────────────────────────────────────

# 추론 서버 주소. docker-compose 에서 INFERENCE_URL 환경변수로 주입.
# 컨테이너 내부 네트워크에서는 서비스명(inference) 으로 DNS 해석.
# 예: docker-compose.yml → environment: INFERENCE_URL=http://inference:8000
INFERENCE_URL = os.getenv("INFERENCE_URL", "http://localhost:8000")

# MVP 단계: DB 없이 메모리 dict 로 영상 상태 관리.
# 컨테이너 재시작 시 데이터 소멸 — Phase 6 (PostgreSQL) 에서 교체 예정.
# 왜 PostgreSQL 인지 → docs/learning/12-why-postgresql.md (예정).
# key: video_id (UUID str), value: {"status": VideoStatus, "events": list}
_videos: dict[str, dict] = {}


# ── lifespan — 앱 시작/종료 시 백그라운드 task 관리 ──────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """앱 lifecycle 훅.

    startup:  더미 broadcast 백그라운드 task 시작 (1초 주기 더미 DetectionFrame 송출).
    shutdown: task cancel + 모든 WS 연결 정리.

    실제 inference 통합 시:
        - dummy broadcast 제거
        - inference 컨테이너로부터 메시지 받는 consumer task 시작
        - streaming.py 의 broadcast_loop 만 교체하면 됨 (이 lifespan 구조는 그대로).
    """
    task = await start_broadcast_loop()
    try:
        yield
    finally:
        await stop_broadcast_loop(task)


# ── FastAPI 앱 ───────────────────────────────────────────────────────────

app = FastAPI(
    title="Collision Detection Backend",
    lifespan=lifespan,
)

# WebSocket 라우터 등록 — /ws/detect 활성화.
app.include_router(streaming_router)


# ── REST 엔드포인트 ──────────────────────────────────────────────────────


@app.get("/health")
def health() -> dict:
    """컨테이너 헬스체크.

    docker-compose healthcheck 와 frontend health check 버튼이 사용.
    nginx (prod) / vite proxy (dev) 가 /api/health 로 들어오는 요청을 여기로 forward.
    """
    return {"status": "ok", "service": "backend"}


@app.post("/videos", response_model=VideoUploadResponse)
def upload_video() -> VideoUploadResponse:
    """영상 업로드 접수. 현재는 ID 발급만, 실제 파일 수신은 stub.

    TODO:
      - multipart/form-data 로 파일 받아서 로컬 또는 S3 에 저장
      - inference 서버에 비동기로 분석 요청 (httpx.AsyncClient)
      - status 를 "queued" → "processing" 으로 갱신
    """
    video_id = str(uuid.uuid4())
    _videos[video_id] = {"status": "queued", "events": []}
    return VideoUploadResponse(video_id=video_id, status="queued")


@app.get("/videos/{video_id}", response_model=VideoResultResponse)
def get_video(video_id: str) -> VideoResultResponse:
    """영상 처리 결과 조회 — frontend 가 폴링."""
    info = _videos.get(video_id, {"status": "failed", "events": []})
    return VideoResultResponse(
        video_id=video_id,
        status=info["status"],
        events=info["events"],
        total_frames=0,
        fps=0.0,
    )
