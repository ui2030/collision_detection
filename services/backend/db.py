# backend PostgreSQL 연결과 충돌 이벤트 저장을 담당하는 모듈
"""
File: services/backend/db.py

backend 서비스의 PostgreSQL 연결과 저장 헬퍼.

이번 walking skeleton PR 에서는 SQLAlchemy async engine, ORM 모델, startup 테이블 생성,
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
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    frame_id: Mapped[int] = mapped_column(Integer, nullable=False)
    message_ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

    track_ids: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    risk: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ttc_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_point: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    def __repr__(self) -> str:
        """로그 / 디버깅에서 보기 좋은 문자열 표현."""
        return (
            f"CollisionEvent(id={self.id}, frame_id={self.frame_id}, "
            f"track_ids={self.track_ids}, risk={self.risk:.2f})"
        )


async def init_db() -> None:
    """DB 테이블이 없으면 생성.

    현재는 테이블 1개짜리 skeleton 이라 create_all 로 시작해도 충분하다.
    컬럼 변경이 생기는 순간 Alembic 마이그레이션으로 전환해야 한다.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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

    events: list[CollisionEvent] = []
    for alert in alerts:
        track_ids = list(alert.get("track_ids") or [])
        if len(track_ids) < 2:
            logger.warning("유효하지 않은 track_ids 스킵: %s", track_ids)
            continue

        # 🚨 현업의 방어적 프로그래밍 포인트: alert["risk"] 대신 alert.get()과 예외처리 사용
        # 데이터에 risk 값이 누락되어 있어도 서버가 터지지 않도록 보호합니다.
        try:
            risk_value = alert.get("risk")
            if risk_value is None:
                logger.warning("alert 내부에 'risk' 점수가 누락되어 스킵합니다.")
                continue

            events.append(
                CollisionEvent(
                    frame_id=int(frame.get("frame_id", 0)),
                    message_ts_ms=int(frame.get("timestamp", 0)),
                    track_ids=track_ids,
                    risk=float(risk_value),
                    reason=alert.get("reason"),
                    ttc_seconds=alert.get("ttc_seconds"),
                    predicted_point=alert.get("predicted_point"),
                )
            )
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
