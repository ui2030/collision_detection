// 오늘 발생한 실 사고 이력을 모달로 표시하는 컴포넌트
import { useMemo, useState } from 'react';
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
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);

  const selectedIncident = useMemo(
    () => incidents.find((incident) => incident.id === selectedIncidentId) ?? incidents[0] ?? null,
    [incidents, selectedIncidentId],
  );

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
          <div className="incident-modal-layout">
            <div className="modal-list-stack">
              {incidents.map((incident) => (
                <button
                  key={incident.id}
                  type="button"
                  className={`modal-list-card incident-select-card ${
                    selectedIncident?.id === incident.id ? 'selected-row' : ''
                  }`}
                  onClick={() => setSelectedIncidentId(incident.id)}
                >
                  <div className="modal-list-card-top">
                    <strong>{incident.forkliftLabel}</strong>
                    <span>{getSeverityLabel(incident.severity)}</span>
                  </div>

                  <p>{incident.description}</p>

                  <small>
                    {incident.locationName} | {formatDateTime(incident.occurredAt)}
                  </small>
                </button>
              ))}

              {incidents.length === 0 && (
                <p className="modal-empty-text">오늘 발생한 사고 이력이 없습니다.</p>
              )}
            </div>

            <aside className="incident-detail-panel">
              {selectedIncident ? (
                <>
                  <h4>사고 상세 내역</h4>

                  <div className="incident-detail-grid">
                    <span>사고 ID</span>
                    <strong>{selectedIncident.id}</strong>

                    <span>발생시간</span>
                    <strong>{formatDateTime(selectedIncident.occurredAt)}</strong>

                    <span>사고 심각도</span>
                    <strong>{getSeverityLabel(selectedIncident.severity)}</strong>

                    <span>사고 위치</span>
                    <strong>{selectedIncident.locationName}</strong>

                    <span>사고 내역</span>
                    <strong>{selectedIncident.description}</strong>
                  </div>

                  <div className="incident-video-placeholder">
                    사고 영상 영역
                  </div>

                  <button className="incident-report-button" type="button" disabled>
                    리포트 다운로드 준비 중
                  </button>
                </>
              ) : (
                <p className="modal-empty-text">선택된 사고가 없습니다.</p>
              )}
            </aside>
          </div>
        </div>
      </section>
    </div>
  );
}