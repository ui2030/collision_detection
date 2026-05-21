# backend PostgreSQL 연결과 충돌 이벤트 저장을 담당하는 모듈
"""
File: services/backend/db.py

backend 서비스의 PostgreSQL 연결과 저장 헬퍼.

이번 walking skeleton PR 에서는 SQLAㅂlchemy async engine, ORM 모델, startup 테이블 생성,
DetectionFrame JSON 에서 alert row 를 저장하는 작은 헬퍼를 이 파일 하나에 둔다.
이유: repo 의 pre-commit 5-file limit 안에서 "backend 로 들어온 alert 가 PostgreSQL 에
저장된다" 는 흐름을 한 번 증명하기 위함.
"""

import json
import logging
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import BigInteger, DateTime, Float, Index, Integer, String, delete, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://collision:collision@localhost:5432/collision",
)

engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
async_session_factory = async_sessionmaker(
    engine,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """모든 SQLAlchemy ORM 모델이 상속하는 base class."""


class CollisionEvent(Base):
    """DB 에 저장되는 충돌 위험 이벤트.

    현재 streaming schema 는 위험한 객체 쌍마다 CollisionAlert 를 1개씩 만든다.
    예: (a, b), (b, c), (c, a)

    그런데 DB 컬럼은 track_id_a / track_id_b 로 고정하지 않고 JSONB 배열로 둔다.
    이유: 나중에 "세 객체가 하나의 위험 군집" 같은 group event 를 저장해야 할 때
    [a, b, c] 형태로 확장할 수 있게 하기 위함. 지금 pair alert 는 [a, b] 로 저장된다.
    """

    __tablename__ = "collision_events"
    __table_args__ = (
        # GET /events 쿼리 패턴: ORDER BY created_at DESC + risk 범위 필터.
        # 두 단일 인덱스로 분리 — PostgreSQL optimizer 가 조합해서 사용.
        # 주의: create_all 은 테이블 없을 때만 생성. 기존 DB 에 인덱스 추가하려면 Alembic 필요.
        Index("ix_collision_events_created_at", "created_at"),
        Index("ix_collision_events_risk", "risk"),
        # 카메라별 최근 이벤트 조회 패턴 — GET /events?cam_id=... + ORDER BY created_at.
        Index("ix_collision_events_cam_id", "cam_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    frame_id: Mapped[int] = mapped_column(Integer, nullable=False)
    message_ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

    # 어느 카메라에서 발생한 이벤트인지. inference 가 DetectionFrame.cam_id 로 보내는
    # 값 ("cam-01", "cam-02" 등). multi-camera 환경에서 카메라별 통계/필터에 필수.
    # nullable=True 인 이유: 이 컬럼 추가 이전에 저장된 row 들은 cam_id 가 없음
    # (backfill 안 함 — 단일 카메라 시절 데이터라 의미 추정 어려움).
    cam_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    track_ids: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    risk: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ttc_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_point: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # 경고 발생 시점 관련 트랙들의 bbox/speed 스냅샷.
    # 형식: [{"track_id": 1, "class_name": "forklift", "bbox": {...}, "vx": 1.2, "vy": -0.5}, ...]
    tracks_snapshot: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)

    # 이벤트 발생 직전 N초간의 추론 결과 스냅샷 배열 (inference ring buffer flush).
    # 각 원소: {frame_id, timestamp, tracks: [{track_id, class_name, bbox, risk, vx, vy}]}
    ring_buffer: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)

    # 충돌 에피소드 ID (UUID4, 36자). inference 가 에피소드 시작 시 생성해서
    # 종료 전까지 매 프레임에 포함. 같은 에피소드의 모든 DB 행이 동일한 값을 가짐
    # → GROUP BY episode_id 로 "사건 단위" 집계 가능.
    episode_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    def __repr__(self) -> str:
        """로그 / 디버깅에서 보기 좋은 문자열 표현."""
        return (
            f"CollisionEvent(id={self.id}, frame_id={self.frame_id}, "
            f"track_ids={self.track_ids}, risk={self.risk:.2f})"
        )


async def init_db() -> None:
    """DB 테이블이 없으면 생성. 기존 테이블엔 누락 컬럼만 추가."""
    from sqlalchemy import text

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # create_all 은 새 테이블만 만든다. 기존 테이블에 컬럼 추가는 Alembic 없이 이렇게 처리.
        await conn.execute(
            text("ALTER TABLE collision_events ADD COLUMN IF NOT EXISTS tracks_snapshot JSONB")
        )
        # image_url 제거 결정 (2026-05-15) — NVR이 영상 저장 담당, 별도 이미지 저장 불필요.
        await conn.execute(text("ALTER TABLE collision_events DROP COLUMN IF EXISTS image_url"))
        await conn.execute(
            text("ALTER TABLE collision_events ADD COLUMN IF NOT EXISTS ring_buffer JSONB")
        )
        await conn.execute(
            text("ALTER TABLE collision_events ADD COLUMN IF NOT EXISTS episode_id VARCHAR(36)")
        )
        # cam_id 컬럼 + 카메라별 조회 인덱스 — multi-camera 지원.
        # 기존 row 들은 cam_id NULL 로 남음 (단일 카메라 시절이라 의미 추정 X).
        await conn.execute(
            text("ALTER TABLE collision_events ADD COLUMN IF NOT EXISTS cam_id VARCHAR(32)")
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_collision_events_cam_id "
                "ON collision_events (cam_id)"
            )
        )
    logger.info("DB initialized: %s", _safe_database_url(DATABASE_URL))


