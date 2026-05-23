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
  const allAlerts = useRecentAlerts(50);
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
          <div className="modal-table-wrap">
            <table className="dashboard-modal-table alert-history-table">
              <thead>
                <tr>
                  <th>알림 ID</th>
                  <th>발생 시간</th>
                  <th>위험도</th>
                  <th>위험점수</th>
                  <th>발생위치</th>
                  <th>발생원인</th>
                </tr>
              </thead>

              <tbody>
                {alertItems.map((alert) => (
                  <tr key={alert.id}>
                    <td>{alert.displayId}</td>
                    <td>{alert.time}</td>
                    <td>
                      <span className={`alert-level-cell ${getLevelLabelClass(alert.levelType)}`}>
                        <PiWarningDuotone size={15} color="currentColor" /> {alert.level}
                      </span>
                    </td>
                    <td>{alert.riskScore}점</td>
                    <td>{alert.camera} {alert.location}</td>
                    <td>{alert.reason}</td>
                  </tr>
                ))}

                {alertItems.length === 0 && (
                  <tr>
                    <td colSpan={6} className="modal-empty-text">
                      표시할 알림이 없습니다.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}