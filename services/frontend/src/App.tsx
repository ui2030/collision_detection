<<<<<<< HEAD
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


function useClockTick() {
  const [now, setNow] = useState(new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

export default function App() {
  const { frames, connected } = useDetectionStream()
  const [selectedCam, setSelectedCam] = useState<string>('cam-01')
  const now = useClockTick()

  // 선택된 카메라의 최신 frame 만 조회 — 다른 카메라 frame 이 화면을 덮어쓰지 않음.
  // 아직 도착 안 한 카메라면 undefined → null 로 통일해 컴포넌트가 빈 화면 처리.
  // 타입은 hook 의 frames Record 에서 자동 추론 (DetectionFrame | undefined → | null).
  const latestFrame = frames[selectedCam] ?? null

  // inference 의 cam_id 와 stream URL 식별자가 같은 형식 (cam-XX) — 변환 불필요.
  // 예: selectedCam='cam-01' → /stream/cam-01.mjpg
  const streamUrl = `/stream/${selectedCam}.mjpg`

  const hasAlert = (latestFrame?.alerts?.length ?? 0) > 0
  const maxRisk = latestFrame && latestFrame.alerts.length > 0
    ? Math.max(...latestFrame.alerts.map(a => a.risk))
    : null

  const dateStr = now.toLocaleDateString('ko-KR', { year: 'numeric', month: '2-digit', day: '2-digit' })
  const timeStr = now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
=======
// 지게차 충돌 방지 모니터링 프론트의 최상위 앱 컴포넌트
>>>>>>> c595dd7 (feat: 프론트 신규 작업공간 구성)

function App() {
  return (
<<<<<<< HEAD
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
=======
    <main>
      <h1>지게차 충돌 방지 모니터링 시스템</h1>
    </main>
  );
>>>>>>> c595dd7 (feat: 프론트 신규 작업공간 구성)
}

export default App;