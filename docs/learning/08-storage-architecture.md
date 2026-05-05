# Storage Architecture — DB / 영상 / 시계열 분리 전략

> "영상 저장 DB 와 메타데이터 DB 를 다르게 가져가야 하지 않나?" — **정답**.
> 이 문서: 우리 프로젝트의 데이터를 어떻게 분리해서 저장할지.

---

## 1. 핵심 원칙 — Polyglot Persistence

**한 종류 DB 에 모든 걸 넣지 않는다.** 데이터 종류별로 적합한 저장소가 다름.

| 데이터 종류 | 적합한 저장소 |
|---|---|
| 구조화 데이터 (이벤트, 카메라, 사용자) | **관계형 DB (PostgreSQL)** |
| 시계열 (대시보드 차트) | **TimescaleDB** 또는 PG + 적절한 인덱스 |
| 영상 / 이미지 / 큰 파일 | **객체 스토리지 (S3/MinIO)** 또는 파일시스템 |
| 캐시 / 세션 | **Redis** (인메모리) |
| 로그 | **Loki / ELK** (텍스트 검색 특화) |
| 메트릭 | **Prometheus** (시계열 DB) |
| 검색 (텍스트) | PostgreSQL FTS 또는 Elasticsearch |

**왜 분리?**
- 영상 (수십 MB) 을 PG row 에 넣으면 → 쿼리 1번에 GB 단위 스캔, DB 폭발
- 시계열 (1초당 데이터) 을 PG 에 그냥 넣으면 → 인덱스 비대, 쿼리 느림
- 각 저장소가 자기 영역에서 가장 잘함

---

## 2. 우리 프로젝트의 저장소 분리

```mermaid
flowchart TB
    INFER["Inference 컨테이너"]

    subgraph STORAGE["저장소 계층"]
        PG[("PostgreSQL<br/>(메타데이터)")]
        TS[("TimescaleDB / 시계열<br/>(대시보드 차트)")]
        FS["로컬 디스크 또는<br/>MinIO / S3<br/>(영상 클립, 모델)"]
        REDIS[("Redis<br/>(실시간 캐시)")]
    end

    BE["Backend FastAPI"]
    FE["Frontend Dashboard"]

    INFER --구조화 메타--> PG
    INFER --시계열 메트릭--> TS
    INFER --영상 클립 파일--> FS
    INFER --실시간 risk score--> REDIS

    BE --쿼리--> PG
    BE --쿼리--> TS
    BE --파일 경로 + presigned URL--> FS
    BE --실시간 캐시 조회--> REDIS

    BE ==WebSocket==> FE
    FE -.HLS / 클립 다운로드.-> FS
```

---

## 3. 각 저장소의 역할

### A. PostgreSQL — 구조화 메타데이터

저장:
- 이벤트 메타 (timestamp, camera_id, risk_score, bbox 등)
- 카메라 정보 (id, name, location, RTSP URL)
- 사용자 / 권한 (운영 단계)
- 모델 버전 이력
- 라벨 피드백

**영상 자체는 안 넣음**. row 에는 `clip_path` 컬럼만.

스키마 예시:

```sql
CREATE TABLE cameras (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    rtsp_url TEXT NOT NULL,
    location_name TEXT,
    status TEXT DEFAULT 'active',
    fov_meters FLOAT,           -- 카메라 시야 범위 (m), 거리 환산용
    installed_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE events (
    id BIGSERIAL PRIMARY KEY,
    camera_id INT REFERENCES cameras(id),
    timestamp TIMESTAMPTZ NOT NULL,
    risk_score INT NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    alert_level TEXT NOT NULL,
    track_a_id INT,
    track_b_id INT,
    track_a_class TEXT,
    track_b_class TEXT,
    bbox_a INT[],
    bbox_b INT[],
    distance_m FLOAT,
    ttc_s FLOAT,
    relative_speed_mps FLOAT,
    clip_path TEXT,             -- "s3://collision-clips/2025/05/04/cam1/abc.mp4" 같은 식
    model_version TEXT
);

CREATE INDEX events_ts ON events(timestamp DESC);
CREATE INDEX events_camera_ts ON events(camera_id, timestamp DESC);
CREATE INDEX events_alert_level ON events(alert_level)
    WHERE alert_level IN ('warning', 'critical');

CREATE TABLE model_versions (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,         -- "yolov8s-collision"
    version TEXT NOT NULL,      -- "v1.0.0"
    s3_path TEXT,
    deployed_at TIMESTAMPTZ,
    is_active BOOLEAN DEFAULT false,
    metrics JSONB               -- { "mAP50": 0.78, "precision": 0.85 }
);
```

