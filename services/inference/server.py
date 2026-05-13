"""
File: services/inference/server.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
inference 컨테이너의 FastAPI 진입점. RTSP 스트림에서 프레임을 읽어 메모리에
보관하고, 외부에 MJPEG 스트림 + (예정) 배치 추론 endpoint 를 노출한다.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- backend 와 분리된 별개 컨테이너 — torch / ultralytics / opencv 같은 무거운
  ML deps 를 이쪽에만 격리. backend 는 가볍게 유지.
- 실시간 RTSP 입력을 지속적으로 읽으면서 동시에 HTTP / MJPEG 응답 — asyncio
  단일 이벤트 루프로 처리. background task (rtsp_loop) + 요청 핸들러가 같은
  메모리 (frame_slot) 를 공유.
- (예정) YOLO + DeepSORT 통합 후 위험도 계산까지 이 컨테이너에서 수행 →
  backend WebSocket 으로 결과 전달 (현재는 backend 의 더미가 대신).

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/Dockerfile 의 CMD 가 이 파일의 `app` 객체를 uvicorn 으로 실행.
- docker-compose.yml: inference 서비스, 포트 8000.
- backend 의 INFERENCE_URL 환경변수가 이 서비스를 가리킴 (http://inference:8000).
- 브라우저: http://localhost:8000/stream.mjpg 로 라이브 영상 직접 확인 가능.

엔드포인트 목록
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GET  /health         컨테이너 헬스체크
GET  /stream.mjpg    실시간 MJPEG 영상 스트림 (browser <img src="..."> 로 직접 재생)
POST /infer          (stub) 영상 파일 경로를 받아 배치 분석 — 현재 빈 결과 반환

자동 생성:
GET  /docs           Swagger UI

또한 backend 의 /internal/ingest 로 매 프레임 DetectionFrame 을 push (outbound).

어떤 상황 (When — 런타임 흐름)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. uvicorn 시작 → lifespan startup →
     - asyncio.create_task(rtsp_loop())       (RTSP → frame_slot)
     - asyncio.create_task(backend_pusher())  (큐 → backend WS)
2. rtsp_loop 가 mock-camera (mediamtx) 의 RTSP 스트림에 연결 → 매 프레임:
     - jpeg 인코딩해서 frame_slot 에 저장 (MJPEG 용)
     - DetectionFrame (현재는 dummy track 1개) 만들어서 detection_queue 에 put
3. backend_pusher 가 detection_queue 에서 빼서 ws://backend/internal/ingest 로 send.
   연결 끊기면 RECONNECT_DELAY 후 재연결.
4. 외부에서 GET /stream.mjpg 요청 → mjpeg_generator 가 frame_slot 폴링하며
   multipart 응답으로 스트리밍
5. uvicorn 종료 → lifespan shutdown → rtsp_loop / backend_pusher task cancel +
   cv2.VideoCapture release.

사용법 (How — 로컬 실행)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
docker compose up inference  # 표준 — mock-camera 같이 띄워야 RTSP 연결 가능

확인:
  curl http://localhost:8000/health
  open http://localhost:8000/stream.mjpg   # 브라우저에서 영상 자동재생

설계 노트 — 단일 슬롯 패턴 (FrameSlot)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
큐가 아닌 단일 슬롯을 쓰는 이유:
- 라이브 스트리밍 시나리오 → 늦은 프레임은 가치 없음. 최신 프레임만 보면 됨.
- 큐 (deque, asyncio.Queue) 는 소비자가 느리면 메모리 폭발 위험.
- 슬롯 + version 카운터 → 소비자가 "내가 본 게 최신인가?" 비교만으로 새 프레임 감지.

Frame producer (rtsp_loop) 가 빠르고 consumer (mjpeg_generator) 가 느려도 메모리
부담 없음 — 늦은 consumer 는 그냥 중간 프레임을 건너뜀 (라이브 스트리밍 정상 동작).

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/Dockerfile  ← 빌드/실행 정의 (torch + ultralytics + opencv-headless)
- services/backend/main.py       ← INFERENCE_URL 로 이 서비스 호출 예정
- infra/mediamtx/                ← RTSP 소스 (mock-camera)
- docs/proposals/01-edge-load-reduction.md ← 추론 빈도/비용 설계

미구현 / TODO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- random risk_score 는 dummy — Phase 3 에서 진짜 YOLO 추론 + DeepSORT + 위험도 계산.
- /infer 엔드포인트 stub — 영상 파일 batch 분석 구현 필요 (backend POST /videos 와 연동).
- 다중 RTSP 소스 (다중 카메라) 지원 — 현재 단일 RTSP_URL 하드코딩.
- DetectionFrame 의 tracks 는 현재 1개 dummy. Phase 3 에서 실제 YOLO+DeepSORT 결과로 교체.
"""

