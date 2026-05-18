import { useRiskHistory, useStatsHourly } from '../hooks/useStats'

// SVG 고정 뷰박스
const VW = 400
const VH = 150
const M = { top: 10, right: 38, bottom: 22, left: 32 }
const IW = VW - M.left - M.right   // 차트 내부 너비 330
const IH = VH - M.top - M.bottom   // 차트 내부 높이 118

// X축: 최근 24시간 구간에서의 상대 위치 (0 ~ IW)
function xOf(ts: number, nowMs: number): number {
  const rangeMs = 24 * 3600_000
  return ((ts - (nowMs - rangeMs)) / rangeMs) * IW
}

// Y축 (공통 스케일): 0 ~ maxVal → IH ~ 0 (아래가 0)
function yOf(value: number, maxVal: number): number {
  return IH - (value / maxVal) * IH * 0.88
}

export function DualTrendChart() {
  const { data: riskData } = useRiskHistory(1440)   // 최근 24h 위험도 포인트
  const { data: hourlyData } = useStatsHourly(24)   // 24h 시간대별 건수

  const nowMs = Date.now()

  // ── 감지건수 바 ────────────────────────────────────────────────
  const buckets = hourlyData?.buckets ?? []
  const maxCount = Math.max(1, ...buckets.map(b => b.count))
  const barW = Math.max(2, IW / 24 - 2)

  // ── 위험도 라인 ────────────────────────────────────────────────
  const riskPoints = riskData?.points ?? []
  const riskPolyline = riskPoints
    .map(p => {
      const x = xOf(new Date(p.timestamp).getTime(), nowMs)
      const y = yOf(p.risk, 1)   // risk는 0~1
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')

  // ── X축 레이블: 6시간 단위 ─────────────────────────────────────
  const xLabels = [0, 6, 12, 18, 24].map(h => ({
    x: (h / 24) * IW,
    label: `${new Date(nowMs - (24 - h) * 3600_000).getHours()}시`,
  }))

  // ── 좌측 Y축 눈금 (위험도 0/50/100) ───────────────────────────
  const yGridLines = [0, 50, 100].map(v => ({
    y: yOf(v / 100, 1),
    label: String(v),
  }))

  return (
    <div className="dual-trend">
      <div className="dual-trend__title">위험도 추세 + 감지건수 (24h)</div>
      <div className="dual-trend__legend">
        <div className="dual-trend__legend-item">
          <div className="dual-trend__legend-dot" style={{ background: '#ef4444' }} />
          <span>위험도</span>
        </div>
        <div className="dual-trend__legend-item">
          <div className="dual-trend__legend-dot" style={{ background: '#f59e0b' }} />
          <span>감지건수</span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${VW} ${VH}`}
        preserveAspectRatio="none"
        className="dual-trend__svg"
      >
        <g transform={`translate(${M.left},${M.top})`}>
          {/* 수평 그리드 선 + 좌측 Y 레이블 */}
          {yGridLines.map(({ y, label }) => (
            <g key={label}>
              <line x1={0} y1={y} x2={IW} y2={y} stroke="#1f2937" strokeWidth={1} />
              <text x={-4} y={y + 3} textAnchor="end" fontSize={9} fill="#4b5563">
                {label}
              </text>
            </g>
          ))}

          {/* 우측 Y 레이블 (감지건수) */}
          <text x={IW + 4} y={IH} fontSize={9} fill="#4b5563">0</text>
          <text x={IW + 4} y={12} fontSize={9} fill="#4b5563">{maxCount}</text>

          {/* 시간대별 감지건수 바 (노란색) */}
          {buckets.map((b, i) => {
            const x = xOf(new Date(b.hour).getTime(), nowMs)
            const bh = (b.count / maxCount) * IH * 0.88
            return (
              <rect
                key={i}
                x={x - barW / 2}
                y={IH - bh}
                width={barW}
                height={bh}
                fill="#f59e0b"
                fillOpacity={0.5}
                rx={1}
              />
            )
          })}

          {/* 위험도 라인 (빨간색) */}
          {riskPoints.length > 1 && (
            <polyline
              points={riskPolyline}
              fill="none"
              stroke="#ef4444"
              strokeWidth={1.5}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          )}

          {/* X축 선 */}
          <line x1={0} y1={IH} x2={IW} y2={IH} stroke="#374151" strokeWidth={1} />

          {/* X축 레이블 */}
          {xLabels.map(({ x, label }) => (
            <text key={label} x={x} y={IH + 14} textAnchor="middle" fontSize={9} fill="#4b5563">
              {label}
            </text>
          ))}
        </g>
      </svg>
    </div>
  )
}
