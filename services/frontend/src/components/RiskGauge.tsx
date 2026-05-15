// 충돌 위험 모니터 — 원형 게이지 (SVG).
//
// 실시간 WebSocket latestFrame.alerts 에서 max(risk) 를 받아 표시.
// 위험 단계별 색상:
//   0~30%   → 정상 (초록)
//   30~60%  → 주의 (노랑)
//   60~80%  → 위험 (주황)
//   80~100% → 치명 (빨강)
//
// + 가장 위험한 alert 의 TTC 시간, 발생 track_ids 도 함께 표시.

import type { DetectionFrame } from '../types/detection'

interface RiskGaugeProps {
  latestFrame: DetectionFrame | null
}

const REASON_LABEL: Record<string, string> = {
  fast_approach: '빠른 접근',
  collision_path: '충돌 경로',
  sudden_stop: '급정지',
  collision: '충돌',
}

function riskColor(pct: number): string {
  if (pct >= 80) return '#ef4444'
  if (pct >= 60) return '#f97316'
  if (pct >= 30) return '#f59e0b'
  return '#22c55e'
}

function riskLabel(pct: number): string {
  if (pct >= 80) return '위험'
  if (pct >= 60) return '경고'
  if (pct >= 30) return '주의'
  return '정상'
}

// SVG 원호 경로: 반지름 r, 중심 (cx, cy), startDeg=−135°, sweepDeg = pct*270/100
const CX = 70
const CY = 70
const R = 55
const START_DEG = -135
const TOTAL_DEG = 270

function gaugePath(pct: number): string {
  const toRad = (deg: number) => deg * (Math.PI / 180)
  const sweepDeg = (pct / 100) * TOTAL_DEG
  const endDeg = START_DEG + sweepDeg
  const x1 = CX + R * Math.cos(toRad(START_DEG))
  const y1 = CY + R * Math.sin(toRad(START_DEG))
  const x2 = CX + R * Math.cos(toRad(endDeg))
  const y2 = CY + R * Math.sin(toRad(endDeg))
  const large = sweepDeg > 180 ? 1 : 0
  return `M ${x1} ${y1} A ${R} ${R} 0 ${large} 1 ${x2} ${y2}`
}

function gaugeTrackPath(): string {
  const toRad = (deg: number) => deg * (Math.PI / 180)
  const x1 = CX + R * Math.cos(toRad(START_DEG))
  const y1 = CY + R * Math.sin(toRad(START_DEG))
  const x2 = CX + R * Math.cos(toRad(START_DEG + TOTAL_DEG))
  const y2 = CY + R * Math.sin(toRad(START_DEG + TOTAL_DEG))
  return `M ${x1} ${y1} A ${R} ${R} 0 1 1 ${x2} ${y2}`
}

export function RiskGauge({ latestFrame }: RiskGaugeProps) {
  const topAlert = latestFrame && latestFrame.alerts.length > 0
    ? latestFrame.alerts.reduce((a, b) => a.risk > b.risk ? a : b)
    : null

  const riskPct = topAlert ? Math.round(topAlert.risk * 100) : 0
  const color = riskColor(riskPct)
  const label = riskLabel(riskPct)

  return (
    <div className="risk-gauge">
      <h3 className="widget-title">충돌 위험 모니터</h3>
      <div className="risk-gauge__inner">
        <svg viewBox="0 0 140 120" className="risk-gauge__svg">
          {/* 배경 트랙 */}
          <path d={gaugeTrackPath()} fill="none" stroke="#1f2937" strokeWidth="10" strokeLinecap="round" />
          {/* 실제 게이지 */}
          {riskPct > 0 && (
            <path d={gaugePath(riskPct)} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round" />
          )}
          {/* 중앙 숫자 */}
          <text x={CX} y={CY + 4} textAnchor="middle" fontSize="26" fontWeight="bold" fill={color}>
            {riskPct}
          </text>
          <text x={CX} y={CY + 18} textAnchor="middle" fontSize="9" fill="#9ca3af">%</text>
          {/* 위험 레벨 레이블 */}
          <text x={CX} y={CY + 32} textAnchor="middle" fontSize="11" fontWeight="600" fill={color}>
            {label}
          </text>
        </svg>
        {/* 부가 정보 */}
        <dl className="risk-gauge__details">
          <dt>TTC</dt>
          <dd>{topAlert?.ttc_seconds != null ? `${topAlert.ttc_seconds.toFixed(1)}s` : '—'}</dd>
          <dt>사유</dt>
          <dd>{topAlert?.reason ? (REASON_LABEL[topAlert.reason] ?? topAlert.reason) : '—'}</dd>
          <dt>추적 ID</dt>
          <dd>{topAlert ? `F-${topAlert.track_ids[0]} / P-${topAlert.track_ids[1]}` : '—'}</dd>
        </dl>
      </div>
    </div>
  )
}
