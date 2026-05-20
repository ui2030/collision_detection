// 최근 위험 알림 목록과 전체 알림 보기 버튼을 표시하는 컴포넌트
import { PiWarningDuotone } from 'react-icons/pi';
import { useRecentAlerts } from '../hooks/useRecentAlerts';

interface RecentAlertListProps {
  onOpenAllAlerts: () => void;
}

function getLogClassName(levelType: string) {
  // 위험 단계에 따라 기존 로그 색상 클래스 결정.
  if (levelType === 'danger') {
    return 'log-danger';
  }

  if (levelType === 'warning') {
    return 'log-warning';
  }

  return 'log-info';
}

export function RecentAlertList({ onOpenAllAlerts }: RecentAlertListProps) {
  const recentAlerts = useRecentAlerts(8);
  const alertItems = recentAlerts.alertItems;

  return (
    <div className="panel-box recent-alert-panel">
      <h4 className="section-title">최근 알림</h4>

      <div className="log-list-scroll">
        {alertItems.map((alert) => (
          <div key={alert.id} className="log-row">
            <span className={`log-type-col ${getLogClassName(alert.levelType)}`}>
              <PiWarningDuotone size={14} color="#ffbb00" /> {alert.level}
            </span>

            <span className="log-loc-col">
              {alert.camera} {alert.location}
            </span>

            <span className="log-msg-col">{alert.message}</span>
            <span className="log-time-col">{alert.time}</span>
          </div>
        ))}

        {alertItems.length === 0 && (
          <div className="log-row">
            <span className="log-type-col log-info">
              <PiWarningDuotone size={14} color="#ffbb00" /> 대기
            </span>
            <span className="log-loc-col">-</span>
            <span className="log-msg-col">최근 알림이 없습니다.</span>
            <span className="log-time-col">-</span>
          </div>
        )}
      </div>

      <button className="view-all-btn" type="button" onClick={onOpenAllAlerts}>
        <span className="hover-underline-ltr">전체 알림 보기 &gt;</span>
      </button>
    </div>
  );
}