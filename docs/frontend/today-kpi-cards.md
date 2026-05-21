# 대시보드 상단 KPI 카드 3개 — frontend 형 전달용

> 작성: 2026-05-21. 구현 PR (`fix/stats-summary-episode-count`) 진행 중.
> 직전 spec: [recent-alerts-episode-api.md](recent-alerts-episode-api.md) ("최근 알림" 패널).
> 함께 보면 좋음: [docs/proposals/11-db-alert-storage-policy.md](../proposals/11-db-alert-storage-policy.md) (DB 저장 정책).

## 0. 카드 3 종 한눈에

```
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────────┐
│  🔔 오늘 알림 수  │  │  🚨 실 사고 건수  │  │  🚜 최고 위험 객체    │
│   37 건          │  │   5 건           │  │   지게차 #7 (F-07)  │
│ 위험3 경고24 주의10│  │ 오늘 발생한 사고 ↗ │  │   92 / 100          │
│                 │  │                 │  │   1층 입구-북측 14:32:40│
└─────────────────┘  └─────────────────┘  └─────────────────────┘
```

각 카드의 데이터 출처 / 변환 / 화면 표시 매핑 — 아래.

---

## 1. 카드 ① "오늘 알림 수"

### 1.1 표시 항목

- 큰 숫자: 오늘 발생한 **사건(episode) 수**
- 세 단계 분리: **위험 N | 경고 N | 주의 N**

### 1.2 데이터 소스

```
GET /api/stats/summary
```

응답 (관련 필드만):
```json
{
  "today_total": 37,
  "by_level": { "주의": 10, "경고": 24, "위험": 3 },
  ...
}
```

### 1.3 핵심 변경 (이전과 다름)

**이전**: frame 단위 row 카운트 → 같은 사건이 ~150 row 라 *10배 부풀려진 숫자*. 또 risk 0.5 → 0.9 변화한 사건이 *주의/경고/위험 셋 다* 에 카운트되는 중복 문제.

**이후 (이번 PR)**: 사건(episode) 단위. **한 사건 = 한 단계에만** 카운트 (max_risk 기준).

예시:
- 사건 A: risk 0.5 → 0.9 → 0.6 변화 → max_risk=0.9 → "위험" 1건
- 사건 B: risk 0.4 → 0.6 → 0.55 → max_risk=0.6 → "경고" 1건
- 사건 C: risk 0.35 유지 → max_risk=0.35 → "주의" 1건

→ today_total = 3, by_level = {위험:1, 경고:1, 주의:1}.

### 1.4 단계 → 색상 매핑 (참고)

| level | 색상 | 아이콘 |
|-------|-----|------|
| "위험" | 빨강 | ⚠ |
| "경고" | 주황 | ⚠ |
| "주의" | 노랑 | 🚶 또는 ⚠ |

---

## 2. 카드 ② "실 사고 건수"

### 2.1 표시 항목

- 큰 숫자: 오늘 발생한 **실 사고** 수 (위 ① 의 *알림* 과 다름 — 진짜 사고만)
- "오늘 발생한 사고 이력 ↗" 클릭 시 팝업

### 2.2 현 단계 — 더미 데이터

backend 가 "실 사고" 를 *구분해서 기록할 메커니즘이 아직 없음* (수동 라벨링 / 운영자 확인 / 외부 시스템 연동 등이 필요). 그래서 *frontend 가 임시로 mock 데이터*:

```typescript
// 임시 — backend endpoint 생기면 fetch 로 교체.
const MOCK_INCIDENTS: Incident[] = [
  {
    id: "incident-001",
    object: "지게차 #7",
    cause: "지정 속도 초과 + 사람 근접",
    location: "1층 출하장",
    occurred_at: "2026-05-21T13:42:15Z",
    severity: "중대",
  },
  // ...
]

const todayIncidentCount = MOCK_INCIDENTS.length   // 5
```

### 2.3 팝업 / 사고 이력 상세 spec

클릭 시 팝업 또는 별도 페이지에 표시:

| 필드 | 예시 |
|------|------|
| 사고낸 객체 | "지게차 #7 (F-07)" |
| 사고 원인 | "지정 속도 초과 + 사람 근접" |
| 사고 위치 | "1층 출하장" |
| 날짜 + 시간 | "2026-05-21 13:42:15" |
| 사고 심각도 | "경미" / "중대" / "심각" (3 단계) |

