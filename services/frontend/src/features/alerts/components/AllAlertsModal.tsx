// 전체 위험 알림 목록을 모달로 표시하는 컴포넌트
import { PiWarningDuotone } from 'react-icons/pi';
import { useRecentAlerts } from '../hooks/useRecentAlerts';

interface AllAlertsModalProps {
  open: boolean;
  onClose: () => void;
}

function getLevelLabelClass(levelType: string) {
  // 모달에서도 기존 위험 단계 색상 체계 유지.
  if (levelType === 'danger') {
    return 'log-danger';
  }

  if (levelType === 'warning') {
    return 'log-warning';
  }

  return 'log-info';
}

export function AllAlertsModal({ open, onClose }: AllAlertsModalProps) {
  const allAlerts = useRecentAlerts(30);
  const alertItems = allAlerts.alertItems;

  if (!open) {
    return null;
  }

  return (
    <div className="dashboard-modal-backdrop" role="presentation" onClick={onClose}>
      <section
        className="dashboard-modal all-alerts-modal"
        role="dialog"
        aria-modal="true"
        aria-label="전체 알림 보기"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="dashboard-modal-header">
          <div>
            <h3>전체 알림 보기</h3>
            <p>최근 알림과 동일하게 threshold 기반 위험 알림만 표시합니다.</p>
          </div>

          <button className="dashboard-modal-close" type="button" onClick={onClose}>
            닫기
          </button>
        </div>

        <div className="dashboard-modal-body">
          <div className="modal-list-stack">
            {alertItems.map((alert) => (
              <article key={alert.id} className="modal-list-card">
                <div className="modal-list-card-top">
                  <strong className={getLevelLabelClass(alert.levelType)}>
                    <PiWarningDuotone size={15} color="#ffbb00" /> {alert.level}
                  </strong>
                  <span>{alert.time}</span>
                </div>

                <p>{alert.message}</p>

              <div className="alert-detail-grid">
                <span>알림 ID</span>
                <strong>{alert.displayId}</strong>

                <span>발생 시간</span>
                <strong>{alert.time}</strong>

                <span>위험도</span>
                <strong>{alert.level}</strong>

                <span>위험점수</span>
                <strong>{alert.riskScore}/100</strong>

                <span>발생위치</span>
                <strong>{alert.camera} {alert.location}</strong>

                <span>발생원인</span>
                <strong>{alert.reason}</strong>
              </div>
              </article>
            ))}

            {alertItems.length === 0 && (
              <p className="modal-empty-text">표시할 알림이 없습니다.</p>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}