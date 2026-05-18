// 위험도 추세 라인 차트 (SVG).
//
// 데이터 소스: GET /stats/risk-history (useRiskHistory, 15s 폴링)
// X축: 시간(분 단위 레이블), Y축: risk 0.0~1.0
// 임계선: 0.6 (위험), 0.8 (치명)

import { useRiskHistory } from '../hooks/useStats'

const SVG_W = 320
const SVG_H = 80
const PADDING = { top: 8, bottom: 18, left: 24, right: 8 }

export function RiskTrendChart() {
  const { data, loading } = useRiskHistory(60)

  const points = data?.points ?? []
  const chartW = SVG_W - PADDING.left - PADDING.right
  const chartH = SVG_H - PADDING.top - PADDING.bottom

  const toX = (i: number) =>
    PADDING.left + (points.length > 1 ? (i / (points.length - 1)) * chartW : chartW / 2)
  const toY = (risk: number) =>
    PADDING.top + chartH * (1 - risk)

  const polyline = points.map((p, i) => `${toX(i)},${toY(p.risk)}`).join(' ')

  // 치명(0.8) / 위험(0.6) 임계선 Y
  const y08 = toY(0.8)
  const y06 = toY(0.6)

  return (
    <div className="risk-trend-chart">
      <h3 className="widget-title">위험도 추세 (최근 60분)</h3>
      {loading && !data && <p className="loading-msg">로딩 중...</p>}
      <svg viewBox={`0 0 ${SVG_W} ${SVG_H}`} className="chart-svg">
        {/* 배경 */}
        <rect x={PADDING.left} y={PADDING.top} width={chartW} height={chartH} fill="#111827" rx="2" />
        {/* 임계선 */}
        <line x1={PADDING.left} y1={y08} x2={SVG_W - PADDING.right} y2={y08}
          stroke="#ef4444" strokeWidth="0.8" strokeDasharray="3 2" opacity="0.6" />
        <text x={PADDING.left - 2} y={y08 + 3} textAnchor="end" fontSize="6" fill="#ef4444">0.8</text>
        <line x1={PADDING.left} y1={y06} x2={SVG_W - PADDING.right} y2={y06}
          stroke="#f59e0b" strokeWidth="0.8" strokeDasharray="3 2" opacity="0.6" />
        <text x={PADDING.left - 2} y={y06 + 3} textAnchor="end" fontSize="6" fill="#f59e0b">0.6</text>
        {/* 라인 */}
        {points.length >= 2 && (
          <polyline
            points={polyline}
            fill="none"
            stroke="#3b82f6"
            strokeWidth="1.5"
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        )}
        {/* 마지막 점 강조 */}
        {points.length > 0 && (
          <circle
            cx={toX(points.length - 1)}
            cy={toY(points[points.length - 1].risk)}
            r="3" fill="#60a5fa"
          />
        )}
        {/* 데이터 없음 */}
        {points.length === 0 && !loading && (
          <text x={SVG_W / 2} y={SVG_H / 2} textAnchor="middle" fontSize="9" fill="#6b7280">
            데이터 없음
          </text>
        )}
        {/* X축: 시작/끝 레이블 */}
        {points.length >= 2 && (
          <>
            <text x={PADDING.left} y={SVG_H - 2} fontSize="7" fill="#6b7280">
              {formatMinute(points[0].timestamp)}
            </text>
            <text x={SVG_W - PADDING.right} y={SVG_H - 2} textAnchor="end" fontSize="7" fill="#6b7280">
              {formatMinute(points[points.length - 1].timestamp)}
            </text>
          </>
        )}
      </svg>
    </div>
  )
}

function formatMinute(iso: string): string {
  const d = new Date(iso)
  return `${d.getUTCHours().toString().padStart(2, '0')}:${d.getUTCMinutes().toString().padStart(2, '0')}`
}
