# Proposal 11 — DB 알림 저장 정책 (per-pair throttle)

> `CollisionAlert` 가 매 frame DB 에 폭주하는 문제 + 해결 정책.
> frontend 가 이 doc 보고 *어떤 데이터가 어떤 모양으로 들어오는지* 파악할 수 있게.

## 1. 문제 — 알림 폭주

실측 결과 `collision_events` 테이블에 NULL `episode_id` row 가 18만 건 쌓임:

```sql
SELECT episode_id, COUNT(*) FROM collision_events
GROUP BY episode_id ORDER BY count DESC LIMIT 5;

      episode_id          | count
--------------------------+--------
 NULL                     | 182763  ← 폭주
 432143cc-c463-4573-...   |     27
 6c38794d-c54e-44ad-...   |     27
```

원인: alert *발생 임계* (`risk.py` 의 0.3) 와 episode *시작 임계* (`server.py` 의 0.6) 의 갭. risk 0.3 ~ 0.6 인 alert 가 episode 안 생기는 상태로 DB 에 저장 (episode_id = NULL).

같은 트랙 쌍의 alert 가 매 frame (30 fps) 마다 같은 정보로 row 한 개씩 — 학습 가치 없는 완전 중복.

## 2. 정책 — per-pair throttle (3 조건)

같은 두 트랙 (예: forklift 10 ↔ person 20) 의 alert 는 **아래 3 가지 중 *하나라도* 만족할 때만 DB 저장**:

| # | 조건 | env (기본값) | 의미 | 핵심 한 줄 |
|---|------|-----------|------|---------|
| 1 | 같은 쌍 마지막 저장 후 *N 초* 경과 | `DB_ALERT_THROTTLE_SEC` (1.0) | 위험 지속 시 주기 샘플링 | **변화 없어도 1초마다 1 row** |
| 2 | risk 가 마지막 저장값과 *D* 이상 차이 | `DB_ALERT_RISK_DELTA` (0.1) | 위험도 급변 캡처 | **급변하면 즉시 1 row** |
| 3 | alert 에 `ring_buffer` 동봉 (사건 종료 시점) | (코드 상수) | 사건 완성도 보존 | **사건 종료는 무조건 1 row** |

### 일부러 *빼는* 조건

> "episode_id 있으면 무조건 저장"

처음엔 있었지만 빼기로 결정. 이유:
- episode 활성 중에 무조건 저장하면 조건 1, 2 가 무력화돼서 *사건마다 다시 ~150 row* 폭주
- 사건의 *완전 raw 정보* 는 이미 조건 3 의 ring_buffer (직전 10초 frame 배열) 가 사건 종료 시점에 통째로 저장 → 사건 재구성에 문제 없음

## 3. 실제 동작 예시

### 시나리오

forklift 10 ↔ person 20 한 쌍. 단순화 위해 10 fps 가정 (매 0.1초마다 1 frame).

- **0 ~ 2초**: forklift 가 사람한테 다가옴. risk 0.4 → 0.8 점점 증가
- **2 ~ 5초**: forklift 가 사람 옆에 정지. **risk 0.8 그대로 3초 유지**
- **5 ~ 6초**: forklift 후진 시작. risk 0.8 → 0.3 감소
- **6.5초**: risk 0.3 미만 → alert 종료 (ring_buffer 동봉)

### 정책별 저장 비교

| 시각 | risk | 우리 정책 (1+2+3) | 조건 2만 (변화) | 조건 없음 (다 저장) |
|------|------|------------------|-----------------|---------------------|
| 0.0초 | 0.4 | ✅ 저장 (처음) | ✅ | ✅ |
| 0.1초 | 0.42 | ❌ skip | ❌ | ✅ |
| 0.5초 | 0.5 | ✅ (변화 0.1+) | ✅ | ✅ |
| 1.0초 | 0.6 | ✅ (변화 0.1+) | ✅ | ✅ |
| 1.5초 | 0.7 | ✅ | ✅ | ✅ |
| 2.0초 | 0.8 | ✅ | ✅ | ✅ |
| 2.1 ~ 2.9초 | 0.8 | ❌ (1초 안 지남) | ❌ | ✅ (각 frame) |
| **3.0초** | **0.8** | **✅ (1초 지남)** | **❌** | ✅ |
| **4.0초** | **0.8** | **✅ (1초 지남)** | **❌** | ✅ |
| **5.0초** | **0.8** | **✅ (1초 지남)** | **❌** | ✅ |
| 5.5초 | 0.6 | ✅ (변화 0.2) | ✅ | ✅ |
| 6.0초 | 0.3 | ✅ (변화 0.3) | ✅ | ✅ |
| 6.5초 | (사건 종료, ring_buffer) | **✅ (ring_buffer)** | ❌ | ✅ |

### 최종 DB row 수 비교

| 정책 | row 수 | 결과 |
|------|-------|------|
| 조건 없음 (모든 frame) | ~65 row | 폭주 — 완전 중복 |
| 조건 2 만 (변화) | 8 row | **2 ~ 5초 정지 구간 사라짐** — "위험 지속 시간" 손실 |
| **우리 정책 (1+2+3)** | **11 row** | 시간 흐름 + 변화 + 종료 다 보존 |

