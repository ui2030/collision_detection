// 지게차 충돌 방지 관제 대시보드의 정적 메인 레이아웃을 구성하는 페이지
import { useState } from 'react';
import { CameraListPanel } from '../features/cameras/components/CameraListPanel';
import { CameraManageModal } from '../features/cameras/components/CameraManageModal';
import { useCameraLiveStatus } from '../features/cameras/hooks/useCameraLiveStatus';
import { TodayAlertCard } from '../features/stats/components/TodayAlertCard';
import { AccidentCountCard } from '../features/incidents/components/AccidentCountCard';
import { IncidentHistoryModal } from '../features/incidents/components/IncidentHistoryModal';
import { useDummyIncidents } from '../features/incidents/hooks/useDummyIncidents';
import { AllAlertsModal } from '../features/alerts/components/AllAlertsModal';
import { RecentAlertList } from '../features/alerts/components/RecentAlertList';
import { RiskTrendChart } from '../features/stats/components/RiskTrendChart';
import { QuickActions } from '../features/actions/components/QuickActions';
import { VideoMonitor } from '../features/monitoring/components/VideoMonitor';
import { RiskScoreCard } from '../features/monitoring/components/RiskScoreCard';
import { useDetectionStream } from '../features/monitoring/hooks/useDetectionStream';
import { useCurrentTime } from '../shared/hooks/useCurrentTime';
import { MdPerson } from "react-icons/md";
import { FaRegBell, FaShieldAlt } from "react-icons/fa";
import './DashboardPage.css';


function DashboardPage() {
  const [selectedCameraId, setSelectedCameraId] = useState('cam-01');
  const [isCameraManageOpen, setIsCameraManageOpen] = useState(false);

  const [isIncidentHistoryOpen, setIsIncidentHistoryOpen] = useState(false);
  const [isAllAlertsOpen, setIsAllAlertsOpen] = useState(false);
  const incidentSummary = useDummyIncidents();

  const currentTime = useCurrentTime();
  const detectionStream = useDetectionStream();
  // 카메라별 실시간 live 상태 — WS DetectionFrame 의 last-seen 으로 판단.
  // backend 의 /cameras 응답 status 보다 우선 적용해 "등록되어 있지만 실제로
  // 연결 안 된" 카메라 (예: cam-03 dummy) 가 자동으로 offline 으로 보이게 한다.
  const liveStatus = useCameraLiveStatus(detectionStream.latestFrame);

  // 카메라 선택 시 inference 의 active-cam 도 같이 전환.
  //
  // 왜 필요한가:
  //   카메라 N대를 동시 추론하면 CPU N배 (Mac 4코어 환경에서 카메라 1대 ~315%,
  //   2대 동시는 사실상 불가 — frame drop). inference 가 "현재 보고 있는 카메라만"
  //   추론하도록 endpoint 호출로 알림.
  //
  // 동작:
  //   1. setSelectedCameraId — 로컬 UI state 즉시 갱신 (사용자 피드백 빠름)
  //   2. fetch PUT /api/active-cam/{cameraId} — inference 에 전환 신호
  //   3. inference 가 이전 active 카메라에 빈 DetectionFrame 1회 push (DB null 기록)
  //
  // 실패 처리:
  //   네트워크 / inference 다운 등으로 fetch 실패해도 UI 는 그대로 두고 console 에만 기록.
  //   → 사용자가 새 카메라 frame 안 오는 걸로 알아챔 (자연스러운 fallback).
  //
  // proxy:
  //   /api/active-cam → nginx.conf (prod) 또는 vite.config.ts (dev) 가 inference 로 forward.
  //   /api/* (backend 행) 와 구분되도록 둘 다 더 구체적인 prefix 가 먼저 매치되게 정의돼있음.
  const handleSelectCamera = async (cameraId: string) => {
    setSelectedCameraId(cameraId);
    try {
      const response = await fetch(`/api/active-cam/${cameraId}`, { method: 'PUT' });
      if (!response.ok) {
        console.warn('[active-cam] 전환 응답 비정상:', response.status, await response.text());
      }
    } catch (err) {
      console.error('[active-cam] 전환 실패:', err);
    }
  };

  return (
    <div className="dashboard-container">
      <header className="dashboard-header">
        <div className="header-logo">
          <span className="logo-icon"><FaShieldAlt size={16}/></span>
          <h1>지게차 충돌 방지 모니터링 시스템</h1>
        </div>
        <div className="header-info">
          <span className="server-time">{currentTime}</span>
          <span className="header-icon header-bell"><FaRegBell size={18}/></span>
          <div className="user-profile">
            <span className='header-icon header-person'><MdPerson size={20}/></span>
            <span className="user-name">운영자</span>
            <span className="dropdown-arrow">▼</span>
          </div>
        </div>
      </header>

      <section className="dashboard-body-top">
        <CameraListPanel
          selectedCameraId={selectedCameraId}
          onSelectCamera={handleSelectCamera}
          onOpenManage={() => setIsCameraManageOpen(true)}
          liveStatus={liveStatus}
        />

        <VideoMonitor selectedCameraId={selectedCameraId} latestFrame={detectionStream.latestFrame} />

        <section className="sidebar-widgets">

          <TodayAlertCard />

          <AccidentCountCard
            onOpenHistory={() => setIsIncidentHistoryOpen(true)}
          />

          <RiskScoreCard
            selectedCameraId={selectedCameraId}
            latestFrame={detectionStream.latestFrame}
          />
        </section>
      </section>

      <section className="dashboard-body-bottom">
        <RiskTrendChart />

        <RecentAlertList
          onOpenAllAlerts={() => setIsAllAlertsOpen(true)}
        />

        <QuickActions />
      </section>
      <CameraManageModal
        open={isCameraManageOpen}
        onClose={() => setIsCameraManageOpen(false)}
        liveStatus={liveStatus}
      />
      <IncidentHistoryModal
        open={isIncidentHistoryOpen}
        incidents={incidentSummary.items}
        onClose={() => setIsIncidentHistoryOpen(false)}
      />
      <AllAlertsModal
        open={isAllAlertsOpen}
        onClose={() => setIsAllAlertsOpen(false)}
      />
    </div>
  );
}

export default DashboardPage;
