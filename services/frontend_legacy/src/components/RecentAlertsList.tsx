import { useEvents } from '../hooks/useEvents'
import type { RiskLevel } from '../types/api'

function levelClass(level: RiskLevel): string {
  if (level === '주의') return 'warn'
  if (level === '경고') return 'danger'
  return 'critical'
}

function levelLabel(level: RiskLevel): string {
  return level
}

function formatTime(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleTimeString('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

export function RecentAlertsList() {
  const { data, loading } = useEvents(30, 0, 10_000)

  return (
    <div className="recent-alerts">
      <div className="recent-alerts__header">최근 알림</div>
      <div className="recent-alerts__list">
        {loading && !data && (
          <div className="recent-alerts__empty">로딩 중…</div>
        )}
        {data && data.items.length === 0 && (
          <div className="recent-alerts__empty">알림 없음</div>
        )}
        {data?.items.map(item => (
          <div key={item.id} className="alert-row">
            <span className={`alert-badge alert-badge--${levelClass(item.level)}`}>
              {levelLabel(item.level)}
            </span>
            <span className="alert-row__desc">
              {item.reason ?? `트랙 ${item.track_ids.join('·')}`}
            </span>
            <span className="alert-row__time">{formatTime(item.created_at)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
