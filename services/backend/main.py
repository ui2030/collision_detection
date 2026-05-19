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
REST (대시보드):
  GET  /events             충돌 이벤트 목록 — 페이지네이션 + 위험 단계 필터
  GET  /stats/summary      오늘 KPI 카드 (총 건수, 단계별 건수, 최신 risk)
  GET  /stats/hourly       시간대별 이벤트 건수 (바 차트용, 기본 24h)
  GET  /stats/detection-counts 30분 등 지정 간격별 이벤트 건수
  GET  /stats/risk-type    위험 유형별 분포 (도넛 차트용, reason 기반)
  GET  /cameras            카메라 목록 + 연결 상태 (현재 mock-camera 고정값)
  GET  /system/status      백엔드 업타임 + 카메라 수
  GET  /heatmap            충돌 예측 좌표 히트맵 데이터
  GET  /stats/risk-history 위험도 점수 시계열 (라인 차트용, 최근 N분)
  GET  /zones              구역별 위험 현황 (predicted_point x좌표 기반 4구역 분류)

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
- 컨테이너 시작 시 lifespan startup → DB 초기화 + 보존기간 정책 1회 실행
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
- services/backend/Dockerfile    ← 컨테이너 빌드/실행 정의
- docker-compose.yml             ← 포트 매핑 8080
"""

import logging
import os
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from db import CollisionEvent, cleanup_old_events, get_session, init_db
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from governance import ADMIN_API_KEY, EVENT_RETENTION_DAYS
from schemas import (
    CameraInfo,
    CamerasResponse,
    CleanupResponse,
    EpisodeItem,
    EpisodesResponse,
    EventItem,
    EventsResponse,
    HeatmapPoint,
    HeatmapResponse,
    DetectionCountBucket,
    HourlyBucket,
    LevelCounts,
    RiskHistoryPoint,
    RiskHistoryResponse,
    RiskTrendBucket,
    RiskTrendResponse,
    RiskTypeResponse,
    StatsDetectionCountsResponse,
    StatsHourlyResponse,
    StatsSummaryResponse,
    SystemStatusResponse,
    VideoResultResponse,
    VideoUploadResponse,
    ZoneRiskLevel,
    ZonesResponse,
    ZoneStatus,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from streaming import router as streaming_router

# FastAPI Depends 를 Annotated 로 감싸면 B008 lint 에러 없이 DI 가능.
# argument default 에 Depends() 직접 쓰면 ruff B008 위반.
# 상세: docs/learning/18-fastapi-annotated-depends.md
SessionDep = Annotated[AsyncSession, Depends(get_session)]

# 앱 시작 시각 — /system/status 업타임 계산에 사용.
_APP_START_TIME = datetime.now(UTC)

# 카메라 목록 (현재 고정값 — 카메라 관리 API 구현 후 DB 이관 예정).
# 영상 소스 교체 시: 환경변수 CAMERA_1_URL / CAMERA_2_URL 만 변경하면 됨.
# 실제 2번 카메라 연결 전까지 cam-02 는 cam-01 과 동일 스트림을 기본으로 사용.
# 구역 설정 (config 기반 mock — zone_id 컬럼 추가 후 DB 이관 예정).
# 영상 폭 ~640px 기준으로 x좌표를 4등분해서 구역 분류.
# 실제 카메라 해상도가 다르면 x_max 값을 조정.
_ZONE_CONFIGS: list[dict] = [
    {"id": "zone-01", "name": "정문 통로", "x_min": 0.0, "x_max": 160.0},
    {"id": "zone-02", "name": "창고 입구", "x_min": 160.0, "x_max": 320.0},
    {"id": "zone-03", "name": "작업장 A", "x_min": 320.0, "x_max": 480.0},
    {"id": "zone-04", "name": "작업장 B", "x_min": 480.0, "x_max": 9999.0},
]


def _max_risk_to_zone_level(max_risk: float, event_count: int) -> ZoneRiskLevel:
    """최대 risk 점수 → 구역 위험 단계 변환."""
    if event_count == 0 or max_risk < 0.3:
        return "정상"
    if max_risk < 0.6:
        return "주의"
    if max_risk < 0.8:
        return "위험"
    return "긴급"


_CAMERAS: list[CameraInfo] = [
    CameraInfo(
        id="cam-01",
        name="CAM 01",
        location="1층 자재창고 입구",
        # frontend 가 직접 표시 가능한 MJPEG 경로 (Vite proxy / Nginx 가 inference 로 forward).
        # 브라우저는 RTSP 직접 못 봐서 MJPEG 으로 통일.
        stream_url="/stream/cam-01.mjpg",
        status="online",
    ),
    CameraInfo(
        id="cam-02",
        name="CAM 02",
        location="1층 자재 구역",
        stream_url="/stream/cam-02.mjpg",
        # status 는 백엔드 측 "등록되어 있음" 의미 — 실제 영상 가용성은 frontend 가
        # <img onError> 또는 WS 메시지 부재로 별도 감지해서 "오프라인" 표시.
        # 카메라 등록 CRUD API (POST/PATCH/DELETE) 도입 시 DB 기반으로 진화.
        status="online",
    ),
]

logger = logging.getLogger(__name__)

# ── 시간대 헬퍼 ────────────────────────────────────────────────────────────
# DB 의 created_at 은 timestamptz (UTC) 저장. "오늘" 기준은 한국 운영자 시점
# 이라 KST 자정 ~ 다음 KST 자정 으로 잡아야 함. UTC 자정 (= KST 09:00) 으로
# 자르면 KST 0~9 시 사건이 "어제" 로 빠져서 KPI 카드가 매일 오전에 0 으로
# 리셋되는 것처럼 보임.
_KST = ZoneInfo("Asia/Seoul")


def today_start_utc() -> datetime:
    """한국 운영자 시점 "오늘 자정" 을 UTC aware datetime 으로 반환.

    DB (timestamptz) 의 created_at 과 그대로 비교 가능. 예:
        KST 2026-05-21 00:00 → UTC 2026-05-20 15:00.
    """
    return datetime.now(_KST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


# ── 설정 ──────────────────────────────────────────────────────────────────

# 추론 서버 주소. docker-compose 에서 INFERENCE_URL 환경변수로 주입.
# 컨테이너 내부 네트워크에서는 서비스명(inference) 으로 DNS 해석.
# 예: docker-compose.yml → environment: INFERENCE_URL=http://inference:8000
INFERENCE_URL = os.getenv("INFERENCE_URL", "http://localhost:8000")


# ── 위험 단계 기준 ────────────────────────────────────────────────────────
# schemas.py 의 RiskLevel Literal 과 동기화. 바꿀 때 두 곳 함께 수정.
RISK_THRESHOLDS: dict[str, tuple[float, float]] = {
    "주의": (0.3, 0.6),
    "경고": (0.6, 0.8),
    "위험": (0.8, 1.01),  # 1.01 은 risk=1.0 을 포함하기 위한 상한
}


def _risk_to_level(risk: float) -> str:
    if risk >= 0.8:
        return "위험"
    if risk >= 0.6:
        return "경고"
    return "주의"


# reason 필드 → 한국어 레이블 매핑. schemas.py RiskTypeResponse 주석과 동기화.
REASON_LABEL_MAP: dict[str, str] = {
    "fast_approach": "접근",
    "collision_path": "교차",
    "sudden_stop": "추월",
    "collision": "충돌",
}


def _reason_to_korean(reason: str | None) -> str:
    if reason is None:
        return "기타"
    return REASON_LABEL_MAP.get(reason, "기타")


# MVP 단계: batch video 상태는 아직 메모리 dict 로 관리.
# 실시간 CollisionEvent 는 PostgreSQL skeleton 으로 영구 저장 준비 시작.
# 왜 PostgreSQL 인지 → docs/learning/12-why-postgresql.md (예정).
# key: video_id (UUID str), value: {"status": VideoStatus, "events": list}
_videos: dict[str, dict] = {}


# ── lifespan — 앱 시작/종료 시 백그라운드 task 관리 ──────────────────────


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """앱 lifecycle 훅.

    startup:
        - PostgreSQL 연결 + ORM 테이블 생성 (walking skeleton).
        - 데이터 거버넌스 정책에 따라 보존 기간 초과 이벤트 1회 자동 삭제.
        - 이후 backend 는 라우팅/팬아웃만 수행 — inference 가 /internal/ingest 로
          push 한 DetectionFrame 을 frontend WS 구독자에게 그대로 broadcast.
    shutdown:
        - ConnectionManager 의 WS 연결은 uvicorn graceful shutdown 이 자체 정리.
    """
    await init_db()
    await cleanup_old_events(EVENT_RETENTION_DAYS)  # 보존 기간 초과 이벤트 자동 삭제

    logger.info("backend ready — fan-out only; inference push at /internal/ingest")
    yield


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


# ── 대시보드 REST ─────────────────────────────────────────────────────────


@app.get("/events", response_model=EventsResponse)
async def get_events(
    session: SessionDep,  # Annotated DI — argument default 에 Depends() 쓰는 것보다 lint-safe
    limit: int = Query(20, ge=1, le=100, description="페이지당 건수 (최대 100)"),
    offset: int = Query(0, ge=0, description="건너뛸 건수"),
    level: str | None = Query(None, description="위험 단계 필터: 주의 | 경고 | 위험"),
) -> EventsResponse:
    """충돌 이벤트 목록 — 최신순 정렬, 페이지네이션.

    level 파라미터로 위험 단계 필터링 가능:
      ?level=주의  → risk 0.3 ~ 0.6 미만
      ?level=경고  → risk 0.6 ~ 0.8 미만
      ?level=위험  → risk 0.8 이상
      (파라미터 없음) → 전체

    응답의 total 은 필터 조건 포함 전체 건수 — 프론트 페이지네이션에서 총 페이지 수 계산용.
    """
    stmt = select(CollisionEvent).order_by(CollisionEvent.created_at.desc())
    count_stmt = select(func.count()).select_from(CollisionEvent)

    if level in RISK_THRESHOLDS:
        lo, hi = RISK_THRESHOLDS[level]
        condition = (CollisionEvent.risk >= lo, CollisionEvent.risk < hi)
        stmt = stmt.where(*condition)
        count_stmt = count_stmt.where(*condition)

    total: int = (await session.execute(count_stmt)).scalar_one()
    rows = (await session.execute(stmt.limit(limit).offset(offset))).scalars().all()

    items = [
        EventItem(
            id=row.id,
            created_at=row.created_at,
            frame_id=row.frame_id,
            cam_id=row.cam_id,
            track_ids=row.track_ids,
            risk=row.risk,
            level=_risk_to_level(row.risk),  # type: ignore[arg-type]
            reason=row.reason,
            ttc_seconds=row.ttc_seconds,
            tracks_snapshot=row.tracks_snapshot,
            ring_buffer=row.ring_buffer,
            episode_id=row.episode_id,
        )
        for row in rows
    ]
    return EventsResponse(items=items, total=total, limit=limit, offset=offset)


@app.get("/events/episodes", response_model=EpisodesResponse)
async def get_event_episodes(
    session: SessionDep,
    limit: int = Query(20, ge=1, le=100, description="페이지당 사건 수 (최대 100)"),
    offset: int = Query(0, ge=0, description="건너뛸 사건 수"),
    since_hours: int = Query(24, ge=1, le=168, description="최근 N시간 안의 사건만 (1~168=일주일)"),
    cam_id: str | None = Query(None, description="특정 카메라만 필터 ('cam-01' 등)"),
    level: str | None = Query(None, description="위험 단계 필터: 주의 | 경고 | 위험"),
) -> EpisodesResponse:
    """사건(episode) 단위 집계 — "최근 알림" 패널용.

    같은 episode_id 의 frame row 들을 1줄로 묶어서 반환. 한 사고가 30 fps × 5초
    = 150 row 로 흘러와도 응답에선 1 item.

    episode_id NULL row (단발성 alert) 는 *제외* — 사건 단위 집계 의미 없음.
    더 자세한 spec / 화면 매핑: docs/api-contract/recent-alerts-episode-api.md
    """
    cutoff = datetime.now(UTC) - timedelta(hours=since_hours)

    # ── Step 1: episode 별 집계 (group by episode_id) ──────────────────────
    # MIN/MAX(created_at) = 사건 시작/종료, MAX(risk) = 사건 동안 가장 큰 위험,
    # COUNT(*) = 그 episode 가 throttle 통과한 frame row 수 (참고용).
    # cam_id 는 GROUP BY 에 같이 — 한 episode 안에서는 같은 카메라 (정상 케이스).
    base_where = [
        CollisionEvent.created_at >= cutoff,
        CollisionEvent.episode_id.isnot(None),
    ]
    if cam_id:
        base_where.append(CollisionEvent.cam_id == cam_id)

    agg_stmt = (
        select(
            CollisionEvent.episode_id,
            CollisionEvent.cam_id,
            func.min(CollisionEvent.created_at).label("started_at"),
            func.max(CollisionEvent.created_at).label("ended_at"),
            func.max(CollisionEvent.risk).label("max_risk"),
            func.count().label("frame_count"),
        )
        .where(*base_where)
        .group_by(CollisionEvent.episode_id, CollisionEvent.cam_id)
        .order_by(func.min(CollisionEvent.created_at).desc())
    )

    # level 필터는 HAVING — episode 의 max_risk 가 해당 단계에 속하는지.
    if level in RISK_THRESHOLDS:
        lo, hi = RISK_THRESHOLDS[level]
        agg_stmt = agg_stmt.having(
            func.max(CollisionEvent.risk) >= lo,
            func.max(CollisionEvent.risk) < hi,
        )

    # 총 사건 수 (페이지네이션 UI 용) — agg_stmt 의 subquery 로 count.
    total: int = (
        await session.execute(select(func.count()).select_from(agg_stmt.subquery()))
    ).scalar_one()

    agg_rows = (await session.execute(agg_stmt.limit(limit).offset(offset))).all()
    if not agg_rows:
        return EpisodesResponse(items=[], total=total, limit=limit, offset=offset)

    # ── Step 2: 각 episode 의 *첫 row* 의 tracks_snapshot + reason 추출 ────
    # track_classes / reason 은 사건 *시작 시점* 값을 보여줌 — frame 단위 변화는 무시.
    # episode_id IN (...) + ORDER BY created_at ASC 로 한 episode 당 첫 row 만 pick.
    # PostgreSQL DISTINCT ON 으로 한 번에 처리 (가장 효율).
    episode_ids = [row.episode_id for row in agg_rows]

    first_row_stmt = (
        select(
            CollisionEvent.episode_id,
            CollisionEvent.reason,
            CollisionEvent.tracks_snapshot,
        )
        .where(CollisionEvent.episode_id.in_(episode_ids))
        .order_by(CollisionEvent.episode_id, CollisionEvent.created_at.asc())
        .distinct(CollisionEvent.episode_id)  # PostgreSQL DISTINCT ON
    )
    first_rows = (await session.execute(first_row_stmt)).all()
    # episode_id → (reason, tracks_snapshot) 매핑.
    first_by_eid: dict[str, tuple[str | None, list[dict] | None]] = {
        r.episode_id: (r.reason, r.tracks_snapshot) for r in first_rows
    }

    # ── Step 3: 응답 조립 ──────────────────────────────────────────────────
    items: list[EpisodeItem] = []
    for row in agg_rows:
        reason, snapshot = first_by_eid.get(row.episode_id, (None, None))
        # tracks_snapshot 에서 첫 두 객체의 class_name 추출.
        # db.py 의 snapshot 생성이 track_ids 순서를 보장 → snapshot[0/1] 이 짝.
        track_classes: tuple[str, str] | None = None
        if snapshot and len(snapshot) >= 2:
            c0 = snapshot[0].get("class_name")
            c1 = snapshot[1].get("class_name")
            if c0 and c1:
                track_classes = (c0, c1)

        items.append(
            EpisodeItem(
                episode_id=row.episode_id,
                cam_id=row.cam_id,
                started_at=row.started_at,
                ended_at=row.ended_at,
                max_risk=row.max_risk,
                level=_risk_to_level(row.max_risk),  # type: ignore[arg-type]
                track_classes=track_classes,
                reason=reason,
                frame_count=row.frame_count,
            )
        )

    return EpisodesResponse(items=items, total=total, limit=limit, offset=offset)


@app.get("/stats/summary", response_model=StatsSummaryResponse)
async def get_stats_summary(
    session: SessionDep,
) -> StatsSummaryResponse:
    """오늘(UTC 자정 이후) *사건 단위* 집계 — 대시보드 KPI 카드용.

    이전 frame 단위 count 의 문제 (한 사건이 ~150 row 라 숫자 10배 부풀고, 사건이
    risk 0.5→0.9 변하면 주의/경고/위험 모두 카운트) 를 해결. episode_id 로 group
    by 해서:
      today_total : 오늘 발생한 *사건 수* (고유 episode_id).
      by_level    : 각 사건의 max_risk 기준 단계 분류 — *한 사건 = 한 단계만*.
      latest_risk : 가장 최근 *사건* 의 max_risk.
      top_risk_episode : 오늘 max(max_risk) 사건 1개 (최고 위험 객체 카드용).

    episode_id NULL row (단발성 alert) 는 통계에서 제외 — 사건 단위 의미 없음.

    오늘 기준: **KST 자정** (Asia/Seoul). 한국 운영자 시점 "오늘" 에 맞춤.
    UTC 자정 으로 자르면 KST 0~9 시 사건이 "어제" 로 빠져 카드가 매일 오전에
    리셋되는 것처럼 보임. 헬퍼 today_start_utc() 참고.
    """
    today_start = today_start_utc()

    # ── 사건 단위 집계 subquery ─────────────────────────────────────────────
    # 오늘의 episode 별 (episode_id, cam_id, started_at, ended_at, max_risk, frame_count).
    # 이걸 base 로 today_total / by_level / latest_risk / top_risk_episode 다 도출.
    today_episodes_stmt = (
        select(
            CollisionEvent.episode_id.label("episode_id"),
            CollisionEvent.cam_id.label("cam_id"),
            func.min(CollisionEvent.created_at).label("started_at"),
            func.max(CollisionEvent.created_at).label("ended_at"),
            func.max(CollisionEvent.risk).label("max_risk"),
            func.count().label("frame_count"),
        )
        .where(
            CollisionEvent.created_at >= today_start,
            CollisionEvent.episode_id.isnot(None),
        )
        .group_by(CollisionEvent.episode_id, CollisionEvent.cam_id)
        .subquery()
    )

    # today_total = 오늘 사건 수.
    today_total: int = (
        await session.execute(select(func.count()).select_from(today_episodes_stmt))
    ).scalar_one()

    # by_level = 사건의 max_risk 기준 분류. 한 사건은 한 단계에만.
    counts: dict[str, int] = {}
    for lv, (lo, hi) in RISK_THRESHOLDS.items():
        counts[lv] = (
            await session.execute(
                select(func.count())
                .select_from(today_episodes_stmt)
                .where(
                    today_episodes_stmt.c.max_risk >= lo,
                    today_episodes_stmt.c.max_risk < hi,
                )
            )
        ).scalar_one()

    # latest_risk = 가장 최근 *사건* 의 max_risk (started_at 가장 늦은 것).
    latest_risk: float | None = (
        await session.execute(
            select(today_episodes_stmt.c.max_risk)
            .order_by(today_episodes_stmt.c.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    # top_risk_episode = max(max_risk) 사건 1개. 동률이면 더 늦게 시작한 것.
    top_row = (
        await session.execute(
            select(
                today_episodes_stmt.c.episode_id,
                today_episodes_stmt.c.cam_id,
                today_episodes_stmt.c.started_at,
                today_episodes_stmt.c.ended_at,
                today_episodes_stmt.c.max_risk,
                today_episodes_stmt.c.frame_count,
            )
            .order_by(
                today_episodes_stmt.c.max_risk.desc(),
                today_episodes_stmt.c.started_at.desc(),
            )
            .limit(1)
        )
    ).one_or_none()

    top_risk_episode: EpisodeItem | None = None
    if top_row is not None:
        # top episode 의 첫 row 에서 track_ids + tracks_snapshot + reason 추출.
        first_row = (
            await session.execute(
                select(
                    CollisionEvent.track_ids,
                    CollisionEvent.tracks_snapshot,
                    CollisionEvent.reason,
                )
                .where(CollisionEvent.episode_id == top_row.episode_id)
                .order_by(CollisionEvent.created_at.asc())
                .limit(1)
            )
        ).one_or_none()

        track_ids: list[int] | None = None
        track_classes: tuple[str, str] | None = None
        reason: str | None = None
        if first_row is not None:
            track_ids = list(first_row.track_ids) if first_row.track_ids else None
            reason = first_row.reason
            snap = first_row.tracks_snapshot
            if snap and len(snap) >= 2:
                c0 = snap[0].get("class_name")
                c1 = snap[1].get("class_name")
                if c0 and c1:
                    track_classes = (c0, c1)

        top_risk_episode = EpisodeItem(
            episode_id=top_row.episode_id,
            cam_id=top_row.cam_id,
            started_at=top_row.started_at,
            ended_at=top_row.ended_at,
            max_risk=top_row.max_risk,
            level=_risk_to_level(top_row.max_risk),  # type: ignore[arg-type]
            track_ids=track_ids,
            track_classes=track_classes,
            reason=reason,
            frame_count=top_row.frame_count,
        )

    return StatsSummaryResponse(
        today_total=today_total,
        by_level=LevelCounts(**counts),
        latest_risk=latest_risk,
        top_risk_episode=top_risk_episode,
    )


@app.get("/stats/hourly", response_model=StatsHourlyResponse)
async def get_stats_hourly(
    session: SessionDep,
    hours: int = Query(24, ge=1, le=168, description="과거 몇 시간 조회 (최대 168 = 7일)"),
) -> StatsHourlyResponse:
    """시간대별 이벤트 건수 — 바 차트용.

    과거 N시간의 이벤트를 1시간 단위로 집계해서 반환.
    이벤트가 없는 시간대는 응답에 포함되지 않는다 — 프론트에서 0 으로 채워야 함.

    예: hours=24 → 오늘 0시~현재까지 시간대별 건수
        buckets = [
            {"hour": "2026-05-13T08:00:00Z", "count": 3},
            {"hour": "2026-05-13T11:00:00Z", "count": 7},
            ...
        ]
    """
    cutoff = datetime.now(UTC) - timedelta(hours=hours)

    # date_trunc('hour', ...) — PostgreSQL 함수. 분/초를 0으로 잘라 시간 시작점 반환.
    hour_col = func.date_trunc("hour", CollisionEvent.created_at)
    stmt = (
        select(hour_col.label("hour"), func.count().label("count"))
        .where(CollisionEvent.created_at >= cutoff)
        .group_by(hour_col)
        .order_by(hour_col)
    )

    rows = (await session.execute(stmt)).all()
    buckets = [HourlyBucket(hour=row.hour, count=row.count) for row in rows]
    return StatsHourlyResponse(buckets=buckets, hours=hours)


@app.get("/stats/detection-counts", response_model=StatsDetectionCountsResponse)
async def get_stats_detection_counts(
    session: SessionDep,
    hours: int = Query(24, ge=1, le=168, description="과거 몇 시간 조회 (최대 168 = 7일)"),
    interval_minutes: int = Query(30, ge=1, le=1440, description="집계 간격 분 단위"),
) -> StatsDetectionCountsResponse:
    """지정 간격별 이벤트 건수 — 위험 추세 그래프용.

    프론트의 시간대별 위험 추세는 30분 단위 tooltip을 사용하기로 했으므로,
    기존 /stats/hourly 와 별도로 interval_minutes 기반 집계 API를 제공한다.
    """
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    interval_seconds = interval_minutes * 60

    # PostgreSQL epoch 초를 interval_seconds로 내림해서 30분 등 지정 간격 bucket 생성.
    bucket_col = func.to_timestamp(
        func.floor(func.extract("epoch", CollisionEvent.created_at) / interval_seconds)
        * interval_seconds
    )

    stmt = (
        select(bucket_col.label("bucket_start"), func.count().label("count"))
        .where(CollisionEvent.created_at >= cutoff)
        .group_by(bucket_col)
        .order_by(bucket_col)
    )

    rows = (await session.execute(stmt)).all()
    buckets = [
        DetectionCountBucket(bucket_start=row.bucket_start, count=row.count) for row in rows
    ]
    return StatsDetectionCountsResponse(
        buckets=buckets,
        hours=hours,
        interval_minutes=interval_minutes,
    )


@app.get("/stats/risk-type", response_model=RiskTypeResponse)
async def get_stats_risk_type(
    session: SessionDep,
) -> RiskTypeResponse:
    """위험 유형별 이벤트 분포 — 도넛 차트용.

    DB 의 reason 필드 값을 한국어 레이블로 변환해서 집계:
        fast_approach  → 접근
        collision_path → 교차
        sudden_stop    → 추월
        collision      → 충돌
        None / 기타    → 기타

    reason 이 아직 inference 에서 채워지지 않아 전부 None 이면 모두 "기타" 로 집계됨.
    inference 에서 reason 값을 채우기 시작하면 자동으로 분류된다.
    """
    stmt = select(CollisionEvent.reason, func.count().label("count")).group_by(
        CollisionEvent.reason
    )
    rows = (await session.execute(stmt)).all()

    counts: dict[str, int] = {"접근": 0, "교차": 0, "추월": 0, "충돌": 0, "기타": 0}
    for row in rows:
        label = _reason_to_korean(row.reason)
        counts[label] += row.count

    return RiskTypeResponse(**counts, total=sum(counts.values()))


@app.get("/cameras", response_model=CamerasResponse)
def get_cameras() -> CamerasResponse:
    """카메라 목록 + 연결 상태.

    현재는 docker-compose 의 mock-camera(mediamtx RTSP) 2대를 고정값으로 반환.
    실제 카메라 등록/삭제 기능은 별도 API 로 구현 후 DB 연동 예정.
    영상 소스 교체 시: docker-compose.yml 의 CAMERA_1_URL / CAMERA_2_URL 환경변수만 변경.
    """
    return CamerasResponse(cameras=_CAMERAS, total=len(_CAMERAS))


@app.get("/system/status", response_model=SystemStatusResponse)
def get_system_status() -> SystemStatusResponse:
    """백엔드 시스템 상태 — 업타임 + 카메라 수.

    uptime_seconds: 이 프로세스가 시작된 후 경과한 초.
    psutil 미사용 — CPU/메모리 지표는 향후 추가 예정.
    """
    uptime = int((datetime.now(UTC) - _APP_START_TIME).total_seconds())
    return SystemStatusResponse(
        uptime_seconds=uptime,
        camera_count=len(_CAMERAS),
    )


@app.get("/heatmap", response_model=HeatmapResponse)
async def get_heatmap(
    session: SessionDep,
) -> HeatmapResponse:
    """충돌 예측 좌표 히트맵 데이터.

    collision_events.predicted_point (JSONB) 에서 x, y 좌표를 추출해서
    20px 격자로 반올림 후 집계한다.

    20px 격자 클러스터링 이유:
        픽셀 단위 정확값을 그대로 쓰면 같은 위치도 좌표가 달라 히트맵이 분산됨.
        20px 격자로 묶으면 근접 이벤트들이 하나의 핫스팟으로 표현됨.

    predicted_point 가 없는 이벤트(None)는 집계에서 제외.
    """
    stmt = select(CollisionEvent.predicted_point).where(CollisionEvent.predicted_point.isnot(None))
    rows = (await session.execute(stmt)).scalars().all()
    total_events = len(rows)

    coord_counts: Counter[tuple[float, float]] = Counter()
    for pp in rows:
        if pp and "x" in pp and "y" in pp:
            # 20px 격자로 반올림해서 근접 이벤트 클러스터링
            gx = round(pp["x"] / 20) * 20
            gy = round(pp["y"] / 20) * 20
            coord_counts[(gx, gy)] += 1

    points = [HeatmapPoint(x=x, y=y, weight=w) for (x, y), w in coord_counts.most_common()]
    return HeatmapResponse(points=points, total_events=total_events)


@app.get("/stats/risk-history", response_model=RiskHistoryResponse)
async def get_stats_risk_history(
    session: SessionDep,
    minutes: int = Query(60, ge=1, le=1440, description="최근 몇 분 조회 (최대 1440 = 24h)"),
) -> RiskHistoryResponse:
    """위험도 점수 시계열 — 라인 차트용.

    최근 N분 이내 발생한 CollisionEvent 의 (created_at, risk) 를 시간순으로 반환.
    /stats/hourly 가 이벤트 건수를 집계하는 것과 달리,
    이 엔드포인트는 risk 값 자체의 변화 추세를 보여준다.

    프론트에서 각 포인트를 라인 차트 데이터 포인트로 사용:
      x축 = timestamp, y축 = risk (0.0 ~ 1.0)

    이벤트가 없으면 빈 배열 반환 — 프론트에서 "데이터 없음" 표시 처리 필요.
    """
    cutoff = datetime.now(UTC) - timedelta(minutes=minutes)

    stmt = (
        select(CollisionEvent.created_at, CollisionEvent.risk)
        .where(CollisionEvent.created_at >= cutoff)
        .order_by(CollisionEvent.created_at.asc())  # 오래된 것 → 최신 순 (라인 차트 x축 방향)
    )
    rows = (await session.execute(stmt)).all()

    points = [RiskHistoryPoint(timestamp=row.created_at, risk=row.risk) for row in rows]
    return RiskHistoryResponse(points=points, minutes=minutes)


@app.get("/stats/risk-trend", response_model=RiskTrendResponse)
async def get_stats_risk_trend(
    session: SessionDep,
    hours: int = Query(24, ge=1, le=168, description="과거 N 시간 조회 (기본 24h)"),
    bucket_minutes: int = Query(30, ge=5, le=120, description="bucket 크기 (분, 기본 30)"),
) -> RiskTrendResponse:
    """시간대별 위험 추세 — *사건(episode) 단위* 집계. "시간대별 위험 추세" 차트용.

    두 라인 데이터를 한 번에 반환:
        max_risk       = 이 bucket 안 사건들의 가장 큰 max_risk (위험 점수)
        episode_count  = 이 bucket 안에 *시작한* 사건 수 (위험 감지 건수)

    "frame 단위 카운트가 아닌 *episode 단위*" 가 핵심. 같은 사고가 30 fps × 5초
    = ~150 row 라도 *1 사건* 으로만 카운트.

    bucket 기준: episode 의 *시작 시각* (= 그 episode 의 첫 row created_at). 한
    사건이 여러 bucket 에 걸쳐 있어도 *시작 bucket 1 개* 에만 카운트.

    bucket_minutes 가변. 기본 30 분이지만 5~120 사이 자유. 빈 bucket 은 응답에
    없음 — frontend 가 연속 라인 그릴 때 0 으로 채움.
    """
    cutoff = datetime.now(UTC) - timedelta(hours=hours)

    # ── Step 1: 사건 (episode) 별 시작 시각 + max_risk ─────────────────────
    # 한 사건이 여러 frame 에 걸쳐 있어도 시작 시각 (MIN(created_at)) 으로 묶음.
    episode_stmt = (
        select(
            CollisionEvent.episode_id,
            func.min(CollisionEvent.created_at).label("started_at"),
            func.max(CollisionEvent.risk).label("max_risk"),
        )
        .where(
            CollisionEvent.created_at >= cutoff,
            CollisionEvent.episode_id.isnot(None),
        )
        .group_by(CollisionEvent.episode_id)
        .subquery()
    )

    # ── Step 2: 사건의 *시작 시각* 을 bucket 단위로 floor ──────────────────
    # date_trunc 는 hour/minute/second 같은 *고정 단위* 만. 30분 같은 임의 간격은
    # epoch 초 단위 floor 로 처리 — PostgreSQL 표준, 버전 무관.
    #   bucket_seconds = bucket_minutes * 60
    #   bucket_start = floor(epoch / bucket_seconds) * bucket_seconds
    #   → timestamp 복원: to_timestamp(bucket_start)
    bucket_seconds = bucket_minutes * 60
    epoch_sec = func.extract("epoch", episode_stmt.c.started_at)
    bucket_epoch = func.floor(epoch_sec / bucket_seconds) * bucket_seconds
    bucket_col = func.to_timestamp(bucket_epoch)

    bucket_agg_stmt = (
        select(
            bucket_col.label("start_at"),
            func.max(episode_stmt.c.max_risk).label("max_risk"),
            func.count().label("episode_count"),
        )
        .group_by(bucket_col)
        .order_by(bucket_col)
    )

    rows = (await session.execute(bucket_agg_stmt)).all()
    buckets = [
        RiskTrendBucket(
            start_at=row.start_at,
            max_risk=float(row.max_risk),
            episode_count=row.episode_count,
        )
        for row in rows
    ]
    return RiskTrendResponse(buckets=buckets, hours=hours, bucket_minutes=bucket_minutes)


@app.get("/zones", response_model=ZonesResponse)
async def get_zones(
    session: SessionDep,
    minutes: int = Query(
        60, ge=1, le=1440, description="이벤트 집계 기준 시간 (분, 최대 1440 = 24h)"
    ),
) -> ZonesResponse:
    """구역별 위험 현황 — 대시보드 좌측 네비게이션 "구역 현황" 페이지용.

    CollisionEvent 의 predicted_point.x 좌표 기반으로 4개 구역에 이벤트를 분류한다.
    각 구역의 위험 단계는 해당 구역 내 최근 N분 이벤트의 최대 risk 점수로 결정.

    구역 분류 기준 (영상 폭 ~640px 기준):
        zone-01 (정문 통로): x 0 ~ 160
        zone-02 (창고 입구): x 160 ~ 320
        zone-03 (작업장 A) : x 320 ~ 480
        zone-04 (작업장 B) : x 480 이상

    predicted_point 가 없는 이벤트는 구역 집계에서 제외.

    향후 개선: CollisionEvent 에 zone_id 컬럼 추가 → DB에서 직접 GROUP BY 집계.
    """
    cutoff = datetime.now(UTC) - timedelta(minutes=minutes)

    stmt = select(CollisionEvent.predicted_point, CollisionEvent.risk).where(
        CollisionEvent.created_at >= cutoff,
        CollisionEvent.predicted_point.isnot(None),
    )
    rows = (await session.execute(stmt)).all()

    # predicted_point.x 기반으로 구역별 집계
    zone_counts: dict[str, int] = {z["id"]: 0 for z in _ZONE_CONFIGS}
    zone_max_risk: dict[str, float] = {z["id"]: 0.0 for z in _ZONE_CONFIGS}

    for row in rows:
        pp = row.predicted_point
        if not pp or "x" not in pp:
            continue
        x = float(pp["x"])
        for zone in _ZONE_CONFIGS:
            if zone["x_min"] <= x < zone["x_max"]:
                zone_counts[zone["id"]] += 1
                zone_max_risk[zone["id"]] = max(zone_max_risk[zone["id"]], row.risk)
                break

    zones = [
        ZoneStatus(
            id=zone["id"],
            name=zone["name"],
            level=_max_risk_to_zone_level(zone_max_risk[zone["id"]], zone_counts[zone["id"]]),
            event_count=zone_counts[zone["id"]],
        )
        for zone in _ZONE_CONFIGS
    ]
    return ZonesResponse(zones=zones, total=len(zones))


# ── 관리자 엔드포인트 ──────────────────────────────────────────────────────


@app.post("/admin/cleanup", response_model=CleanupResponse)
async def admin_cleanup(
    x_api_key: str = Header(default="", alias="X-API-Key"),
) -> CleanupResponse:
    """보존 기간 초과 이벤트 수동 삭제 — 데이터 거버넌스 정책 수동 실행.

    ADMIN_API_KEY 환경변수가 설정된 경우 X-API-Key 헤더 인증 필요.
    미설정 시 인증 생략 (개발 환경용).
    보존 기간: governance.EVENT_RETENTION_DAYS (기본 90일, 환경변수로 조정).

    사용 예:
        curl -X POST http://localhost:8080/admin/cleanup
        curl -X POST http://localhost:8080/admin/cleanup -H "X-API-Key: <key>"

    자세한 정책: docs/data-governance.md
    """
    if ADMIN_API_KEY and x_api_key != ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")

    cutoff = datetime.now(UTC) - timedelta(days=EVENT_RETENTION_DAYS)
    deleted = await cleanup_old_events(EVENT_RETENTION_DAYS)
    return CleanupResponse(deleted=deleted, retention_days=EVENT_RETENTION_DAYS, cutoff=cutoff)
