// 알림 이력 리스트 — 최근 충돌 이벤트 목록.
//
// 데이터 소스: GET /events (useEvents 훅, 10초 폴링)
// 위험 레벨별 색상:
//   치명 → 빨간색, 위험 → 주황색, 주의 → 노란색

import { useEvents } from '../hooks/useEvents'
import type { EventItem, RiskLevel } from '../types/api'

// reason 코드 → 한국어 레이블
const REASON_LABEL: Record<string, string> = {
  fast_approach: '접근',
  collision_path: '교차',
  sudden_stop: '추월',
  collision: '충돌',
}

function formatTime(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

const LEVEL_CLASS: Record<RiskLevel, string> = {
  치명: 'level--critical',
  위험: 'level--danger',
  주의: 'level--warn',
}

export function AlertsList() {
  const { data, loading, error } = useEvents(20)

  return (
    <div className="alerts-list">
      <h3 className="widget-title">알림 이력</h3>
      {error && <p className="error-msg">{error}</p>}
      {loading && !data && <p className="loading-msg">로딩 중...</p>}
      <ul className="alerts-list__items">
        {data?.items.map(item => (
          <AlertRow key={item.id} item={item} />
        ))}
        {data?.items.length === 0 && (
          <li className="alerts-list__empty">이벤트 없음</li>
        )}
      </ul>
    </div>
  )
}

function AlertRow({ item }: { item: EventItem }) {
  const reasonLabel = item.reason ? (REASON_LABEL[item.reason] ?? item.reason) : '—'
  const riskPct = Math.round(item.risk * 100)
  const ttc = item.ttc_seconds != null ? `${item.ttc_seconds.toFixed(1)}s` : '—'

  return (
    <li className={`alert-row ${LEVEL_CLASS[item.level]}`}>
      <span className="alert-row__time">{formatTime(item.created_at)}</span>
      <span className="alert-row__ids">
        F-{item.track_ids[0]} → P-{item.track_ids[1]}
      </span>
      <span className="alert-row__reason">{reasonLabel}</span>
      <span className="alert-row__risk">{riskPct}%</span>
      <span className="alert-row__ttc">{ttc}</span>
    </li>
  )
}