async def save_collision_events_from_frame(message: str) -> int:
    """DetectionFrame JSON 메시지 1개에서 CollisionAlert 들만 DB 에 저장.

    streaming fan-out 은 모든 frame 을 frontend 로 보낸다. 하지만 PostgreSQL 에는
    alerts 만 저장한다.
    """
    try:
        frame = json.loads(message)
    except json.JSONDecodeError as e:
        logger.error("잘못된 JSON 형식이 들어와 파싱을 건너뜁니다: %s", e)
        return 0

    alerts = frame.get("alerts") or []
    if not alerts:
        return 0

    # track_id → track 정보 맵 (bbox/speed 스냅샷 추출용)
    tracks_by_id: dict[int, dict] = {
        t["track_id"]: t for t in (frame.get("tracks") or []) if "track_id" in t
    }

    # 에피소드 종료 시 inference 가 DetectionFrame.ring_buffer 에 담아 보낸다.
    # ring_buffer 는 이번 프레임의 첫 번째 CollisionEvent 에만 한 번 붙인다 (중복 저장 방지).
    frame_ring_buffer: list | None = frame.get("ring_buffer") or None
    # episode_id 는 에피소드가 활성 중인 모든 프레임에 포함되며, 모든 alert 행에 동일하게 복사.
    frame_episode_id: str | None = frame.get("episode_id") or None
    # 어느 카메라에서 발생한 frame 인지 — 모든 alert 가 같은 frame 소속이라 한 번만 읽음.
    # multi-camera 환경에서 카메라별 통계/필터에 필수. inference 가 항상 채워 보내지만
    # 이상한 메시지 대비 안전하게 .get(...) 사용 (없으면 None → 기존 row 와 동일 의미).
    frame_cam_id: str | None = frame.get("cam_id") or None
    is_first_event = True

    events: list[CollisionEvent] = []
    for alert in alerts:
        track_ids = list(alert.get("track_ids") or [])
        if len(track_ids) < 2:
            logger.warning("유효하지 않은 track_ids 스킵: %s", track_ids)
            continue

        try:
            risk_value = alert.get("risk")
            if risk_value is None:
                logger.warning("alert 내부에 'risk' 점수가 누락되어 스킵합니다.")
                continue

            # 경고 관련 트랙의 bbox + 속도 스냅샷 저장
            snapshot = []
            for tid in track_ids:
                t = tracks_by_id.get(tid)
                if t:
                    snapshot.append(
                        {
                            "track_id": tid,
                            "class_name": t.get("class_name"),
                            "bbox": t.get("bbox"),
                            "vx": (t.get("direction") or {}).get("vx"),
                            "vy": (t.get("direction") or {}).get("vy"),
                        }
                    )

            events.append(
                CollisionEvent(
                    frame_id=int(frame.get("frame_id", 0)),
                    message_ts_ms=int(frame.get("timestamp", 0)),
                    cam_id=frame_cam_id,
                    track_ids=track_ids,
                    risk=float(risk_value),
                    reason=alert.get("reason"),
                    ttc_seconds=alert.get("ttc_seconds"),
                    predicted_point=alert.get("predicted_point"),
                    tracks_snapshot=snapshot if snapshot else None,
                    ring_buffer=frame_ring_buffer if is_first_event else None,
                    episode_id=frame_episode_id,
                )
            )
            is_first_event = False
        except (ValueError, TypeError) as e:
            logger.error("데이터 타입 변환 에러로 알럿 데이터 저장 스킵: %s", e)
            continue

    if not events:
        return 0

    async with async_session_factory() as session:
        session.add_all(events)
        await session.commit()

    return len(events)


async def cleanup_old_events(retention_days: int) -> int:
    """보존 기간 초과 이벤트 삭제. 삭제된 건수 반환.

    데이터 거버넌스 정책(docs/data-governance.md)에 따라 오래된 이벤트를 제거.
    retention_days 값은 governance.py 의 EVENT_RETENTION_DAYS 를 넘겨받아 사용.

    호출 시점:
        1. 앱 lifespan startup 시 1회 자동 실행 (main.py 참고).
        2. POST /admin/cleanup 엔드포인트로 수동 트리거.
    """
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    async with async_session_factory() as session:
        result = await session.execute(
            delete(CollisionEvent).where(CollisionEvent.created_at < cutoff)
        )
        await session.commit()
    deleted: int = result.rowcount
    logger.info(
        "cleanup_old_events: %d건 삭제 (보존 %d일, cutoff=%s)",
        deleted,
        retention_days,
        cutoff.date(),
    )
    return deleted


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI endpoint 에서 요청 단위 DB session 이 필요할 때 쓰는 dependency."""
    async with async_session_factory() as session:
        yield session


def _safe_database_url(url: str) -> str:
    """로그에 DB host/db 는 보이되 password 는 숨긴다."""
    if "://" not in url or "@" not in url:
        return url

    scheme, rest = url.split("://", 1)
    credentials, host_part = rest.split("@", 1)
    user = credentials.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host_part}"
