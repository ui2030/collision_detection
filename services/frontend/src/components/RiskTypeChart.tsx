// 위험 유형 분포 — 도넛 차트 (SVG).
//
// 데이터 소스: GET /stats/risk-type (useRiskType, 30s 폴링)
// 유형: 접근 / 교차 / 추월 / 충돌 / 기타

import { useRiskType } from '../hooks/useStats'
import type { RiskTypeResponse } from '../types/api'

const CX = 55
const CY = 55
const R_OUTER = 45
const R_INNER = 28  // 도넛 구멍

const COLORS: Record<string, string> = {
  접근: '#3b82f6',
  교차: '#f59e0b',
  추월: '#8b5cf6',
  충돌: '#ef4444',
  기타: '#6b7280',
}

interface Slice {
  label: string
  count: number
  color: string
}

function buildSlices(data: RiskTypeResponse): Slice[] {
  return [
    { label: '접근', count: data.접근, color: COLORS.접근 },
    { label: '교차', count: data.교차, color: COLORS.교차 },
    { label: '추월', count: data.추월, color: COLORS.추월 },
    { label: '충돌', count: data.충돌, color: COLORS.충돌 },
    { label: '기타', count: data.기타, color: COLORS.기타 },
  ].filter(s => s.count > 0)
}

function arcPath(cx: number, cy: number, r: number, startAngle: number, endAngle: number): string {
  const toRad = (deg: number) => (deg - 90) * (Math.PI / 180)
  const x1 = cx + r * Math.cos(toRad(startAngle))
  const y1 = cy + r * Math.sin(toRad(startAngle))
  const x2 = cx + r * Math.cos(toRad(endAngle))
  const y2 = cy + r * Math.sin(toRad(endAngle))
  const large = endAngle - startAngle > 180 ? 1 : 0
  return `M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2}`
}

function donutSlicePath(cx: number, cy: number, rOuter: number, rInner: number,
  startAngle: number, endAngle: number): string {
  const toRad = (deg: number) => (deg - 90) * (Math.PI / 180)
  const large = endAngle - startAngle > 180 ? 1 : 0
  const ox1 = cx + rOuter * Math.cos(toRad(startAngle))
  const oy1 = cy + rOuter * Math.sin(toRad(startAngle))
  const ox2 = cx + rOuter * Math.cos(toRad(endAngle))
  const oy2 = cy + rOuter * Math.sin(toRad(endAngle))
  const ix1 = cx + rInner * Math.cos(toRad(endAngle))
  const iy1 = cy + rInner * Math.sin(toRad(endAngle))
  const ix2 = cx + rInner * Math.cos(toRad(startAngle))
  const iy2 = cy + rInner * Math.sin(toRad(startAngle))
  return `M ${ox1} ${oy1} A ${rOuter} ${rOuter} 0 ${large} 1 ${ox2} ${oy2}
          L ${ix1} ${iy1} A ${rInner} ${rInner} 0 ${large} 0 ${ix2} ${iy2} Z`
}

void arcPath  // 미사용 경고 억제

export function RiskTypeChart() {
  const { data, loading } = useRiskType(24)

  const slices = data ? buildSlices(data) : []
  const total = data?.total ?? 0

  let currentAngle = 0
  const paths = slices.map(slice => {
    const sweepAngle = (slice.count / total) * 360
    const path = donutSlicePath(CX, CY, R_OUTER, R_INNER, currentAngle, currentAngle + sweepAngle)
    currentAngle += sweepAngle
    return { ...slice, path }
  })

  return (
    <div className="risk-type-chart">
      <h3 className="widget-title">위험 유형 분포</h3>
      {loading && !data && <p className="loading-msg">로딩 중...</p>}
      <div className="risk-type-chart__inner">
        <svg viewBox="0 0 110 110" className="chart-svg chart-svg--donut">
          {total === 0 ? (
            <circle cx={CX} cy={CY} r={R_OUTER} fill="#1f2937" />
          ) : (
            paths.map(p => (
              <path key={p.label} d={p.path} fill={p.color} />
            ))
          )}
          {/* 도넛 중앙 총계 */}
          <text x={CX} y={CY - 4} textAnchor="middle" fontSize="14" fontWeight="bold" fill="#f3f4f6">{total}</text>
          <text x={CX} y={CY + 10} textAnchor="middle" fontSize="7" fill="#9ca3af">건</text>
        </svg>
        {/* 범례 */}
        <ul className="risk-type-chart__legend">
          {(slices.length > 0 ? slices : Object.entries(COLORS).map(([label, color]) => ({ label, count: 0, color }))).map(s => (
            <li key={s.label} className="legend-item">
              <span className="legend-dot" style={{ background: s.color }} />
              <span className="legend-label">{s.label}</span>
              <span className="legend-count">{s.count}건</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
