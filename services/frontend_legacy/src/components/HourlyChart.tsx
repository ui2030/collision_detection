// 시간대별 위험도 분포 — 수직 막대 차트 (SVG).
//
// 데이터 소스: GET /stats/hourly (useStatsHourly, 30s 폴링)
// 이벤트 없는 시간대(버킷 누락)는 0으로 채워서 24시간 연속 표시.

import { useStatsHourly } from '../hooks/useStats'

const SVG_W = 320
const SVG_H = 100
const BAR_GAP = 2
const PADDING = { top: 8, bottom: 20, left: 28, right: 4 }

export function HourlyChart() {
  const { data, loading } = useStatsHourly(24)

  // 24시간 버킷을 hour(0~23) 인덱스 배열로 정규화
  const buckets = buildBuckets(data?.buckets ?? [], 24)
  const maxCount = Math.max(...buckets, 1)

  const chartW = SVG_W - PADDING.left - PADDING.right
  const chartH = SVG_H - PADDING.top - PADDING.bottom
  const barW = (chartW - BAR_GAP * (buckets.length - 1)) / buckets.length

  const nowHour = new Date().getUTCHours()

  return (
    <div className="hourly-chart">
      <h3 className="widget-title">시간대별 위험도 분포 (24h)</h3>
      {loading && !data && <p className="loading-msg">로딩 중...</p>}
      <svg viewBox={`0 0 ${SVG_W} ${SVG_H}`} className="chart-svg">
        {/* Y축 눈금선 */}
        {[0, 0.5, 1].map(ratio => {
          const y = PADDING.top + chartH * (1 - ratio)
          return (
            <line
              key={ratio}
              x1={PADDING.left} y1={y}
              x2={SVG_W - PADDING.right} y2={y}
              stroke="#2a3040" strokeWidth="1"
            />
          )
        })}
        {/* 막대 */}
        {buckets.map((count, i) => {
          const barH = (count / maxCount) * chartH
          const x = PADDING.left + i * (barW + BAR_GAP)
          const y = PADDING.top + chartH - barH
          const isCurrent = i === nowHour
          return (
            <rect
              key={i}
              x={x} y={y}
              width={barW} height={barH}
              fill={isCurrent ? '#f59e0b' : '#3b82f6'}
              opacity={count === 0 ? 0.2 : 0.85}
            />
          )
        })}
        {/* X축 레이블: 0, 6, 12, 18, 23 */}
        {[0, 6, 12, 18, 23].map(h => {
          const x = PADDING.left + h * (barW + BAR_GAP) + barW / 2
          return (
            <text
              key={h}
              x={x} y={SVG_H - 4}
              textAnchor="middle"
              fontSize="8" fill="#6b7280"
            >
              {h}
            </text>
          )
        })}
        {/* Y축 최대값 레이블 */}
        <text x={PADDING.left - 2} y={PADDING.top + 6}
          textAnchor="end" fontSize="8" fill="#6b7280">{maxCount}</text>
      </svg>
    </div>
  )
}

function buildBuckets(buckets: { hour: string; count: number }[], hours: number): number[] {
  const result = new Array<number>(hours).fill(0)
  for (const b of buckets) {
    const h = new Date(b.hour).getUTCHours()
    result[h] = b.count
  }
  return result
}
