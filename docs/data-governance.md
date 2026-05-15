# 데이터 거버넌스 정책

> collision_detection 시스템에서 수집·저장·삭제되는 데이터에 관한 정책.
> 공장 내부망 운영 전제. 외부 공개 서비스로 전환 시 재검토 필요.

---

## 1. 데이터 분류

| 데이터 | 저장 위치 | 식별 가능성 | 보존 기간 |
|--------|----------|------------|----------|
| CollisionEvent (이벤트 로그) | PostgreSQL `collision_events` | 비식별 | 90일 (기본) |
| track_ids (JSONB 배열) | PostgreSQL JSONB | 비식별 — DeepSORT 임시 번호, 사람 식별 불가 | 이벤트와 동일 |
| predicted_point (좌표) | PostgreSQL JSONB | 비식별 — 픽셀 좌표, 개인 특정 불가 | 이벤트와 동일 |
| ring_buffer (추론 결과 스냅샷) | PostgreSQL JSONB | 비식별 — bbox 좌표·track_id만, 영상 없음 | 이벤트와 동일 |
| CCTV 영상 (RTSP 스트림) | **미저장** — 실시간 스트림만 메모리 통과 | 잠재적 민감 | 저장 안 함 |
| 캡처 이미지 | **미구현·미계획** — NVR이 영상 저장 담당, 별도 저장 불필요 결정 | — | — |

**현재 저장되는 개인정보: 없음.**
track_id는 DeepSORT가 세션마다 새로 할당하는 임시 번호이며, 특정 개인을 추적하는 데 사용할 수 없다.

---

## 2. 데이터 보존 정책

### 기본 규칙

- `collision_events` 테이블의 이벤트는 생성 후 **90일** 경과 시 삭제.
- 보존 기간은 환경변수 `EVENT_RETENTION_DAYS`로 조정 가능.
- 법적 요구사항 또는 사고 조사 목적으로 연장이 필요한 경우 운영자가 직접 설정.

### 자동 삭제

백엔드 컨테이너 **시작 시 1회** 보존 기간 초과 이벤트를 자동 삭제한다.

```bash
# docker-compose.yml 환경변수 예시
environment:
  EVENT_RETENTION_DAYS: 90   # 기본값. 30 / 180 / 365 등으로 변경 가능
```

### 수동 삭제

운영자가 필요 시 API 호출로 즉시 삭제할 수 있다.

```bash
# ADMIN_API_KEY 설정 후 사용
curl -X POST http://localhost:8080/admin/cleanup \
     -H "X-API-Key: <ADMIN_API_KEY>"

# 응답 예시
# {"deleted": 1523, "retention_days": 90, "cutoff": "2026-02-12T00:00:00Z"}
```

---

## 3. 접근 제어

| 엔드포인트 | 인증 | 비고 |
|------------|------|------|
| `GET /events`, `GET /stats/*`, `GET /zones` 등 | 없음 | 내부망 전제 — 향후 JWT 추가 예정 |
| `POST /admin/cleanup` | `X-API-Key` 헤더 | `ADMIN_API_KEY` 환경변수가 설정된 경우만 검사 |

```bash
# docker-compose.yml 에서 ADMIN_API_KEY 설정
environment:
  ADMIN_API_KEY: "your-secret-key-here"   # 미설정 시 인증 생략 (개발 환경)
```

> **주의**: `ADMIN_API_KEY`를 설정하지 않으면 `/admin/cleanup`이 인증 없이 열립니다.
> 운영 환경에서는 반드시 설정하세요.

---

## 4. 데이터 삭제 절차

### 일반 삭제 (보존 기간 기준)

1. 컨테이너 재시작 → lifespan startup에서 자동 실행
2. 또는 `POST /admin/cleanup` 수동 호출

### 전체 삭제 (시스템 철거 / 초기화)

```bash
# DB 볼륨 포함 전체 삭제
docker compose down -v

# DB만 초기화 (테이블 데이터 전체 삭제)
docker compose exec postgres psql -U collision -c "TRUNCATE collision_events;"
```

### 특정 기간 삭제 (DB 직접 접근)

```sql
-- 2026년 3월 이전 이벤트 삭제
DELETE FROM collision_events
WHERE created_at < '2026-03-01T00:00:00Z';
```

---

## 5. 향후 검토 항목

- [ ] 외부 공개 서비스 전환 시 JWT 인증 도입
- [ ] 사고 발생 시 특정 이벤트 구간 보존(hold) 기능
- [ ] DB 파티셔닝 (`created_at` 월별) — 이벤트 수 증가 시 삭제 성능 향상
- [ ] ring_buffer JSONB 크기 모니터링 — 카메라 수·fps 증가 시 row당 수백 KB 예상, 별도 테이블 분리 검토
