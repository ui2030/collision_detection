"""
File: services/backend/streaming.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
실시간 검출 결과 broadcast — WebSocket 연결 관리 + inference push ingest + 더미 송출 (fallback).

네 가지 책임:
1. ConnectionManager     — 연결된 모든 frontend WebSocket 클라이언트를 set 으로 관리
2. /ws/detect 핸들러      — frontend 신규 연결 accept, 끊김 처리, ConnectionManager 등록
3. /internal/ingest 핸들러 — inference 가 push 한 DetectionFrame JSON 을 받아서 그대로 fan-out
4. broadcast_loop         — 백그라운드 asyncio task. 더미 frame 생성/송출 (USE_DUMMY_BROADCAST=true 일 때만)

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- frontend (useDetectionStream 훅) 와 inference 사이의 fan-out 지점.
  inference 가 한 메시지 만들면 backend 가 모든 frontend 클라이언트에게 복사 송출.
- inference 미구동 시 더미 모드 (USE_DUMMY_BROADCAST=true) 로 연결/통신 검증 가능.
- 인증/필터링/권한별 broadcast 같은 backend 책임을 한 모듈에 응집.

ingest vs broadcast 흐름 (정상 운영)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  inference  ──[ws push]──▶  /internal/ingest  ──▶  ConnectionManager  ──▶  /ws/detect (N 명)

inference 만 producer. backend 는 라우터/팬아웃만. dummy broadcast_loop 는
inference 가 죽었을 때만 (USE_DUMMY_BROADCAST=true) 켜는 fallback.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- main.py 가 lifespan 안에서 start_broadcast_loop() / stop_broadcast_loop() 호출.
- main.py 가 app.include_router(router) 로 /ws/detect 등록.
- frontend 의 useDetectionStream 훅이 wss://host/ws/detect 로 구독.
  (dev: vite proxy / prod: nginx proxy 가 ws://backend:8080/ws/detect 로 forwarding)

어떤 상황 (When — 런타임 흐름)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. uvicorn 시작 → FastAPI lifespan startup → asyncio.create_task(broadcast_loop())
2. 클라이언트 접속 → /ws/detect 핸들러 → ConnectionManager.connect()
3. 매 1초 → broadcast_loop 가 dummy frame 생성 → manager.broadcast() → 모든 연결로 송출
4. 클라이언트 끊김 → WebSocketDisconnect 예외 → ConnectionManager.disconnect()
5. uvicorn 종료 → lifespan shutdown → task.cancel() → 모든 연결 정리

사용법 (How — main.py 에서 등록 예)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    from contextlib import asynccontextmanager
    from streaming import router as streaming_router, start_broadcast_loop, stop_broadcast_loop

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = await start_broadcast_loop()
        yield
        await stop_broadcast_loop(task)

    app = FastAPI(lifespan=lifespan)
    app.include_router(streaming_router)

설계 노트 — 왜 이런 패턴인가
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- **set 으로 connections 관리**: 평균 빈도 broadcast → set add/remove O(1) 가
  list 보다 유리. 순회는 list/set 동일.
- **broadcast_loop 가 try/except 로 개별 송출 감싸기**: 한 클라이언트 송출 실패가
  전체 broadcast 를 깨면 안 됨. 끊긴 연결은 즉시 disconnect 처리.
- **dummy_data 의존**: 실제 inference 통합 시 broadcast_loop 를 inference 큐
  consumer 로 교체하면 됨. ConnectionManager / 라우터 핸들러는 그대로.
- **재연결은 클라이언트 책임**: backend 가 재연결 어시스트 안 함 (단순화).
  frontend useDetectionStream 의 onclose 가 backoff 재연결 담당 (TODO).

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/main.py        ← lifespan 에서 task 시작/종료, router 등록
- services/backend/dummy_data.py  ← 더미 frame 생성기 (실제 통합 시 교체)
- services/backend/schemas.py     ← DetectionFrame 등 메시지 모델
- services/frontend/src/hooks/useDetectionStream.ts ← 이 endpoint 구독 훅
- services/frontend/nginx.conf    ← prod /ws 프록시 설정
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from db import save_collision_events_from_frame
from dummy_data import DummyFrameGenerator
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

# ── 모듈 레벨 설정 ──────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)

# 더미 broadcast 주기 (초). frontend 가 시각적으로 확인하기 좋은 1초.
# 실제 inference 통합 시에는 inference fps (15-30fps) 따라 달라짐.
BROADCAST_INTERVAL_SEC = 1.0

# 더미 프레임 생성기 영상 해상도 — frontend App.tsx 의 VIDEO_WIDTH/HEIGHT 와 일치 필요.
# 일치 안 하면 박스가 영상 위가 아닌 엉뚱한 위치에 그려짐 (overlay 좌표계 어긋남).
DUMMY_VIDEO_WIDTH = 1280
DUMMY_VIDEO_HEIGHT = 720

# /ws/detect 등록용 라우터 — main.py 가 include_router 로 마운트.
router = APIRouter()


# ── ConnectionManager ──────────────────────────────────────────────────────


class ConnectionManager:
    """현재 연결된 모든 WebSocket 클라이언트를 관리.

    책임:
    - connect: 연결 accept + set 추가
    - disconnect: set 에서 제거 (연결 close 는 호출자 책임)
    - broadcast: 모든 연결로 같은 메시지 송출. 송출 실패한 연결은 자동 제거.

    thread-safety:
        FastAPI 가 단일 asyncio event loop 라 별도 lock 불필요.
        멀티 worker (gunicorn -w N) 환경에선 worker 마다 ConnectionManager 인스턴스가
        따로 생기므로 fan-out 이 worker 단위로만 일어남 — Redis Pub/Sub 등으로
        worker 간 broadcast 가 필요해지면 별도 설계.
    """

    def __init__(self) -> None:
        # WeakSet 대신 일반 set — WebSocket 객체에 다른 참조가 사라지면 안 되기 때문.
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        """클라이언트 신규 연결을 accept 하고 등록."""
        await ws.accept()
        self._connections.add(ws)
        logger.info("WS connected: total=%d", len(self._connections))

    def disconnect(self, ws: WebSocket) -> None:
        """등록 해제. 실제 close 는 호출자 (예: 핸들러의 finally) 가 담당."""
        self._connections.discard(ws)
        logger.info("WS disconnected: total=%d", len(self._connections))

    async def broadcast(self, message: str) -> None:
        """모든 연결로 같은 텍스트 송출. 송출 실패한 연결은 즉시 제거.

        한 클라이언트의 send 실패가 다른 클라이언트 broadcast 를 막지 않도록
        try/except 로 개별 송출을 감싼다. 실패한 연결은 set 에서 제거 + close 시도.
        """
        # set 순회 중 변경 방지 — list 로 snapshot 만들고 순회.
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_text(message)
            except Exception as e:  # noqa: BLE001 — broadcast 격리가 우선순위
                logger.warning("WS send failed (%s) — marking disconnected", e)
                dead.append(ws)

        for ws in dead:
            self._connections.discard(ws)
            # ws.close() 가 실패할 수 있는 이유:
            #   send 에서 이미 끊김 감지된 connection 이라 라이브러리 입장에선
            #   '이미 닫힌 객체에 또 close 호출' → RuntimeError 가능.
            # 우리 의도: '깔끔하게 정리' 시도까진 하되 실패해도 OK (이미 정리된 거니).
            # → best-effort cleanup 패턴은 contextlib.suppress 로 명시적으로 표현.
            # (try/except/pass 와 동일 동작이지만 ruff SIM105 가 suppress 권장 — 의도 명확)
            with contextlib.suppress(Exception):
                await ws.close()

    @property
    def count(self) -> int:
        """현재 연결된 클라이언트 수 (모니터링/로그 용)."""
        return len(self._connections)


# 모듈 전역 단일 인스턴스 — 라우터 핸들러와 broadcast_loop 가 공유.
manager = ConnectionManager()


# ── /ws/detect 라우터 ─────────────────────────────────────────────────────


@router.websocket("/ws/detect")
async def detect_stream(ws: WebSocket) -> None:
    """클라이언트가 실시간 검출 결과를 구독하는 endpoint.

    동작:
        1. accept + ConnectionManager 에 등록
        2. broadcast_loop 또는 /internal/ingest 가 알아서 메시지 송출 — 이 핸들러는 끊길 때까지 대기
        3. 클라이언트가 끊으면 WebSocketDisconnect 예외 → finally 에서 정리

    클라이언트 → 서버 메시지는 현재 무시 — 미래에 ack/필터링/구독옵션 등에 사용 가능.
    """
    await manager.connect(ws)
    try:
        while True:
            # 클라이언트로부터 메시지 수신 대기 — 끊김 감지용. 받은 메시지는 현재 무시.
            # receive_text() 는 클라이언트가 끊으면 WebSocketDisconnect 예외 발생.
            await ws.receive_text()
    except WebSocketDisconnect:
        # 정상적인 클라이언트 종료 — 로그만 남기고 finally 에서 정리.
        logger.info("WS client disconnected")
    finally:
        manager.disconnect(ws)


# ── /internal/ingest — inference 가 detection 을 push 하는 endpoint ────────


@router.websocket("/internal/ingest")
async def ingest_stream(ws: WebSocket) -> None:
    """inference 컨테이너 가 detection 결과를 push 하는 endpoint.

    backend 는 받은 텍스트(DetectionFrame JSON)를 검증 없이 그대로 모든 frontend
    클라이언트(/ws/detect 구독자) 에게 fan-out. 검증을 안 하는 이유:
      - 매 프레임 (5-30Hz) Pydantic 파싱하면 CPU 낭비.
      - 스키마는 inference (producer) 가 책임 — 잘못된 메시지가 frontend 에서 visible 하면
        버그 추적이 빠르다 (silent drop 보다 fail-fast).

    "internal" 이라는 prefix:
      - 미래에 IP allowlist / mTLS / shared secret 같은 인증 적용 후보군 표시.
      - 현재는 docker network 내부에서만 접근 가능 (compose 가 외부 expose 안 함).

    단일 producer 가정:
      - inference 컨테이너 1개만 연결한다고 가정. 다중 inference (다중 카메라) 단계
        (Phase 8) 에서는 multiplexing/필터링 추가 필요.
      - 두 개 동시 연결되면 둘 다 broadcast 됨 → frame_id 중복 가능.
    """
    await ws.accept()
    logger.info("Ingest WS connected (inference producer)")
    try:
        while True:
            # inference 가 보낸 DetectionFrame JSON. 그대로 fan-out.
            msg = await ws.receive_text()
            await manager.broadcast(msg)
            try:
                saved_count = await save_collision_events_from_frame(msg)
            except Exception as e:  # noqa: BLE001
                logger.exception("Failed to persist collision events: %s", e)
            else:
                if saved_count:
                    logger.info("Persisted %d collision event(s)", saved_count)
    except WebSocketDisconnect:
        logger.info("Ingest WS disconnected (inference producer)")
    except Exception as e:  # noqa: BLE001
        # producer 예외 격리 — 한 inference 의 예외가 backend 서버를 죽이면 안 됨.
        logger.exception("Ingest WS error: %s", e)


# ── broadcast_loop — 백그라운드 더미 송출 task ────────────────────────────


async def _broadcast_loop() -> None:
    """1초 주기로 더미 DetectionFrame 을 모든 연결에 broadcast (fallback 전용).

    inference 가 정상 동작하면 /internal/ingest 가 진짜 메시지를 fan-out 하므로
    이 task 는 안 띄움 (USE_DUMMY_BROADCAST=false, default). inference 가 죽었거나
    아직 안 띄운 상태에서 frontend 만 띄워서 UI 검증할 때 USE_DUMMY_BROADCAST=true
    로 켜면 이 task 가 더미 frame 을 만들어 broadcast.
    """
    generator = DummyFrameGenerator(
        num_tracks=4,
        video_width=DUMMY_VIDEO_WIDTH,
        video_height=DUMMY_VIDEO_HEIGHT,
    )
    logger.info("broadcast_loop started (interval=%ss)", BROADCAST_INTERVAL_SEC)
    try:
        while True:
            await asyncio.sleep(BROADCAST_INTERVAL_SEC)
            # 연결이 0 개일 때도 frame 은 만들어둠 — fallback 모드에서 DB 저장만
            # 검증할 수 있게. (frame 1개 생성 비용은 무시할 수준)
            frame = generator.next_frame()
            # exclude_none=True: Pydantic 모델에서 값이 None 인 필드는 JSON 에 아예 안 넣음.
            # (기본 동작은 None 을 null 로 넣어버림)
            # 이걸 켜는 이유: frontend 의 'risk?: number' 같은 옵셔널 타입 (undefined 허용)
            # 과 정합 맞추려고. 안 켜면 frontend 가 'null vs undefined' 로 오작동.
            # 자세한 배경 → docs/learning/14-typescript-primer.md (예정).
            msg = frame.model_dump_json(exclude_none=True)
            try:
                saved_count = await save_collision_events_from_frame(msg)
            except Exception as e:  # noqa: BLE001
                logger.exception("Failed to persist dummy collision events: %s", e)
            else:
                if saved_count:
                    logger.info("Persisted %d dummy collision event(s)", saved_count)
            if manager.count == 0:
                continue  # 보낼 곳 없으면 broadcast 만 스킵.
            await manager.broadcast(msg)
    except asyncio.CancelledError:
        logger.info("broadcast_loop cancelled")
        raise


async def start_broadcast_loop() -> asyncio.Task:
    """lifespan startup 에서 호출. asyncio Task 반환 → shutdown 에서 cancel 용."""
    return asyncio.create_task(_broadcast_loop(), name="broadcast_loop")


async def stop_broadcast_loop(task: asyncio.Task) -> None:
    """lifespan shutdown 에서 호출. task cancel + 마무리 대기.

    동작:
        1. task.cancel() — 실행 중인 task 의 다음 await 지점에서 CancelledError raise.
           이 시그널을 받은 _broadcast_loop 가 except 절에서 정리 + 재발생.
        2. await task — task 가 완전히 끝날 때까지 대기. 정리 코드 실행 보장.
        3. CancelledError 가 await 지점으로 전파되는데, 이는 '정상 취소' 신호라
           무시 (suppress) — 에러 아님.

    왜 이렇게까지 하나?
        - 그냥 두면 asyncio event loop 종료 시 task 가 강제 cancel → cleanup 못 함.
        - 명시적 cancel + await 으로 graceful shutdown 보장.
        - 운영 환경의 SIGTERM (Ctrl+C, docker stop, k8s rolling update) 처리 핵심.
    """
    task.cancel()
    # CancelledError 는 정상 취소의 흔적 — except/pass 대신 contextlib.suppress 사용
    # (ruff SIM105 룰 권장. try/except/pass 와 동일 동작이지만 의도가 명시적).
    with contextlib.suppress(asyncio.CancelledError):
        await task