### B. TimescaleDB — 시계열 (대시보드용)

PostgreSQL 의 확장. **시계열 데이터에 특화** — 자동 파티셔닝, 압축, 빠른 시계열 쿼리.

저장:
- 1초 단위 메트릭 (위험 점수 평균, fps, GPU 사용률)
- 시간대별 detection 카운트
- 카메라별 alert level 추이

대시보드 의 **"시간대별 위험 추세"** 차트 → 이걸로 그림.

```sql
-- TimescaleDB hypertable
CREATE TABLE risk_metrics (
    time TIMESTAMPTZ NOT NULL,
    camera_id INT,
    avg_risk_score FLOAT,
    max_risk_score FLOAT,
    detection_count INT,
    alert_count INT
);
SELECT create_hypertable('risk_metrics', 'time');

-- 시간 단위 자동 집계
CREATE MATERIALIZED VIEW risk_hourly
WITH (timescaledb.continuous) AS
SELECT time_bucket('1 hour', time) AS hour,
       camera_id,
       avg(avg_risk_score) AS hour_avg_risk,
       max(max_risk_score) AS hour_max_risk,
       sum(alert_count) AS hour_alerts
FROM risk_metrics
GROUP BY hour, camera_id;
```

**대안**: PG 만 써도 됨. TimescaleDB 는 데이터 1억 row 넘어가면 빛 발함.
우리 규모 (1년 * 10 카메라 * 1초 = 약 3억 row) 에선 의미 있을 수 있음.

### C. 객체 스토리지 — 영상 / 모델 / 큰 파일

저장:
- 위험 영상 클립 (±5초)
- 라이브 영상 HLS 세그먼트 (단기)
- 모델 weights (.pt, .engine)
- 학습 데이터셋
- 백업

**왜 DB 에 넣으면 안 되는가**:
- 영상 1개 = 5~50 MB (5초, 1080p)
- DB row 가 비대해지면 모든 쿼리 느려짐
- DB 백업 비용 폭발
- HTTP range request (영상 부분 재생) 못 함

**3가지 옵션**:

#### ① 로컬 디스크 (MVP)
```
/data/clips/2025/05/04/cam1/abc.mp4
/data/clips/2025/05/04/cam1/def.mp4
```
DB 에는 `/data/clips/2025/05/04/cam1/abc.mp4` 만 저장.
장점: 단순, 빠름. 단점: 단일 머신 의존, 백업 수동.

#### ② MinIO (자체 호스팅 S3 호환)
```
docker compose 에 minio 컨테이너 추가
S3 와 같은 API → boto3 그대로 사용 가능
```
장점: S3 마이그레이션 매끄럽음. 단점: 추가 컨테이너 운영.

#### ③ AWS S3 (운영 단계)
```
s3://collision-clips/2025/05/04/cam1/abc.mp4
```
장점: 무한 확장, 거의 무료, 자동 백업. 단점: 인터넷 필수, 약간 latency.

### 권장 흐름
- **Phase 1~3**: 로컬 디스크
- **Phase 4**: MinIO 도입 (boto3 SDK 학습 가치)
- **Phase 5+**: 일부 클립 S3 백업 (오래된 거)

### D. Redis — 실시간 캐시

저장:
- 카메라별 현재 risk score (마지막 값만)
- 활성 세션 / 인증 토큰
- 분당 / 시간당 집계 (대시보드 카운트)
- frame queue (확장 단계)

**왜 필요?**
- 대시보드 가 매초 PG 쿼리하면 부하 폭발
- Redis 는 인메모리라 0.1ms 응답
- 휘발성 OK (재시작 시 사라져도 다시 채워짐)

```python
# 패턴 예시
import redis.asyncio as redis

r = redis.Redis(host="redis", port=6379)

# Inference 가 매 frame 결과를 캐시에 push
await r.set(f"risk:cam{camera_id}", json.dumps({
    "score": 78,
    "level": "warning",
    "ts": time.time()
}), ex=10)  # 10초 TTL

# Backend 가 대시보드 요청 시 캐시 먼저 조회
cached = await r.get(f"risk:cam{camera_id}")
if cached:
    return json.loads(cached)
```

**도입 시점**: 대시보드 요청량 늘어날 때 (Phase 3+). MVP 엔 불필요.

---

## 4. 저장소 결합 — 한 이벤트가 어떻게 처리되나

