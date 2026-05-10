# 왜 PostgreSQL 인가 — DB 선택 배경

> Phase 6 (영구 저장 도입) 시점에 backend 의 메모리 dict 를 PostgreSQL 로 교체 예정.
> "왜 PG 인가?" 에 대한 답.

## 1. 한 줄 요약

PostgreSQL = 표준 관계형 DB. 검증된 안정성 + 풍부한 기능 + 어디든 transferable + 무료 오픈소스. 모르고 선택해도 후회할 가능성 가장 낮음.

## 2. 우리에게 필요한 DB 의 조건

이번 프로젝트에서 DB 가 담당할 것:

| 데이터 | 특성 | 예시 |
|---|---|---|
| 영상 메타데이터 | 구조화, 관계 있음 | video_id, 업로드 시각, 길이, 처리 상태 |
| 충돌 이벤트 (CollisionEvent) | 구조화, 시계열, 영상과 FK 관계 | timestamp_sec, track_ids, risk_score |
| 사용자 / 권한 (예정) | 관계형, ACID 필수 | users, roles, sessions |
| 영상 파일 자체 | 큰 바이너리 | mp4 — **DB X. S3 로** |

→ 대부분 **구조가 있고 관계가 있는** 데이터. SQL 의 join / WHERE / GROUP BY 가 자연스러움.

## 3. 후보 DB 비교

| DB | 종류 | 장점 | 우리에게 단점 |
|---|---|---|---|
| **PostgreSQL** | 관계형 (RDBMS) | 표준, 검증됨, JSON 지원, 확장 풍부 (PostGIS, pgvector...) | 셋업 약간 복잡 |
| **MySQL / MariaDB** | 관계형 | PG 와 비슷, 운영 사례 많음 | JSON / 고급 기능 PG 가 더 강함 |
| **SQLite** | 관계형 (파일 기반) | 셋업 0, 임베디드 | 다중 컨테이너에서 동시 쓰기 부담, 운영 부적합 |
| **MongoDB** | 문서 DB (NoSQL) | 스키마 유연 | 우리 데이터는 구조 명확 → 굳이 NoSQL 필요 X. join 약함. ACID 약함 |
| **Redis** | 인메모리 KV | 매우 빠름 | 영구 저장 보조용 (캐시/큐), 메인 DB 부적합 |
| **DynamoDB / Firestore** | 매니지드 NoSQL | AWS/GCP lock-in | 락인, 비용, 학습 transferable 낮음 |

## 4. PostgreSQL 을 선택한 이유 (구체적)

### 4.1. 표준 — 어디든 transferable

- 한국 IT 회사에서 가장 흔한 RDBMS (MySQL 다음). 둘 중 하나는 알아야.
- 클라우드 (AWS RDS / GCP Cloud SQL / Azure Database) 어디든 매니지드 옵션 존재.
- 운영 노하우 / 모니터링 도구 / 백업 전략이 산업 표준화돼 있음.

### 4.2. 우리 데이터 모양과 잘 맞음

```sql
-- 이런 쿼리가 자연스러움 (충돌 이벤트 분석):
SELECT video_id, track_id_a, track_id_b, MAX(risk_score) AS peak_risk
FROM collision_events
WHERE timestamp_sec BETWEEN 0 AND 60
GROUP BY video_id, track_id_a, track_id_b
HAVING MAX(risk_score) > 0.8;
```

NoSQL 로 같은 걸 하려면 application 단에서 처리해야 함.

### 4.3. JSON 도 잘 다룸 (NoSQL 의 장점도 일부 흡수)

PG 는 `JSONB` 컬럼 타입 지원 → 구조 자유도 + 인덱싱 동시 만족.

```sql
-- bbox 같은 가변 구조도 JSONB 로 저장 가능
CREATE TABLE collision_events (
  id SERIAL PRIMARY KEY,
  video_id UUID NOT NULL,
  timestamp_sec FLOAT NOT NULL,
  bbox_a JSONB,        -- {"x": 120, "y": 80, "w": 60, "h": 90}
  risk_score FLOAT
);

-- JSON 안의 필드로 인덱싱 / 쿼리도 가능
CREATE INDEX ON collision_events ((bbox_a->>'x'));
```

