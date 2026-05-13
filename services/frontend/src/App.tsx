// 대시보드 최상위 컴포넌트.
//
// 레이아웃 (PDF 디자인 기준):
//   헤더: 로고 + KPI 카드 4개 + 시계 + WS 상태
//   좌측: 알림 이력 리스트
//   중앙: 실시간 CCTV + DetectionOverlay
//   우측: 원형 위험 게이지 (WebSocket 실시간)
//   하단 좌: 위험 구역 현황 (HeatmapView)
//   하단 중: 시간대별 막대차트 + 위험 유형 도넛차트
//   하단 우: 위험도 추세 라인차트 + 카메라 그리드
//   푸터: 최근 알림 상세

import { useEffect, useState } from 'react'
import './App.css'
import { useDetectionStream } from './hooks/useDetectionStream'
import { VideoView } from './components/VideoView'
import { KpiCards } from './components/KpiCards'
import { AlertsList } from './components/AlertsList'
import { RiskGauge } from './components/RiskGauge'
import { HeatmapView } from './components/HeatmapView'
import { HourlyChart } from './components/HourlyChart'
import { RiskTypeChart } from './components/RiskTypeChart'
import { RiskTrendChart } from './components/RiskTrendChart'
import { CameraGrid } from './components/CameraGrid'
import { ZonesTable } from './components/ZonesTable'

const STREAM_SRC = '/stream.mjpg'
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
  const now = useClockTick()

  const topAlert = latestFrame && latestFrame.alerts.length > 0
    ? latestFrame.alerts.reduce((a, b) => a.risk > b.risk ? a : b)
    : null

  return (
    <div className="dashboard">
      {/* ── 헤더 ──────────────────────────────────────────────── */}
      <header className="dashboard__header">
        <span className="header__logo">⚡ 지게차 충돌 위험 관제</span>
        <div className="header__kpi">
          <KpiCards latestFrame={latestFrame} />
        </div>
        <div className="ws-indicator">
          <span className={`ws-indicator__dot ${connected ? 'ws-indicator__dot--connected' : ''}`} />
          {connected ? 'LIVE' : '연결 끊김'}
        </div>
        <span className="header__time">
          {now.toLocaleTimeString('ko-KR')}
        </span>
      </header>

      {/* ── 메인 그리드 ───────────────────────────────────────── */}
      <main className="dashboard__main">
        {/* 좌측: 알림 이력 */}
        <div className="panel panel--left">
          <AlertsList />
        </div>

        {/* 중앙: CCTV */}
        <div className="panel panel--center">
          <div className="cctv-panel__video">
            <VideoView
              src={STREAM_SRC}
              isStream
              videoWidth={VIDEO_WIDTH}
              videoHeight={VIDEO_HEIGHT}
              tracks={latestFrame?.tracks ?? []}
            />
          </div>
        </div>

        {/* 우측: 충돌 위험 게이지 */}
        <div className="panel panel--right">
          <RiskGauge latestFrame={latestFrame} />
        </div>

        {/* 하단 좌: 구역 히트맵 */}
        <div className="panel panel--bottom-left">
          <HeatmapView />
        </div>

        {/* 하단 중: 막대 + 도넛 차트 */}
        <div className="panel panel--bottom-center">
          <HourlyChart />
          <RiskTypeChart />
        </div>

        {/* 하단 우: 라인 차트 + 카메라 그리드 + 구역 테이블 */}
        <div className="panel panel--bottom-right">
          <RiskTrendChart />
          <CameraGrid />
          <ZonesTable />
        </div>
      </main>

      {/* ── 푸터 상태바 ──────────────────────────────────────── */}
      <footer className="dashboard__footer">
        {latestFrame ? (
          <>
            <span>프레임 #{latestFrame.frame_id}</span>
            <span>{latestFrame.tracks.length}개 객체 추적 중</span>
          </>
        ) : (
          <span>스트림 대기 중...</span>
        )}
        {topAlert && (
          <span className="footer__alert">
            ⚠ F-{topAlert.track_ids[0]} ↔ P-{topAlert.track_ids[1]}
            &nbsp;위험도 {Math.round(topAlert.risk * 100)}%
            {topAlert.ttc_seconds != null && ` · TTC ${topAlert.ttc_seconds.toFixed(1)}s`}
          </span>
        )}
      </footer>
    </div>
  )
}
