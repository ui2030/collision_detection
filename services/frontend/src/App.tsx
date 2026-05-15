// 대시보드 최상위 컴포넌트 — 최종 도안 기준 레이아웃.
//
// 비율 (화면 크기 무관하게 퍼센테이지로 고정):
//   가로: 좌 15% | 중 57% | 우 28%
//   세로: 헤더 52px | 메인 나머지 (상 58% 영상 | 하 42% 하단)
//   하단: 트렌드 45% | 최근알림 35% | 빠른대응 20%

import { useEffect, useState } from 'react'
import './App.css'
import { useDetectionStream } from './hooks/useDetectionStream'
import { CameraListPanel } from './components/CameraListPanel'
import { VideoPanel } from './components/VideoPanel'
import { KpiPanel } from './components/KpiPanel'
import { DualTrendChart } from './components/DualTrendChart'
import { RecentAlertsList } from './components/RecentAlertsList'
import { QuickActions } from './components/QuickActions'

const VIDEO_WIDTH = 1280
const VIDEO_HEIGHT = 720

function useClockTick() {
  const [now, setNow] = useState(new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

export default function App() {
  const { latestFrame, connected } = useDetectionStream()
  const [selectedCam, setSelectedCam] = useState<string>('cam-01')
  const now = useClockTick()

  // "cam-01" → "1", "cam-02" → "2" — inference 스트림 URL 에서 쓰는 cam_id 는 숫자만.
  const camIdx = selectedCam.replace(/^cam-0*/, '') || '1'
  const streamUrl = `/stream/${camIdx}.mjpg`

  const hasAlert = (latestFrame?.alerts?.length ?? 0) > 0
  const maxRisk = latestFrame && latestFrame.alerts.length > 0
    ? Math.max(...latestFrame.alerts.map(a => a.risk))
    : null

  const dateStr = now.toLocaleDateString('ko-KR', { year: 'numeric', month: '2-digit', day: '2-digit' })
  const timeStr = now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header__left">
          <span className="app-header__shield">🛡</span>
          <span className="app-header__title">지게차 충돌 방지 모니터링 시스템</span>
        </div>
        <div className="app-header__right">
          <span className="app-header__datetime">{dateStr} {timeStr}</span>
          <button className="app-header__icon-btn" title="알림">🔔</button>
          <button className="app-header__mode-btn">☽ 야간 모드</button>
          <button className="app-header__user-btn">👤 운영자 ▾</button>
        </div>
      </header>

      <div className="app-body">
        <aside className="app-sidebar">
          <CameraListPanel selectedCam={selectedCam} onSelect={setSelectedCam} />
        </aside>

        <div className="app-center">
          <div className="app-video-area">
            <VideoPanel
              videoWidth={VIDEO_WIDTH}
              videoHeight={VIDEO_HEIGHT}
              latestFrame={latestFrame}
              connected={connected}
              hasAlert={hasAlert}
              selectedCam={selectedCam}
              streamUrl={streamUrl}
            />
          </div>
          <div className="app-bottom">
            <div className="app-bottom__trend">
              <DualTrendChart />
            </div>
            <div className="app-bottom__alerts">
              <RecentAlertsList />
            </div>
            <div className="app-bottom__actions">
              <QuickActions />
            </div>
          </div>
        </div>

        <aside className="app-kpi-panel">
          <KpiPanel maxRisk={maxRisk} />
        </aside>
      </div>
    </div>
  )
}