import asyncio
import logging
import math
import os
import random
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

import cv2
import websockets
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from schemas import BBox, DetectionFrame, Direction, Track
from websockets.exceptions import ConnectionClosed

logger = logging.getLogger(__name__)

# ── 설정 ──────────────────────────────────────────────────────────────────

# RTSP 입력 소스. mock-camera 컨테이너의 mediamtx 가 노출하는 가짜 스트림.
# 실제 운영에선 환경변수로 받아서 다중 카메라 / IP 카메라 URL 지원 예정.
RTSP_URL = os.getenv("RTSP_URL", "rtsp://mock-camera:8554/test-cam")

# 두 번째 RTSP 소스 (test3.mp4 기반). 다중 카메라 루프 구현 시 사용.
# Phase 3 TODO: rtsp_loop 를 카메라별로 병렬 실행 → 다중 스트림 동시 처리.
RTSP_URL_2 = os.getenv("RTSP_URL_2", "rtsp://mock-camera:8554/test-cam2")

# 연결 실패 시 재시도 간격 (초). 너무 짧으면 reconnect 폭주, 너무 길면 복구 지연.
RECONNECT_DELAY = 3

# MJPEG generator 가 frame_slot 을 폴링하는 주기 (Hz).
# 30 = 33ms 간격. 영상 fps 와 비슷하게 맞추면 끊김 없이 스무스.
STREAM_POLL_HZ = 30

# backend ingest endpoint. docker-compose 가 BACKEND_WS_URL 환경변수로 주입.
# 컨테이너 내부 DNS 로 서비스명(backend) 해석. 호스트에서 직접 실행 시
# ws://localhost:8080/internal/ingest 로 변경 필요 (default 가 그것).
BACKEND_WS_URL = os.getenv("BACKEND_WS_URL", "ws://localhost:8080/internal/ingest")


def _env_bool(name: str, default: bool) -> bool:
    """환경변수 boolean 값 변환."""

    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() == "true"


# RTSP loop 실행 여부.
ENABLE_RTSP_LOOP = _env_bool("ENABLE_RTSP_LOOP", True)

# backend push loop 실행 여부.
ENABLE_BACKEND_PUSH = _env_bool("ENABLE_BACKEND_PUSH", True)

# 모델 로드 제어값. 실제 모델 로드 단계에서 사용.
ENABLE_MODEL_LOAD = _env_bool("ENABLE_MODEL_LOAD", True)

# DetectionFrame 큐 사이즈. 라이브 스트리밍 정책 — 가득 차면 새 프레임은 drop
# (최신 정보가 오래된 정보보다 가치 있음). 너무 작으면 burst 시 잦은 drop.
DETECTION_QUEUE_MAXSIZE = 50

# inference 가 backend 로 송출하는 빈도 (Hz). 30fps RTSP 에서 매 프레임 보내면
# 30 메시지/초 — frontend 가 부담스럽고 검증 가독성도 나쁨. 1/N 샘플링.
# 30fps 에서 PUSH_EVERY_N_FRAMES=6 → 5 메시지/초.
PUSH_EVERY_N_FRAMES = 6

# 더미 DetectionFrame 의 영상 해상도 — frontend App.tsx 의 VIDEO_WIDTH/HEIGHT 와 일치 필요.
# 일치 안 하면 박스가 영상 위가 아닌 엉뚱한 위치에 그려짐.
DUMMY_VIDEO_WIDTH = 1280
DUMMY_VIDEO_HEIGHT = 720


# ── FrameSlot — RTSP 루프와 MJPEG 핸들러가 공유하는 메모리 ───────────────


@dataclass
class FrameSlot:
    """단일 슬롯 최신 프레임 저장소.

    역할:
        - rtsp_loop (producer) 가 매 프레임 jpeg 인코딩 후 여기에 덮어씀.
        - mjpeg_generator (consumer) 가 version 비교로 새 프레임 감지 후 송출.

    왜 단일 슬롯인가:
        - 라이브 스트리밍은 "최신만" 의미 있음. 오래된 프레임 보낼 가치 X.
        - 큐를 쓰면 consumer 가 느릴 때 메모리 폭발 위험.
        - version 카운터로 "이 프레임 이미 봤음?" 만 체크 → O(1) 추적.

    동시성:
        - asyncio 단일 이벤트 루프라 race condition 없음.
        - 멀티스레드/프로세스 환경이면 lock 또는 atomic 변수 필요.
    """

    jpeg: bytes | None = None  # 최신 프레임의 JPEG 바이트. None = 아직 첫 프레임 안 들어옴.
    version: int = 0  # 매 프레임마다 +1. consumer 가 새 프레임 감지에 사용.


