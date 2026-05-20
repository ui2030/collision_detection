// 오늘 발생한 실 사고 이력을 모달로 표시하는 컴포넌트
import { formatDateTime } from '../../../shared/utils/date';
import type { IncidentItem } from '../types/incident';

interface IncidentHistoryModalProps {
  open: boolean;
  incidents: IncidentItem[];
  onClose: () => void;
}

function getSeverityLabel(severity: IncidentItem['severity']) {
  // 사고 심각도 원문을 관제 화면의 한국어 라벨로 변환.
  if (severity === 'critical') {
    return '심각';
  }

  if (severity === 'major') {
    return '중대';
  }

  return '경미';
}

export function IncidentHistoryModal({
  open,
  incidents,
  onClose,
}: IncidentHistoryModalProps) {
  if (!open) {
    return null;
  }

  return (
    <div className="dashboard-modal-backdrop" role="presentation" onClick={onClose}>
      <section
        className="dashboard-modal incident-history-modal"
        role="dialog"
        aria-modal="true"
        aria-label="오늘 발생한 사고 이력"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="dashboard-modal-header">
          <div>
            <h3>오늘 발생한 사고 이력</h3>
            <p>최근 알림과 분리된 실제 사고 기록입니다.</p>
          </div>

          <button className="dashboard-modal-close" type="button" onClick={onClose}>
            닫기
          </button>
        </div>

        <div className="dashboard-modal-body">
          <div className="modal-list-stack">
            {incidents.map((incident) => (
              <article key={incident.id} className="modal-list-card">
                <div className="modal-list-card-top">
                  <strong>{incident.forkliftLabel}</strong>
                  <span>{getSeverityLabel(incident.severity)}</span>
                </div>

                <p>{incident.description}</p>

                <small>
                  {incident.locationName} | {formatDateTime(incident.occurredAt)}
                </small>
              </article>
            ))}

            {incidents.length === 0 && (
              <p className="modal-empty-text">오늘 발생한 사고 이력이 없습니다.</p>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}