### 우리 정책의 최종 DB 결과 (실제 row 모양)

```
id  | created_at  | cam_id | track_ids | risk | episode_id | ring_buffer
----|-------------|--------|-----------|------|------------|-------------
 1  | 08:00:00.0  | cam-01 | [10, 20]  | 0.4  | NULL       | NULL
 2  | 08:00:00.5  | cam-01 | [10, 20]  | 0.5  | NULL       | NULL
 3  | 08:00:01.0  | cam-01 | [10, 20]  | 0.6  | abc-uuid…  | NULL  ← 0.6 부터 episode 시작
 4  | 08:00:01.5  | cam-01 | [10, 20]  | 0.7  | abc-uuid…  | NULL
 5  | 08:00:02.0  | cam-01 | [10, 20]  | 0.8  | abc-uuid…  | NULL
 6  | 08:00:03.0  | cam-01 | [10, 20]  | 0.8  | abc-uuid…  | NULL  ← 정지 1번째
 7  | 08:00:04.0  | cam-01 | [10, 20]  | 0.8  | abc-uuid…  | NULL  ← 정지 2번째
 8  | 08:00:05.0  | cam-01 | [10, 20]  | 0.8  | abc-uuid…  | NULL  ← 정지 3번째
 9  | 08:00:05.5  | cam-01 | [10, 20]  | 0.6  | abc-uuid…  | NULL  ← 후진 시작
10  | 08:00:06.0  | cam-01 | [10, 20]  | 0.3  | abc-uuid…  | NULL
11  | 08:00:06.5  | cam-01 | [10, 20]  | 0.3  | abc-uuid…  | [...10초 전체...]  ← 사건 종료
```

→ id 6, 7, 8 (정지 구간 1초마다 저장) 이 **조건 1 의 정체**. 변화 없어도 "이 forklift 가 5초간 위험 상태였다" 증거가 DB 에 남음.

## 4. 환경변수 (튜닝)

| env | 기본값 | 의미 | 튜닝 가이드 |
|-----|-------|------|----------|
| `DB_ALERT_THROTTLE_SEC` | `1.0` | 같은 쌍 최소 저장 간격 (초) | 운영자 정밀도 ↑ 원하면 0.5, 데이터 너무 많으면 2.0 |
| `DB_ALERT_RISK_DELTA` | `0.1` | risk 변화 임계 | 위험 변화 더 민감하게 잡으려면 0.05, 노이즈 많으면 0.2 |

baseline 임. PR 4 (evaluator) 의 실측 데이터로 추후 조정.

## 5. frontend 활용 가이드

> 이 섹션은 사용자 알려준 *실제 frontend 표시 방법* 으로 채울 예정. 현재 TBD.

기본 데이터 모양:
- 한 사건 = 같은 `episode_id` 그룹 (UUID)
- 그 그룹 안에 시간순 row 들 — 시작 (NULL → 첫 UUID) ~ 종료 (ring_buffer 동봉) 까지
- 카메라별 필터: `cam_id` 컬럼 사용

쿼리 예시:
```sql
-- 한 사건의 모든 row 시간순
SELECT * FROM collision_events
WHERE episode_id = 'abc-uuid-...'
ORDER BY created_at;

-- 최근 24시간 사건 (group by episode)
SELECT episode_id, MIN(created_at) AS started, MAX(risk) AS peak_risk,
       COUNT(*) AS frame_count
FROM collision_events
WHERE created_at > NOW() - INTERVAL '24 hours'
  AND episode_id IS NOT NULL
GROUP BY episode_id
ORDER BY started DESC;

-- 카메라별 알림 분포
SELECT cam_id, COUNT(DISTINCT episode_id) AS event_count
FROM collision_events
WHERE created_at > NOW() - INTERVAL '24 hours'
GROUP BY cam_id;
```

## 6. 후속 / 고려된 옵션

| 옵션 | 동작 | 우리 대비 | 채택? |
|------|------|---------|------|
| Adaptive sampling | risk 안정/급변 자동 조정 | 더 똑똑, 알고리즘 추가 | ❌ 너무 복잡 |
| Tumbling window 집계 | 1초 윈도우마다 max+avg 1 row | 시계열 DB 표준, *원본 손실* | ❌ 학습엔 부적절 |
| Per-pair episode | 트랙 쌍마다 자체 episode + JSONB | 가장 깔끔, *큰 리팩토링* | ❌ 부담 큼 (후속) |
| Event sourcing (Kafka/S3) | raw event → 별도 store | 가장 정석, 인프라 추가 | ❌ 너무 큰 작업 |

추후 진화 후보. 일단 *baseline (3 조건)* 로 운영 데이터 모은 후 결정.

## 7. 관련 파일

- [services/backend/db.py](../../services/backend/db.py) — `_should_save_alert()` + `save_collision_events_from_frame()`
- [.env.example](../../.env.example) — 두 env 의 기본값 + 주석
- [docs/proposals/09-frontend-json-mapping.md](09-frontend-json-mapping.md) — DetectionFrame 필드 매핑
- [services/inference/server.py](../../services/inference/server.py) — episode + ring_buffer 생성 (line 755~814)