# 모듈 전역 단일 인스턴스 — rtsp_loop 와 모든 mjpeg_generator 가 공유.
frame_slot = FrameSlot()

# DetectionFrame JSON 큐 — producer: rtsp_loop, consumer: backend_pusher.
# bounded → 가득 차면 put_nowait 가 QueueFull 발생 → producer 가 drop 결정.
# 라이브 스트리밍에선 "최신만 가치" — 큐가 쌓인다는 건 backend 가 안 받는다는 뜻
# → drop 하고 다음 프레임으로 넘어가는 게 맞음 (메모리 폭발 방지).
detection_queue: asyncio.Queue[str] = asyncio.Queue(maxsize=DETECTION_QUEUE_MAXSIZE)


# ── 더미 DetectionFrame 생성 (Phase 3 에서 진짜 YOLO+DeepSORT 결과로 교체) ─


def _build_dummy_detection_frame(frame_id: int) -> DetectionFrame:
    """frame_id 를 받아 시각적으로 움직이는 dummy DetectionFrame 생성.

    실 YOLO 통합 (Phase 3) 전 검증용 — 박스 1개가 화면 좌→우로 순환 이동 + 위아래 흔들림.
    backend 통과해서 frontend 의 SVG 박스가 실제로 움직이면 inference→backend→frontend
    파이프라인이 살아있다는 신호.

    risk:
        30% 확률로 0.1~0.9 random 값. 70% 는 None — 임계값 미만 정상 상태 시뮬레이션.

    tracks 가 1개 뿐인 이유:
        검증 목적이라 단순함이 우선. 충돌 alert 없이 박스 하나로 충분.
        Phase 3 에서 진짜 YOLO 가 여러 track + alert 도 생성.
    """
    # cycle 200 frame = 30fps 기준 약 6.6 초. 너무 빠르면 보이지도 않고, 너무 느리면 지루.
    cycle = frame_id % 200
    cx = int((cycle / 200) * DUMMY_VIDEO_WIDTH)
    # sin 으로 위아래 ±50px — 직선 이동이면 너무 단조로움.
    cy = DUMMY_VIDEO_HEIGHT // 2 + int(50 * math.sin(frame_id / 20))
    half = 30
    return DetectionFrame(
        frame_id=frame_id,
        timestamp=int(time.time() * 1000),
        tracks=[
            Track(
                track_id=1,
                class_name="forklift",
                bbox=BBox(
                    x=float(cx - half),
                    y=float(cy - half),
                    width=float(half * 2),
                    height=float(half * 2),
                ),
                direction=Direction(
                    vx=DUMMY_VIDEO_WIDTH / 200,  # cycle 당 한 바퀴
                    vy=2.5 * math.cos(frame_id / 20),
                ),
                confidence=0.92,
                risk=round(random.uniform(0.1, 0.9), 3) if random.random() < 0.3 else None,
                predicted_path=[],
            ),
        ],
        alerts=[],
    )


# ── 백그라운드 task ─────────────────────────────────────────────────────


