# 시간대별 위험 추세 차트 — 프론트 전달용

> 작성: 2026-05-21. **backend 코드 변경 없음** — 기존 `/api/stats/risk-history` 의 raw 시계열을 frontend 가 30분 bucket 으로 group 해서 표시.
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

- 빨강 라인 (좌측 y축 0~100): **위험 점수** = 30분 안의 max(risk) × 100
- 노랑 라인 (우측 y축 0~40): **위험 감지 건수** = 30분 안의 raw row 수

호버 시 툴팁:
```
●  10:30
●─ 위험 점수      78
●─ 위험 감지 건수  23
```

## 2. 데이터 소스

```
GET /api/stats/risk-history?minutes=1440
```

- `minutes=1440` = 최근 24시간
- 응답: raw 시계열 (1 row = 1 measurement) — backend 가 frame 단위 row 들을 그대로 보냄 (이미 throttle PR 이후라 사건당 ~10 row, 24h 총 수 천 row 수준)

응답 구조:
```json
{
  "points": [
    { "timestamp": "2026-05-21T00:05:23.421Z", "risk": 0.42 },
    { "timestamp": "2026-05-21T00:06:11.000Z", "risk": 0.55 },
    ...
  ],
  "minutes": 1440
}
```

> ⚠ 사건 단위 X — *measurement (frame 단위 throttle 통과 row)* 단위입니다. 사용자 mockup 의 "위험 감지 건수 23" 이 *raw 측정 수* 라는 직관과 일치.

## 3. 30분 bucket 으로 변환 (client-side)

backend 가 raw 만 보내고 *bucket 집계는 frontend*. 한 번에 group.

```typescript
import type { RiskHistoryPoint } from "@/types/api"

interface RiskTrendBucket {
  start_at: Date            // bucket 시작 시각 (00:00, 00:30, 01:00, ...)
  max_risk: number          // 0.0 ~ 1.0 → UI 에서 × 100
  count: number             // 이 bucket 안 raw row 수
}

const BUCKET_MINUTES = 30
const BUCKET_MS = BUCKET_MINUTES * 60 * 1000

function bucketize(points: RiskHistoryPoint[]): RiskTrendBucket[] {
  const map = new Map<number, RiskTrendBucket>()

  for (const p of points) {
    // timestamp 를 30분 단위 시작점으로 floor.
    const t = new Date(p.timestamp).getTime()
    const bucketKey = Math.floor(t / BUCKET_MS) * BUCKET_MS

    const existing = map.get(bucketKey)
    if (existing) {
      existing.max_risk = Math.max(existing.max_risk, p.risk)
      existing.count += 1
    } else {
      map.set(bucketKey, {
        start_at: new Date(bucketKey),
        max_risk: p.risk,
        count: 1,
      })
    }
  }

  // 시각 오름차순 정렬 — 라인 차트 x 축 방향.
  return [...map.values()].sort((a, b) => a.start_at.getTime() - b.start_at.getTime())
}
```

## 4. 빈 bucket 처리 (이벤트 없는 시간대)

위 함수는 *데이터 있는 bucket* 만 반환. 사용자 mockup 처럼 00:00 ~ 24:00 의 모든 30분 bucket 을 *연속 라인* 으로 그리려면 빈 bucket 도 0 으로 채워야 함:

```typescript
function fillEmptyBuckets(
  buckets: RiskTrendBucket[],
  startOfDay: Date,
  endOfDay: Date,
): RiskTrendBucket[] {
  const filled: RiskTrendBucket[] = []
  const map = new Map(buckets.map(b => [b.start_at.getTime(), b]))

  for (let t = startOfDay.getTime(); t < endOfDay.getTime(); t += BUCKET_MS) {
    filled.push(
      map.get(t) ?? { start_at: new Date(t), max_risk: 0, count: 0 }
    )
  }
  return filled
}
```

## 5. 차트 표시 (Recharts 예시)

```tsx
import { LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from "recharts"

function RiskTrendChart({ buckets }: { buckets: RiskTrendBucket[] }) {
  const data = buckets.map(b => ({
    time: b.start_at.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", hour12: false }),
    risk_score: Math.round(b.max_risk * 100),  // 0~100
    detect_count: b.count,                       // 0~~40
  }))

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data}>
        <XAxis dataKey="time" interval="preserveStartEnd" />
        <YAxis yAxisId="left"  domain={[0, 100]} />
        <YAxis yAxisId="right" orientation="right" domain={[0, 40]} />
        <Tooltip />
        <Legend />
        <Line yAxisId="left"  dataKey="risk_score"    name="위험 점수"     stroke="#ef4444" />
        <Line yAxisId="right" dataKey="detect_count"  name="위험 감지 건수" stroke="#f59e0b" />
      </LineChart>
    </ResponsiveContainer>
  )
}
```

## 6. 응답 크기 / 성능 메모

- throttle PR 이후: 사건당 ~6~11 row, 24h 일일 사건 수가 100 건이라 가정해도 ~1000 row 수준 → JSON 응답 ~50~100KB. 무시 가능.
- 그 이상 (예: 일주일 = `minutes=10080`) 은 응답 크기 ↑ → 별도 *집계 endpoint* 추가 검토 (후속).

## 7. 변경/추가 요청

이 spec 자체 의견 있으면 PR 댓글로. 30분 외 bucket 단위 변경, 응답 크기 우려 시 backend 측 집계 endpoint 추가 등 frontend 측 요구 우선.
