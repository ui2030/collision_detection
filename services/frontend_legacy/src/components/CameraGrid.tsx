// 카메라 상태 그리드 + 시스템 상태 카드.
//
// 데이터 소스:
//   GET /cameras       → 카메라 목록 + online/offline 상태 (30s 폴링)
//   GET /system/status → 업타임, 카메라 수 (15s 폴링)

import { useCameras, useSystemStatus } from '../hooks/useSystem'
import type { CameraInfo } from '../types/api'

function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  if (h > 0) return `${h}시간 ${m}분`
  return `${m}분`
}

export function CameraGrid() {
  const { data: camData, loading: camLoading } = useCameras()
  const { data: sysData } = useSystemStatus()

  return (
    <div className="camera-grid">
      <h3 className="widget-title">
        카메라 상태
        {sysData && (
          <span className="widget-title__sub">
            업타임 {formatUptime(sysData.uptime_seconds)}
          </span>
        )}
      </h3>
      {camLoading && !camData && <p className="loading-msg">로딩 중...</p>}
      <div className="camera-grid__items">
        {camData?.cameras.map(cam => (
          <CameraCard key={cam.id} cam={cam} />
        ))}
      </div>
    </div>
  )
}

function CameraCard({ cam }: { cam: CameraInfo }) {
  const isOnline = cam.status === 'online'
  return (
    <div className={`camera-card ${isOnline ? 'camera-card--online' : 'camera-card--offline'}`}>
      <span className="camera-card__indicator" />
      <span className="camera-card__name">{cam.name}</span>
      <span className="camera-card__status">{isOnline ? 'ON' : 'OFF'}</span>
    </div>
  )
}
