import { useStatsSummary } from '../hooks/useStats'

interface Props {
  maxRisk: number | null
}

export function KpiPanel({ maxRisk }: Props) {
  const { data } = useStatsSummary()
  const pct = maxRisk !== null ? Math.round(maxRisk * 100) : null

  return (
    <div className="kpi-panel">
      <div>
        <div className="kpi-panel__section-title">오늘 알림 수</div>
        <div className="kpi-panel__big-value">
          {data != null ? data.today_total : <span className="skeleton" />}
        </div>
      </div>

      <div className="kpi-panel__divider" />

      <div>
        <div className="kpi-panel__section-title">단계별 건수</div>
        <div className="kpi-panel__level-rows">
          <div className="kpi-panel__level-row kpi-panel__level-row--warn">
            <span className="kpi-panel__level-label">주의</span>
            <span className="kpi-panel__level-value">{data?.by_level['주의'] ?? '-'}</span>
          </div>
          <div className="kpi-panel__level-row kpi-panel__level-row--danger">
            <span className="kpi-panel__level-label">경고</span>
            <span className="kpi-panel__level-value">{data?.by_level['경고'] ?? '-'}</span>
          </div>
          <div className="kpi-panel__level-row kpi-panel__level-row--critical">
            <span className="kpi-panel__level-label">위험</span>
            <span className="kpi-panel__level-value">{data?.by_level['위험'] ?? '-'}</span>
          </div>
        </div>
      </div>

      <div className="kpi-panel__divider" />

      <div>
        <div className="kpi-panel__section-title">현재 위험도</div>
        <RiskGauge pct={pct} />
      </div>
    </div>
  )
}

// ── 반원형 게이지 (SVG) ───────────────────────────────────────────
// 중심 (70, 68), 반지름 54 → 반원 상단 통과
// polarXy(deg): math 각도 (CCW, 0°=오른쪽) → SVG 좌표
//   x = cx + r·cos(θ),  y = cy - r·sin(θ)  ← y 축 반전
// sweep-flag=0 (CCW in SVG) + large-arc=0 → 왼쪽(16,68)에서 상단 통과 → 오른쪽(124,68)

function RiskGauge({ pct }: { pct: number | null }) {
  const val = Math.max(0, Math.min(100, pct ?? 0))
  const cx = 70, cy = 68, r = 54

  function polarXy(deg: number) {
    const rad = (deg * Math.PI) / 180
    return { x: cx + r * Math.cos(rad), y: cy - r * Math.sin(rad) }
  }

  const left = polarXy(180)             // (16, 68) — 시작점
  const right = polarXy(0)              // (124, 68) — 끝점
  const fillEnd = polarXy(180 - val * 1.8) // pct=50 → polarXy(90) = 상단

  const strokeColor = val > 70 ? '#ef4444' : val > 40 ? '#f97316' : '#f59e0b'

  return (
    <div className="risk-gauge">
      <svg viewBox="0 0 140 90" className="risk-gauge__svg">
        {/* 배경 반원 */}
        <path
          d={`M ${left.x} ${left.y} A ${r} ${r} 0 0 0 ${right.x} ${right.y}`}
          fill="none" stroke="#374151" strokeWidth={10} strokeLinecap="round"
        />
        {/* 채움 (0일 때 렌더 생략) */}
        {val > 0 && (
          <path
            d={`M ${left.x} ${left.y} A ${r} ${r} 0 0 0 ${fillEnd.x} ${fillEnd.y}`}
            fill="none" stroke={strokeColor} strokeWidth={10} strokeLinecap="round"
          />
        )}
        <text
          x={cx} y={cy + 6}
          textAnchor="middle" fill="#f3f4f6"
          fontSize="22" fontWeight="700"
        >
          {pct !== null ? val : '--'}
        </text>
        <text x={cx} y={cy + 20} textAnchor="middle" fill="#9ca3af" fontSize="10">
          위험도
        </text>
      </svg>
    </div>
  )
}
