"""
File: services/backend/streaming.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
실시간 검출 결과 broadcast — WebSocket 연결 관리 + 1초 주기 더미 데이터 송출.

세 가지 책임:
1. ConnectionManager  — 연결된 모든 WebSocket 클라이언트를 set 으로 관리
2. /ws/detect 핸들러   — 신규 연결 accept, 끊김 처리, ConnectionManager 등록
3. broadcast_loop      — 백그라운드 asyncio task. 1초 주기로 더미 frame 생성/송출

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- frontend (useDetectionStream 훅) 와 inference 사이의 fan-out 지점.
  inference 가 한 메시지 만들면 backend 가 모든 frontend 클라이언트에게 복사 송출.
- inference 미구현 동안 dummy_data 로 연결/통신 검증 가능.
- 인증/필터링/권한별 broadcast 같은 backend 책임을 한 모듈에 응집.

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
        2. broadcast_loop 가 알아서 메시지 송출 — 이 핸들러는 클라이언트 끊길 때까지 대기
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


# ── broadcast_loop — 백그라운드 더미 송출 task ────────────────────────────


async def _broadcast_loop() -> None:
    """1초 주기로 더미 DetectionFrame 을 모든 연결에 broadcast.

    실제 inference 통합 시 이 함수를 inference 큐 consumer 로 교체:
        async for frame in inference_queue:
            await manager.broadcast(frame.model_dump_json())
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
            # 연결이 0 개일 때도 frame 은 만들어둠 — 다음 연결 시 즉시 첫 메시지 갈 수 있게.
            # (성능상 부담 없음 — frame 1개 생성 비용 무시할 수준)
            frame = generator.next_frame()
            if manager.count == 0:
                continue  # 보낼 곳 없으면 broadcast 스킵.
            # exclude_none=True: Pydantic 모델에서 값이 None 인 필드는 JSON 에 아예 안 넣음.
            # (기본 동작은 None 을 null 로 넣어버림)
            # 이걸 켜는 이유: frontend 의 'risk?: number' 같은 옵셔널 타입 (undefined 허용)
            # 과 정합 맞추려고. 안 켜면 frontend 가 'null vs undefined' 로 오작동.
            # 자세한 배경 → docs/learning/14-typescript-primer.md (예정).
            await manager.broadcast(frame.model_dump_json(exclude_none=True))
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
