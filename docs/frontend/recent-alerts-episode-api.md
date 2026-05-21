# "최근 알림" 패널 — 사건 단위 집계 API 스펙

> frontend 형 전달용. backend 가 이 spec 대로 `/api/events/episodes` 엔드포인트 추가.
> 작성: 2026-05-21. 구현 PR 진행 중 (`feat/events-episode-aggregation`).

## 1. 배경

"최근 알림" 패널이 *프레임 단위* 로 도배되는 문제를 해결하기 위함. 같은 사고가 30 fps × 5초 = 150 row 로 흘러오던 걸 **사건(episode) 1줄** 로 묶어서 보냄.

목표 화면 (요구사항 mockup):

```
┌─────────────────────────────────────────────────────────┐
│ 최근 알림                                                │
├─────────────────────────────────────────────────────────┤
│ ⚠ 위험   CAM 01 1F 입구-북측   지게차-사람 근접 감지   14:32:28 │
│ ⚠ 경고   CAM 02 1F 중앙 통로   지게차-지게차 근접 감지 14:30:15 │
│ 🚶 주의  CAM 05 2F 백 통로     보행자 구역 진입 감지   14:28:41 │
│ ⚠ 경고   CAM 03 1F 출하장      지정 속도 초과 감지     14:25:07 │
└─────────────────────────────────────────────────────────┘
```

각 줄 = 한 사건. 한 사건 안에서 프레임 수십~수백 개 발생해도 *한 줄* 로만 보임.

---

## 2. 엔드포인트

```
GET /api/events/episodes
```

**Vite proxy** 가 `/api → http://backend:8080` 으로 forward (기존과 동일).

### 쿼리 파라미터

| 이름 | 타입 | 기본값 | 의미 |
|------|-----|------|------|
| `limit` | int (1~100) | 20 | 페이지당 사건 수 |
| `offset` | int (≥0) | 0 | 건너뛸 사건 수 (페이지네이션) |
| `since_hours` | int (1~168) | 24 | 최근 N시간 안의 사건만 |
| `cam_id` | string | (없음) | 특정 카메라만 (`cam-01` 등) |
| `level` | string | (없음) | `"주의"` / `"경고"` / `"위험"` 만 |

---

## 3. 응답 구조

```json
{
  "items": [
    {
      "episode_id": "abc12345-6789-...",
      "cam_id": "cam-01",
      "started_at": "2026-05-21T14:32:28.123Z",
      "ended_at": "2026-05-21T14:32:35.456Z",
      "max_risk": 0.92,
      "level": "위험",
      "track_classes": ["forklift", "person"],
      "reason": "imminent",
      "frame_count": 11
    },
    {
      "episode_id": "def98765-4321-...",
      "cam_id": "cam-02",
      "started_at": "2026-05-21T14:30:15.000Z",
      "ended_at": "2026-05-21T14:30:22.500Z",
      "max_risk": 0.78,
      "level": "경고",
      "track_classes": ["forklift", "forklift"],
      "reason": "approach",
      "frame_count": 9
    }
  ],
  "total": 47,
  "limit": 20,
  "offset": 0
}
```

### 필드별 설명

| 필드 | 타입 | nullable | 의미 / 화면 활용 |
|------|-----|---------|----------------|
| `episode_id` | string (UUID) | ❌ | 사건 고유 ID. *상세 보기* 클릭 시 `/api/events?episode_id=...` 로 frame 단위 row 조회 |
| `cam_id` | string \| null | ✅ | 카메라 식별자 (`cam-01`, `cam-02`). null = 옛 데이터 (단일 카메라 시절). UI 의 `CAM 01` 표시 |
| `started_at` | ISO 8601 datetime (UTC) | ❌ | 사건 시작 시각. UI 의 시각 표시 (`14:32:28`) 에 사용 — `new Date(started_at).toLocaleTimeString()` |
| `ended_at` | ISO 8601 datetime (UTC) | ❌ | 사건 종료 시각. 사건 지속 시간 계산 (`ended_at - started_at`) |
| `max_risk` | float (0.0~1.0) | ❌ | 사건 동안 가장 큰 위험도. `level` 의 출처 |
| `level` | string | ❌ | `"주의"` / `"경고"` / `"위험"` — `max_risk` 에서 파생. UI 배지/색상 분기 |
| `track_classes` | [string, string] \| null | ✅ | 충돌 관련 두 객체 종류 (`["forklift", "person"]`). null = 사건 첫 row 의 tracks_snapshot 이 비어있는 케이스 (드물게) |
| `reason` | string \| null | ✅ | 사건 첫 row 의 reason. 영어 코드 (`"imminent"`, `"approach"`, `"proximity"`). 한국어 매핑은 frontend |
| `frame_count` | int | ❌ | 이 episode 에 속한 DB row 수 (참고용 — *"이 사건이 얼마나 자주 감지됐는지"*) |

---

## 4. UI 매핑 가이드

### 4.1 level → 배지/색상

`max_risk` → `level` 매핑 (이미 backend 가 계산해서 보냄):

| max_risk | level | 색상 (참고) | 아이콘 (참고) |
|---------|-------|----------|----------|
| `< 0.3` | (응답에서 제외) | — | — |
| `0.3 ~ 0.6` | `"주의"` | 노란색 | 🚶 또는 ⚠ |
| `0.6 ~ 0.8` | `"경고"` | 주황색 | ⚠ |
| `0.8 이상` | `"위험"` | 빨간색 | ⚠ (강조) |

### 4.2 cam_id → 카메라 위치 라벨

현재 backend 는 `cam_id` (= `"cam-01"`) 만 보냄. *위치 라벨* (`"1F 입구-북측"`) 은 frontend 측 상수 매핑 또는 추후 backend API (`/api/cameras`) 로 보강 예정.

