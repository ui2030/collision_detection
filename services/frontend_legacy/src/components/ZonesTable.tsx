// 구역별 현황 테이블.
//
// 데이터 소스: GET /zones (useZones 훅, 15s 폴링)
// 위험 레벨별 배지:
//   긴급 → 빨간색, 위험 → 주황색, 주의 → 노란색, 정상 → 초록색

import { useZones } from '../hooks/useSystem'
import type { ZoneRiskLevel } from '../types/api'

const LEVEL_CLASS: Record<ZoneRiskLevel, string> = {
  긴급: 'zone-badge--critical',
  위험: 'zone-badge--danger',
  주의: 'zone-badge--warn',
  정상: 'zone-badge--ok',
}

export function ZonesTable() {
  const { data, loading, error } = useZones()

  return (
    <div className="zones-table">
      <h3 className="widget-title">구역별 현황</h3>
      {error && <p className="error-msg">{error}</p>}
      {loading && !data && <p className="loading-msg">로딩 중...</p>}
      <table className="zones-table__table">
        <thead>
          <tr>
            <th>구역</th>
            <th>상태</th>
            <th>이벤트</th>
          </tr>
        </thead>
        <tbody>
          {data?.zones.map(zone => (
            <tr key={zone.id}>
              <td>{zone.name}</td>
              <td>
                <span className={`zone-badge ${LEVEL_CLASS[zone.level]}`}>
                  {zone.level}
                </span>
              </td>
              <td>{zone.event_count}건</td>
            </tr>
          ))}
          {data?.zones.length === 0 && (
            <tr>
              <td colSpan={3} className="zones-table__empty">구역 데이터 없음</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}
