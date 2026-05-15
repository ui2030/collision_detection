# 작업 기록 — feat/postgres-skeleton (PR #23)

> 완료 날짜: 2026-05-11~12
> 결과: PR #23 main 머지

---

## 목표 및 배경

기존 docs 기준으로 DB는 Phase 6에 잡혀 있었으나, "인프라 박스들이 실제로 한 번 연결되는지 확인"하는 것이 당시 목적이었기 때문에 DB skeleton을 앞으로 당겼다.

목표는 "PostgreSQL 컨테이너가 뜬다"에서 끝내는 것이 아니라, backend로 들어온 alert가 `collision_events` row로 저장되는 전체 흐름까지 확인하는 것이었다.

---

## 설계 결정

**SQLAlchemy async + asyncpg 선택**
FastAPI의 async 패턴과 일관성을 유지하기 위해 `sqlalchemy[asyncio]` + `asyncpg` 드라이버를 선택했다.

**Alembic 미도입**
현재는 walking skeleton 단계라 `create_all()`로 테이블을 생성했다. 스키마 변경이 처음 생기는 시점에 Alembic PR을 별도로 만든다.

**track_ids JSONB 배열 저장**
처음에는 `track_id_a`, `track_id_b` 두 컬럼을 고려했다. 세 객체 이상이 동시에 위험한 상황(예: A-B, B-C, C-A 세 쌍의 alert)을 고려해 `track_ids`를 JSONB 배열로 저장했다. 현재 pair alert는 `[a, b]`로 저장하며, 나중에 group event가 필요하면 `[a, b, c]`도 같은 컬럼에 저장 가능하다.

**depends_on long-form 사용**
`service_healthy` 조건을 쓰려면 long-form이 필수다. postgres healthcheck 통과 이후 backend가 시작되도록 설정했다.

**기존 docs 검토 결과**
- `docs/proposals/05-realtime-cv-infrastructure.md`: 원래 순서는 inference-backend bridge → frontend alert UI → DB skeleton이었으나, 인프라 연결 증명을 먼저 하는 것이 더 빠르다고 판단해 DB skeleton을 먼저 진행했다.
- `docs/learning/14-why-postgresql.md`: PostgreSQL을 메인 영구 저장소로 선택한 이유 정리 (기존 문서 활용).
- `docs/learning/08-storage-architecture.md`: 구조화 데이터 PostgreSQL / 영상·이미지 MinIO·S3 / 메트릭 Prometheus로 분리하는 방향 기존 문서 확인.

---

## 완료된 작업

- [x] PostgreSQL 컨테이너를 `docker-compose.yml`에 추가
- [x] backend에 `DATABASE_URL` 환경변수 추가
- [x] backend가 postgres healthcheck 이후 시작되도록 `depends_on` long-form 적용
- [x] backend app 의존성에 `sqlalchemy[asyncio]`, `asyncpg` 추가
- [x] `services/backend/db.py` — async engine, session factory, `CollisionEvent` ORM 모델
- [x] `services/backend/db.py` — `init_db()`와 alert 저장 헬퍼
- [x] `services/backend/main.py` lifespan startup에서 `init_db()` 호출
- [x] `services/backend/streaming.py` — `/internal/ingest`로 들어온 alert DB 저장
- [x] `services/backend/streaming.py` — fallback dummy broadcast에서도 alert DB 저장
- [x] 코드 주석·docstring 한글 중심으로 전환
- [x] `USE_DUMMY_BROADCAST` env 추가 확인
- [x] `Jenkinsfile` 변경 이번 PR 제외 (별도 PR로)
- [x] pre-commit, pytest 통과 확인

---

## 이후 연결된 작업 (별도 PR)

이 PR 이후 진행된 작업은 `docs/STATUS.md` 결정 로그와 각 PR을 참고한다.

- PR #26: `GET /events` + `GET /stats/summary`
- PR #30~#34: 나머지 REST API 10종
- MinIO 연동 (`image_url` 필드 null 상태) → 미완료, STATUS.md 미결 항목 참고