### 4.4. 확장 기능 — 미래 도입 가능성

- **PostGIS** — 지리 / 공간 데이터 (다중 카메라 위치, 충돌 경로 분석)
- **pgvector** — 벡터 임베딩 (영상 유사도 검색, ML feature store)
- **TimescaleDB** — 시계열 최적화 (대량 frame 데이터 효율 저장)

이런 미래 가능성을 한 DB 로 커버 — DB 갈아탈 위험 적음.

### 4.5. ACID 보장

- 충돌 이벤트 + 알림 발송 + 사용자 ack 같은 트랜잭션이 깨지면 안 됨.
- ACID 보장이 약한 NoSQL (MongoDB 구버전 등) 은 이런 시나리오에서 골치.
- PG 는 처음부터 ACID 우선 설계.

## 5. 우리 프로젝트에서의 사용 (Phase 6 도입 시점)

### 현재 (Phase 1-5)

```python
# services/backend/main.py
_videos: dict[str, dict] = {}   # 메모리 dict — 컨테이너 재시작 시 데이터 소멸
```

→ MVP 단계라 충분. 실제 사용자/데모/테스트 부담 없음.

### Phase 6 이후 (PG 도입)

```python
from sqlalchemy import select
from app.db.models import Video, CollisionEvent

async with async_session() as session:
    result = await session.execute(
        select(Video).where(Video.status == "done")
    )
    videos = result.scalars().all()
```

- ORM: SQLAlchemy 2.x (async) 권장. Tortoise / Pony 등 대안 있지만 SQLAlchemy 가 사실상 표준.
- 마이그레이션: Alembic (SQLAlchemy 표준 도구).

## 6. 운영 옵션 — 자체 vs RDS

| 항목 | docker compose 의 PG | AWS RDS |
|---|---|---|
| 셋업 | 1줄 (compose) | 콘솔 / Terraform |
| 비용 | $0 | $15+/월 (db.t4g.micro) |
| 백업 | 수동 (pg_dump) | 자동 (point-in-time recovery) |
| 모니터링 | 자체 구성 | CloudWatch 통합 |
| 학습 가치 | DB 운영 본질 | AWS 키워드 추가 |
| 다중 사이트 | 어려움 | ✅ |

→ **MVP / Phase 6 초기**: docker compose 로컬 PG. **Phase 8+ 운영**: RDS 전환 검토. 자세한 비교는 [11-tradeoff-decisions.md](11-tradeoff-decisions.md) §8.

## 7. PG 자체 학습 자료

- [PostgreSQL 공식 튜토리얼](https://www.postgresql.org/docs/current/tutorial.html)
- 한국어: "PostgreSQL 모던 실무" 같은 책
- SQL 자체 모르면 SQLZoo / PostgreSQL Exercises 추천

## 8. 결정 요약

```
필요: 구조형 데이터 + 관계 + 트랜잭션 + 운영 검증 + 락인 회피
공급: PostgreSQL — 위 5개 다 만족 + JSON 도 흡수 + 확장 가능

→ MySQL 도 후보였지만 PG 의 JSONB / pgvector / PostGIS 미래 가능성에서 우세.
→ NoSQL 은 우리 데이터 모양과 안 맞음.
→ DB 갈아탈 비용이 크니 처음부터 옵션 풍부한 거 선택.
```

## 관련 파일

- [`services/backend/main.py`](../../services/backend/main.py) — 현재 메모리 dict (`_videos`)
- [`services/backend/schemas.py`](../../services/backend/schemas.py) — 향후 PG 스키마와 매핑될 Pydantic 모델
- [11-tradeoff-decisions.md](11-tradeoff-decisions.md) — 다른 인프라 선택 (캐시, 큐, 모니터링) 과의 종합 비교