async def backend_pusher() -> None:
    """detection_queue 에서 DetectionFrame JSON 꺼내 backend WS 로 push.

    동작:
        1. ws://backend:8080/internal/ingest 에 WS 연결 시도
        2. 연결 성공 시 큐에서 무한히 빼서 send_text
        3. 연결 끊김/거부 시 RECONNECT_DELAY 후 재시도

    재연결 전략:
        - 단순 고정 delay. exponential backoff 미적용 — backend 가 곧 다시 뜰 거라 가정.
        - production 에선 1초 → 2 → 4 → 최대 30 같은 backoff 권장. 우선 단순.

    큐 비어있을 때:
        asyncio.Queue.get() 은 비어있으면 await — busy loop 안 됨. backend 죽었을
        때 다음 프레임이 큐에 들어와도 send 가 실패하면 끊김 감지 → 재연결.

    msg 가 queue 에서 빠진 채 send 실패하면 그 메시지는 잃음 (재전송 안 함).
        라이브 스트리밍 정책: 1 프레임 잃어도 다음 프레임이 곧 옴 → reliable 큐 불필요.
    """
    while True:
        try:
            logger.info("backend_pusher: connecting to %s", BACKEND_WS_URL)
            async with websockets.connect(BACKEND_WS_URL) as ws:
                logger.info("backend_pusher: connected")
                while True:
                    msg = await detection_queue.get()
                    await ws.send(msg)
        except asyncio.CancelledError:
            # lifespan shutdown 시 정상 취소 — 깔끔히 종료.
            logger.info("backend_pusher: cancelled")
            raise
        except (OSError, ConnectionClosed) as e:
            # OSError: ws 연결 거부 (backend 안 뜸/끊김), ConnectionClosed: 정상 종료된 후 send
            logger.warning(
                "backend_pusher: disconnected (%s) — reconnect in %ds", e, RECONNECT_DELAY
            )
            await asyncio.sleep(RECONNECT_DELAY)
        except Exception as e:  # noqa: BLE001 — task 격리: 예기치 못한 예외에도 재연결 시도
            logger.exception(
                "backend_pusher: unexpected error: %s — reconnect in %ds", e, RECONNECT_DELAY
            )
            await asyncio.sleep(RECONNECT_DELAY)


async def rtsp_loop() -> None:
    """RTSP 스트림에 연결해서 프레임을 계속 읽어 frame_slot 에 저장.

    동작:
        1. cv2.VideoCapture 로 RTSP URL 연결 시도
        2. 성공 시 무한 루프로 cap.read() — 매 프레임 jpeg 인코딩 → frame_slot 갱신
        3. 연결 실패 / 프레임 읽기 실패 시 재연결 (RECONNECT_DELAY 후)
        4. lifespan shutdown 시 task cancel → 안전하게 cv2 release

    asyncio.sleep(0):
        cv2.VideoCapture.read() 는 blocking I/O. await 없이 무한루프 돌면
        다른 코루틴 (HTTP 핸들러, mjpeg_generator) 이 실행 못 함.
        sleep(0) 으로 이벤트 루프 양보 → 다른 task 가 실행 기회 확보.

    TODO: cap.read() 는 진짜 blocking — asyncio 친화적이 아님.
        production 에선 별도 thread (asyncio.to_thread) 또는 multiprocessing
        고려. 현재는 30fps mock 이라 부담 적음.

    risk_score:
        현재는 random — Phase 3 에서 진짜 YOLO 추론 + DeepSORT + 위험도 계산
        결과로 교체. console 출력은 디버깅 용 (logger 로 교체 예정).
    """
    frame_count = 0
    while True:
        cap = cv2.VideoCapture(RTSP_URL)
        if not cap.isOpened():
            logger.warning("[cam] connect failed — retry in %ds: %s", RECONNECT_DELAY, RTSP_URL)
            await asyncio.sleep(RECONNECT_DELAY)
            continue

        logger.info("rtsp_loop connected: %s", RTSP_URL)
        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    logger.warning("[cam] frame read failed — reconnecting: %s", RTSP_URL)
                    break
                frame_count += 1

                # JPEG 인코딩 — 원본 numpy array 보다 ~10배 작아져서 네트워크 송출에 유리.
                ok, jpg = cv2.imencode(".jpg", frame)
                if ok:
                    frame_slot.jpeg = jpg.tobytes()
                    frame_slot.version += 1

                # 매 N 프레임마다 DetectionFrame 만들어서 backend 로 push (PUSH_EVERY_N_FRAMES).
                # Phase 3 에서 _build_dummy_detection_frame → 실제 YOLO+DeepSORT 결과로 교체.
                if frame_count % PUSH_EVERY_N_FRAMES == 0:
                    detection_frame = _build_dummy_detection_frame(frame_count)
                    # exclude_none=True — frontend 의 'risk?: number' optional 타입과 정합.
                    payload = detection_frame.model_dump_json(exclude_none=True)
                    try:
                        detection_queue.put_nowait(payload)
                    except asyncio.QueueFull:
                        # 라이브 스트리밍 정책 — 큐 가득 차면 (= backend 가 못 받는 중) 새 프레임 drop.
                        # 재전송 안 함 — 다음 프레임이 곧 옴.
                        logger.debug("detection_queue full — drop frame %d", frame_count)

                if frame_count % 30 == 0:  # 30프레임마다 1회 (1초 주기) — 로그 폭주 방지.
                    logger.info("[cam] frame=%d queue=%d", frame_count, detection_queue.qsize())
                await asyncio.sleep(0)  # 이벤트 루프 양보 — 다른 task 실행 기회.
        finally:
            cap.release()  # 자원 누수 방지 — 항상 실행되도록 finally.

        await asyncio.sleep(RECONNECT_DELAY)