**frontend 임시 매핑 예시**:

```typescript
const CAM_LABELS: Record<string, string> = {
  "cam-01": "1F 입구-북측",
  "cam-02": "1F 중앙 통로",
  "cam-03": "1F 출하장",
  // ...
}

const label = CAM_LABELS[item.cam_id ?? ""] ?? item.cam_id ?? "알 수 없음"
// → "CAM 01 1F 입구-북측" 형식으로 표시
```

backend 측 카메라 메타데이터 API 는 **후속 PR (PR B)** 예정. 일단 frontend 상수로.

### 4.3 track_classes + reason → "사고 유형" 문구

backend 가 보내는 raw 값:
- `track_classes`: `["forklift", "person"]` 등
- `reason`: `"imminent"` / `"approach"` / `"proximity"` 등

→ frontend 에서 *조합* 으로 한국어 문구 생성:

```typescript
const CLASS_KO: Record<string, string> = {
  forklift: "지게차",
  person: "사람",
}

const REASON_KO: Record<string, string> = {
  imminent: "충돌 임박",
  approach: "접근 중",
  proximity: "근접 감지",
}

function describe(classes: [string, string] | null, reason: string | null): string {
  if (!classes) return reason ? REASON_KO[reason] ?? reason : "위험 감지"
  const pair = `${CLASS_KO[classes[0]] ?? classes[0]}-${CLASS_KO[classes[1]] ?? classes[1]}`
  const r = REASON_KO[reason ?? ""] ?? "근접 감지"
  return `${pair} ${r}`  // 예: "지게차-사람 근접 감지"
}
```

이 한국어 매핑도 *후속 PR (PR C)* 에서 backend 측 변환 검토 — 일단 frontend 상수.

### 4.4 시각 표시

```typescript
const time = new Date(item.started_at).toLocaleTimeString("ko-KR", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
})
// → "14:32:28"
```

### 4.5 "전체 알림 보기" 클릭 시

전체 알림 목록 페이지 → 같은 `/api/events/episodes` 의 `limit` 늘려서 조회.

특정 사건 클릭 시 *frame 단위 상세* 가 필요하면:
```
GET /api/events?episode_id=abc12345-...
```
→ 이건 *후속 작업* (현재 `/api/events` 가 `episode_id` 필터 미지원, 추가 예정).

---

## 5. 한 사건의 *상세 정보* 가 필요하면

이 API 는 *목록용 집계*. 한 사건의 *frame 단위 timeline* (위험도 변화 그래프 등) 이 필요하면:

```
GET /api/events?episode_id=<UUID>     ← 후속 PR 에서 episode_id 필터 추가 예정
```

응답: 그 사건의 *모든 frame 단위 row* (현재 `EventItem[]` 형식, 이미 cam_id / tracks_snapshot / ring_buffer 포함).

ring_buffer (직전 10초 추론 결과 통째) 가 *사건 종료 frame* 의 마지막 row 에 들어있어 *리플레이* 용도로 활용 가능.

---

## 6. backend 가 보내지 *못하는* 정보 (현 시점)

다음은 *추후* backend 가 채울 예정. 현 단계 frontend 는 *없는 것으로 가정* 하거나 *상수 매핑*:

| 정보 | 언제 |
|------|------|
| 카메라 위치 라벨 (`"1F 입구-북측"`) | PR B — `/api/cameras` 메타데이터 API |
| reason / class 한국어 (`"지게차-사람 근접 감지"`) | PR C — backend 변환 (또는 frontend 상수로 끝낼 수도) |
| asset_id (지게차 운영번호 `"FK-007"`) | 자산관리 시스템 도입 후 (장기) |
| 위험구역 진입 감지 (`"보행자 구역 전입 감지"`) | Zone 기능 구현 후 (장기) |

---

## 7. 동작 예시 (DB 데이터 ↔ 응답)

### DB 의 collision_events 일부

```
id | created_at       | cam_id | episode_id | risk | reason   | tracks_snapshot
---|------------------|--------|------------|------|----------|------------------
 5 | 14:32:28.000     | cam-01 | abc-...    | 0.60 | approach | [{tid:10, class:forklift}, {tid:20, class:person}]
 6 | 14:32:29.500     | cam-01 | abc-...    | 0.85 | imminent | [{tid:10, ...}, {tid:20, ...}]
 7 | 14:32:31.000     | cam-01 | abc-...    | 0.92 | imminent | [...]
 8 | 14:32:33.000     | cam-01 | abc-...    | 0.92 | imminent | [...]
 9 | 14:32:34.500     | cam-01 | abc-...    | 0.50 | approach | [...]
10 | 14:32:35.456     | cam-01 | abc-...    | 0.28 | proximity| [...]  (ring_buffer 동봉)
```

(throttle 정책에 의해 *변화 시점 + 1초마다 1 row + 사건 종료* 만 남은 상태)

### 위 6 row 가 응답에서는 *1 사건* 으로

```json
{
  "episode_id": "abc-...",
  "cam_id": "cam-01",
  "started_at": "2026-05-21T14:32:28.000Z",
  "ended_at":   "2026-05-21T14:32:35.456Z",
  "max_risk": 0.92,
  "level": "위험",
  "track_classes": ["forklift", "person"],   ← row id=5 (사건 첫 row) 의 tracks_snapshot 에서 추출
  "reason": "approach",                       ← row id=5 의 reason
  "frame_count": 6
}
```

---

## 8. 변경/추가 요청

이 spec 자체에 의견 있으면 PR (`feat/events-episode-aggregation`) 댓글로. 응답 필드 추가/제거, 쿼리 파라미터 변경 등 frontend 측 요구 우선 반영.
