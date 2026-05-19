// 지게차 충돌 방지 관제 대시보드의 정적 메인 레이아웃을 구성하는 페이지
import { useState } from 'react';
import { CameraListPanel } from '../features/cameras/components/CameraListPanel';
import { CameraManageModal } from '../features/cameras/components/CameraManageModal';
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
          onSelectCamera={setSelectedCameraId}
          onOpenManage={() => setIsCameraManageOpen(true)}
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