async def mjpeg_generator() -> AsyncIterator[bytes]:
    """MJPEG (multipart/x-mixed-replace) 응답 본문 생성기.

    동작:
        - frame_slot 을 STREAM_POLL_HZ 주기로 폴링.
        - version 이 마지막 본 것보다 크면 새 프레임 감지 → multipart boundary
          + JPEG 바이트 yield.
        - 클라이언트가 끊으면 FastAPI 가 generator 정리 → 자동 종료.

    multipart 포맷:
        --frame
        Content-Type: image/jpeg

        <JPEG bytes>
        --frame
        Content-Type: image/jpeg

        <JPEG bytes>
        ...

    브라우저는 이 응답을 받으면 <img> 태그 안에서 자동으로 프레임을 갱신해서
    영상처럼 재생 (multipart/x-mixed-replace 가 그 마법).
    """
    last_seen = -1
    interval = 1.0 / STREAM_POLL_HZ
    while True:
        if frame_slot.version != last_seen and frame_slot.jpeg is not None:
            last_seen = frame_slot.version
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame_slot.jpeg + b"\r\n")
        await asyncio.sleep(interval)


# ── lifespan — 앱 시작/종료 시 RTSP 루프 task 관리 ───────────────────────


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """앱 시작 시 설정에 맞는 백그라운드 task 시작, 종료 시 graceful cancel.

    기본값은 기존 동작과 동일하게 RTSP loop와 backend push loop를 모두 실행한다.
    Jenkins 기본 CI에서는 환경변수로 두 loop를 끄고 실제 FastAPI 서버 기동만 검증한다.
    """
    tasks: list[asyncio.Task] = []

    if ENABLE_RTSP_LOOP:
        # RTSP 입력 수집 시작.
        tasks.append(asyncio.create_task(rtsp_loop(), name="rtsp_loop"))
        logger.info("rtsp_loop started")
    else:
        logger.info("rtsp_loop skipped by ENABLE_RTSP_LOOP=false")

    if ENABLE_BACKEND_PUSH:
        # backend WebSocket 송출 시작.
        tasks.append(asyncio.create_task(backend_pusher(), name="backend_pusher"))
        logger.info("backend_pusher started")
    else:
        logger.info("backend_pusher skipped by ENABLE_BACKEND_PUSH=false")

    # 모델 로드 플래그 확인용. 실제 모델 로드 분기는 Phase 3에서 연결.
    logger.info("ENABLE_MODEL_LOAD=%s", str(ENABLE_MODEL_LOAD).lower())

    try:
        yield
    finally:
        for task in tasks:
            task.cancel()

        # 시작된 task만 종료 대기.
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


# ── FastAPI 앱 + 엔드포인트 ──────────────────────────────────────────────


app = FastAPI(title="Collision Detection Inference", lifespan=lifespan)


class InferRequest(BaseModel):
    """POST /infer 요청 본문.

    video_path: backend 가 저장한 영상 파일의 경로 (컨테이너 내부 경로).
                예: "/app/data/uploads/abc-123.mp4"
    """

    video_path: str


@app.get("/health")
def health() -> dict:
    """컨테이너 헬스체크. backend / docker-compose healthcheck / 운영 모니터링이 사용."""
    return {"status": "ok", "service": "inference"}


@app.get("/stream.mjpg")
def stream_mjpg() -> StreamingResponse:
    """MJPEG 라이브 스트림. 브라우저에서 직접 <img src="..."> 로 재생.

    동작 확인:
        - http://localhost:8000/stream.mjpg → 브라우저가 자동으로 multipart 해석
        - <img src="http://localhost:8000/stream.mjpg" /> 도 가능
        - HTML5 <video> 는 MJPEG 직접 지원 안 함 → <img> 만.
    """
    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/infer")
def infer(req: InferRequest) -> dict:
    """영상 파일 batch 분석 (현재 stub).

    TODO Phase 3:
        1. video_path 에서 cv2.VideoCapture 로 영상 읽기
        2. 각 프레임 YOLO 검출 + DeepSORT 트래킹
        3. 두 트랙간 거리/속도/방향으로 위험도 계산
        4. CollisionEvent 목록 반환 (services/backend/schemas.py 의 batch 스키마)
    """
    return {"events": [], "total_frames": 0, "fps": 0.0, "video_path": req.video_path}
