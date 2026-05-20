// 실제 사고 건수와 사고 이력 버튼을 표시하는 카드 컴포넌트
import { PiSirenDuotone } from 'react-icons/pi';
import { useDummyIncidents } from '../hooks/useDummyIncidents';

interface AccidentCountCardProps {
  onOpenHistory: () => void;
}

export function AccidentCountCard({ onOpenHistory }: AccidentCountCardProps) {
  const incidentSummary = useDummyIncidents();

  return (
    <div className="metric-card incident-card">
      <span className="metric-icon">
        <PiSirenDuotone color="red" />
      </span>

      <div className="metric-body">
        <p className="metric-label">실 사고 건수</p>

        <p className="metric-value value-red">
          {incidentSummary.todayTotal} <span className="unit">건</span>
        </p>

        <button className="history-link" type="button" onClick={onOpenHistory}>
          <span className="hover-underline-ltr">오늘 발생한 사고 이력 &gt;</span>
        </button>
      </div>
    </div>
  );
}