# 시간대별 위험 추세 차트 — 프론트 전달용

> 작성: 2026-05-21. **신규 backend endpoint** `/api/stats/risk-trend` 사용.
> 함께 보면 좋음: [today-kpi-cards.md](today-kpi-cards.md), [recent-alerts-episode-api.md](recent-alerts-episode-api.md)

## 1. 화면 목표

```
시간대별 위험 추세                          ●─ 위험 점수    ●─ 위험 감지 건수
100 ┤                                                                ┌─ 40
 75 ┤      ●●●─●            ●─●         ●─●                              30
 50 ┤  ●─●         ●─●          ●  ●─●         ●─●            ●─●        20
 25 ┤   ●●●         ●  ●─●         ●─●  ●─●  ●─●                         10
  0 └────────────────────────────────────────────────────────  0
    00:00  04:00  08:00  12:00  16:00  20:00  24:00
```

- 빨강 라인 (좌측 y축 0~100): **위험 점수** = bucket 의 max_risk × 100
- 노랑 라인 (우측 y축 0~40): **위험 감지 건수** = bucket 의 episode_count

호버 시 툴팁:
```
●  10:30
●─ 위험 점수      78
●─ 위험 감지 건수  23
```

## 2. 엔드포인트 — `/api/stats/risk-trend`

```
GET /api/stats/risk-trend?hours=24&bucket_minutes=30
```

### 쿼리 파라미터

| 이름 | 타입 | 기본값 | 의미 |
|------|-----|------|------|
| `hours` | int (1~168) | 24 | 과거 N 시간 |
| `bucket_minutes` | int (5~120) | 30 | bucket 크기 (분) |

### 핵심 — 사건(episode) 단위 집계

- **위험 점수** = bucket 안 *모든 사건의 max(max_risk) 의 최대값*
- **위험 감지 건수** = bucket 안에 *시작한 사건 수* (= 고유 episode_id 수)

⚠ frame 단위 row 카운트가 *아닙니다*. 같은 사고가 30 fps × 5초 = ~150 row 라도 **1 사건** 으로만 카운트.

bucket 기준은 episode 의 *시작 시각* (= 그 episode 의 첫 row created_at). 한 사건이 여러 bucket 에 걸쳐있어도 *시작 bucket 1 개* 에만 카운트.

## 3. 응답 구조

```json
{
  "buckets": [
    {
      "start_at": "2026-05-21T00:00:00Z",
      "max_risk": 0.0,
      "episode_count": 0
    },
    {
      "start_at": "2026-05-21T00:30:00Z",
      "max_risk": 0.42,
      "episode_count": 5
    },
    {
      "start_at": "2026-05-21T01:00:00Z",
      "max_risk": 0.78,
      "episode_count": 12
    },
    ...
  ],
  "hours": 24,
  "bucket_minutes": 30
}
```

### 필드별 설명

| 필드 | 타입 | 의미 |
|------|-----|------|
| `start_at` | ISO 8601 UTC | bucket 시작 시각 (분 단위로 floor — 30분이면 00:00, 00:30, 01:00, ...) |
| `max_risk` | float (0.0~1.0) | 이 bucket 안 모든 사건의 max(max_risk) |
| `episode_count` | int | 이 bucket 안에 시작한 사건 수 |
| `hours` | int | 요청한 조회 범위 |
| `bucket_minutes` | int | 요청한 bucket 크기 |

⚠ **빈 bucket 은 응답에 없음**. frontend 가 *00:00 ~ 24:00 연속 라인* 으로 그릴 때 빈 곳 0 으로 채움 (아래 §5).

## 4. 차트 표시 — Recharts 예시

```tsx
import { LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from "recharts"
import type { RiskTrendBucket } from "@/types/api"

function RiskTrendChart({ buckets }: { buckets: RiskTrendBucket[] }) {
  const data = buckets.map(b => ({
    time: new Date(b.start_at).toLocaleTimeString("ko-KR", {
      hour: "2-digit", minute: "2-digit", hour12: false,
    }),
    risk_score: Math.round(b.max_risk * 100),  // 0~100
    detect_count: b.episode_count,              // 0~~40
  }))

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data}>
        <XAxis dataKey="time" interval="preserveStartEnd" />
        <YAxis yAxisId="left"  domain={[0, 100]} />
        <YAxis yAxisId="right" orientation="right" domain={[0, 40]} />
        <Tooltip />
        <Legend />
        <Line yAxisId="left"  dataKey="risk_score"   name="위험 점수"      stroke="#ef4444" />
        <Line yAxisId="right" dataKey="detect_count" name="위험 감지 건수" stroke="#f59e0b" />
      </LineChart>
    </ResponsiveContainer>
  )
}
```

## 5. 빈 bucket 채우기 (이벤트 없는 시간대)

backend 가 *데이터 있는 bucket* 만 반환. 사용자 mockup 처럼 00:00 ~ 24:00 의 모든 30분 bucket 을 *연속 라인* 으로 그리려면 빈 bucket 도 0 으로:

```typescript
function fillEmptyBuckets(
  buckets: RiskTrendBucket[],
  startOfDay: Date,
  endOfDay: Date,
  bucketMinutes: number,
): RiskTrendBucket[] {
  const bucketMs = bucketMinutes * 60 * 1000
  const filled: RiskTrendBucket[] = []
  const map = new Map(buckets.map(b => [new Date(b.start_at).getTime(), b]))

  for (let t = startOfDay.getTime(); t < endOfDay.getTime(); t += bucketMs) {
    filled.push(
      map.get(t) ?? {
        start_at: new Date(t).toISOString(),
        max_risk: 0,
        episode_count: 0,
      }
    )
  }
  return filled
}
```

## 6. "점은 1시간 간격, 정보는 30분 단위" — UI 디테일

사용자 spec: *데이터는 30분 단위* 로 받지만 *x축 라벨은 1시간 간격* 으로만 표시. Recharts 의 `XAxis interval="preserveStartEnd"` 또는 `tickFormatter` 로 조정:

```tsx
<XAxis
  dataKey="time"
  // 30분 데이터 중 정시 (00분) 만 라벨에 표시
  tickFormatter={(val) => (val.endsWith(":00") ? val : "")}
/>
```

## 7. 변경/추가 요청

이 spec 의견 있으면 PR 댓글로. bucket 단위 변경, 데이터 형식 등 frontend 측 요구 우선 반영.