### 2.4 후속 PR (별도)

backend 측에 `/api/incidents` endpoint 추가 예정:
- 운영자가 *수동으로 사고 등록* 하는 inteface (관리자 페이지)
- 또는 *높은 risk + 운영자 confirm* 워크플로우

이 PR 스코프 아님. 일단 frontend mock 으로.

---

## 3. 카드 ③ "최고 위험 객체"

### 3.1 표시 항목

- 객체 종류 + 번호 + (운영번호): "지게차 #7 (F-07)"
- 점수: **92** / 100
- 위치 라벨: "1층 입구-북측"
- 시각: "14:32:40"

### 3.2 데이터 소스

```
GET /api/stats/summary
```

응답 (관련 필드만):
```json
{
  ...
  "top_risk_episode": {
    "episode_id": "abc-uuid-...",
    "cam_id": "cam-01",
    "started_at": "2026-05-21T14:32:40.123Z",
    "max_risk": 0.92,
    "level": "위험",
    "track_ids": [7, 23],
    "track_classes": ["forklift", "person"],
    "reason": "imminent",
    "frame_count": 8,
    ...
  }
}
```

→ 오늘 max(max_risk) 사건 1개. DB 가 비어있으면 `null`.

### 3.3 표시 매핑

| 화면 | 데이터 |
|------|------|
| **지게차** | `CLASS_KO[top_risk_episode.track_classes[0]]` — frontend 상수 매핑 |
| **#7** | `top_risk_episode.track_ids[0]` — 그 객체의 track_id |
| **(F-07)** | asset_id 매핑 — 현재 없음. 임시: `\`F-${top_risk_episode.track_ids[0].toString().padStart(2, '0')}\`` 같은 더미 |
| **92** / 100 | `Math.round(top_risk_episode.max_risk * 100)` |
| **1층 입구-북측** | `CAM_LABELS[top_risk_episode.cam_id]` — frontend 상수 매핑 |
| **14:32:40** | `new Date(top_risk_episode.started_at).toLocaleTimeString('ko-KR', { hour12: false })` |

### 3.4 변환 코드 예시

```typescript
const CLASS_KO: Record<string, string> = {
  forklift: "지게차",
  person: "사람",
}

const CAM_LABELS: Record<string, string> = {
  "cam-01": "1층 입구-북측",
  "cam-02": "1층 중앙 통로",
  // ...
}

function formatTopRisk(ep: EpisodeItem | null) {
  if (!ep || !ep.track_classes || !ep.track_ids) return null
  // *위험 주체* 는 forklift 인 쪽. 두 번째 인덱스에 forklift 가 있을 수도.
  const forkliftIdx = ep.track_classes.indexOf("forklift")
  const idx = forkliftIdx >= 0 ? forkliftIdx : 0  // forklift 없으면 첫 객체
  return {
    klass: CLASS_KO[ep.track_classes[idx]] ?? ep.track_classes[idx],
    trackId: ep.track_ids[idx],
    assetId: `F-${String(ep.track_ids[idx]).padStart(2, "0")}`,   // 임시 더미
    score: Math.round(ep.max_risk * 100),
    location: CAM_LABELS[ep.cam_id ?? ""] ?? ep.cam_id ?? "알 수 없음",
    time: new Date(ep.started_at).toLocaleTimeString("ko-KR", {
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }),
  }
}
```

### 3.5 asset_id 갭

"F-07" 같은 *영구 운영번호* 는 자산관리 시스템 (장비대장) 의존. 현재 backend 가 *track_id (세션 식별자, 재검출 시 새 번호)* 만 보냄 → frontend 가 *임시 매핑* 으로 표시. 자산관리 도입 후 backend 가 `asset_id` 필드 채워 보낼 예정 (장기 후속).

---

## 4. 한 API 호출 = 3 카드 데이터

이 카드 3 개 중 ①, ③ 은 `/api/stats/summary` 한 번에 받음:

```typescript
const summary = await fetch('/api/stats/summary').then(r => r.json())
// → today_total, by_level, top_risk_episode 다 들어있음.
```

② (실 사고) 만 mock 또는 별도 endpoint.

---

## 5. 변경/추가 요청

이 spec 자체에 의견 있으면 PR 댓글로. asset_id 매핑 방식, 위치 라벨 backend 이관 여부 등 frontend 측 요구 우선 반영.
