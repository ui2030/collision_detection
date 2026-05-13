// KPI 카드 4개 — 대시보드 상단 요약 지표.
//
// 현재 위험도: WebSocket latestFrame.alerts 에서 max(risk) 계산 → 진짜 실시간.
//   alerts 가 비어있으면 0% (현재 위험한 쌍 없음).
//   REST /stats/summary 의 latest_risk 는 DB 마지막 저장 이벤트라 몇 초~몇 분 전
//   값일 수 있어서 "현재" 지표로 부적합.
//
// 오늘 알림 / 고위험 / 주의: REST /stats/summary 누적 통계.

import type { DetectionFrame } from '../types/detection'
import { useStatsSummary } from '../hooks/useStats'

interface KpiCardsProps {
  latestFrame: DetectionFrame | null
}

export function KpiCards({ latestFrame }: KpiCardsProps) {
  const { data, loading } = useStatsSummary()

  // 현재 프레임의 알림 중 가장 높은 위험도. alerts 없으면 0.
  const currentRiskPct = latestFrame && latestFrame.alerts.length > 0
    ? Math.round(Math.max(...latestFrame.alerts.map(a => a.risk)) * 100)
    : 0

  const highRisk = data ? data.by_level.위험 + data.by_level.치명 : null

  return (
    <div className="kpi-cards">
      <KpiCard
        label="현재 위험도"
        value={`${currentRiskPct}%`}
        accent={currentRiskPct >= 80 ? 'critical' : currentRiskPct >= 60 ? 'danger' : currentRiskPct >= 30 ? 'warn' : 'normal'}
      />
      <KpiCard
        label="오늘 알림"
        value={data ? `${data.today_total}건` : '—'}
        loading={loading && !data}
      />
      <KpiCard
        label="고위험 (위험+치명)"
        value={highRisk != null ? `${highRisk}건` : '—'}
        accent={highRisk != null && highRisk > 0 ? 'danger' : 'normal'}
        loading={loading && !data}
      />
      <KpiCard
        label="주의"
        value={data ? `${data.by_level.주의}건` : '—'}
        accent={data && data.by_level.주의 > 0 ? 'warn' : 'normal'}
        loading={loading && !data}
      />
    </div>
  )
}

interface KpiCardProps {
  label: string
  value: string
  accent?: 'normal' | 'warn' | 'danger' | 'critical'
  loading?: boolean
}

function KpiCard({ label, value, accent = 'normal', loading = false }: KpiCardProps) {
  return (
    <div className={`kpi-card kpi-card--${accent}`}>
      <span className="kpi-card__label">{label}</span>
      <span className="kpi-card__value">
        {loading ? <span className="skeleton" /> : value}
      </span>
    </div>
  )
}