```
[지게차-작업자 위험 발생]

Inference 컨테이너:
1. risk_score 78 계산
2. Redis: SET risk:cam1 = 78  (대시보드 즉시 반영)
3. PostgreSQL events 테이블에 row INSERT
4. 영상 버퍼에서 ±5초 추출 → MinIO/S3 에 업로드
   클립 경로 = clips/2025/05/04/cam1/abc.mp4
5. PostgreSQL events row 에 clip_path 업데이트
6. TimescaleDB risk_metrics 에 1초 메트릭 INSERT
7. WebSocket 으로 backend 에 push

Backend:
8. WebSocket 으로 frontend 에 즉시 알람 push
9. Frontend: 알림 history UI 갱신
10. 사용자가 클립 보고 싶으면 클립 URL 요청
    → Backend 가 PG 에서 clip_path 조회
    → S3 presigned URL 생성 (10분 유효)
    → frontend 가 URL 로 영상 직접 스트리밍
```

---

## 5. 백업 / 보관 정책

### 데이터 종류별 보관 기간

| 데이터 | 추천 보관 | 이유 |
|---|---|---|
| events 메타 (PG) | **1년+** | 분석 / 레포트 / 학습 데이터 |
| 위험 클립 (S3) | **30~90일** | 사후 분석 + 학습용 |
| 일반 클립 | 7~14일 | 디스크 절약 |
| 시계열 메트릭 | 1년 (집계는 더 길게) | 대시보드 / 트렌드 |
| Redis 캐시 | TTL (10초~1시간) | 휘발성 |
| 로그 | 30일 | 디버깅 |

### 자동 정리

```python
# 일별 cron job
# 14일 이상된 일반 클립 삭제, 위험 클립은 90일까지 보관
DELETE FROM events
WHERE timestamp < NOW() - INTERVAL '90 days'
  AND alert_level IN ('normal', 'caution');

# S3 lifecycle policy 로 자동 처리도 가능
# 30일 후 → Standard-IA (저렴)
# 90일 후 → Glacier (아주 저렴)
# 1년 후 → 삭제
```

---

## 6. 다중 사이트 / 운영 단계 확장

### Phase 5+ 시 변경

| 단계 | 위치 | 용도 |
|---|---|---|
| **PG (로컬)** → **PG (RDS)** | 클라우드 | 다중 사이트 통합 메타 |
| **로컬 디스크** → **S3** | 클라우드 | 클립 통합 보관 |
| **Redis (로컬)** → **ElastiCache** | 클라우드 | 분산 캐시 |
| TimescaleDB (로컬) → **AWS Timestream** | 🟡 검토 | Niche, PG 도 OK |

각 사이트의 엣지 PC 는 **로컬 캐시 + 큐** 만 유지, 진실의 근원은 클라우드.

### 다중 사이트 패턴

```
[사이트 A 엣지 PC]              [사이트 B 엣지 PC]
   │ 로컬 PG                       │ 로컬 PG
   │ 로컬 디스크                    │ 로컬 디스크
   │                              │
   └────── 메타 동기화 ────────────┘
              ↓
        [AWS 중앙]
        - RDS PG (통합)
        - S3 (모든 클립)
        - Timestream (메트릭)
        - 통합 dashboard
```

---

## 7. 비용 비교 (S3 기준)

카메라 10대, 위험 클립 일 평균 50건 가정:
- 클립 1개 = 5초 × 1080p H.264 ≈ 8 MB
- 일 50건 × 10 카메라 = 500 클립 × 8 MB = **4 GB / 일**
- 월 = **120 GB**
- 연 = **1.4 TB**

S3 비용 (서울 region):
- Standard: $0.025/GB/월 → 120 GB = $3/월
- Standard-IA: $0.0138/GB/월 → 더 저렴
- Glacier Deep Archive: $0.002/GB/월 → 거의 공짜 (장기)

→ **S3 비용은 무시해도 될 수준**. 영상 클립 보관에 클라우드 망설일 이유 X.

---

## 결론

- **DB 한 곳에 다 넣지 마라**. 데이터 종류별 적합한 저장소.
- **영상 = 객체 스토리지** (디스크/MinIO/S3). DB row 에는 path 만.
- **메타 = PostgreSQL**. 우리 거의 모든 구조화 데이터.
- **시계열 = PG (+ TimescaleDB)**. 대시보드 차트용.
- **캐시 = Redis**. 실시간 응답 필요 시.
- 우리 케이스 적용:
  - Phase 1~3: PG (로컬) + 로컬 디스크
  - Phase 4: + Redis + MinIO
  - Phase 5+: + S3 + (선택) RDS / ElastiCache
