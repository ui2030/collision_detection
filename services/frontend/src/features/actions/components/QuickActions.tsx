// 단계별 대응 카드 UI를 표시하는 컴포넌트
import { FaShieldAlt } from 'react-icons/fa';
import { MdSpeed } from 'react-icons/md';
import { PiMegaphoneDuotone } from 'react-icons/pi';

export function QuickActions() {
  return (
    <div className="panel-box actions-panel">
      <h4 className="section-title">단계별 대응</h4>

      <div className="step-action-grid">
        <button className="action-button" type="button">
          <span className="action-icon action-icon-broadcast">
            <PiMegaphoneDuotone size={22} />
          </span>
          <span>경고방송</span>
        </button>

        <button className="action-button" type="button">
          <span className="action-icon action-icon-speed">
            <MdSpeed size={22} />
          </span>
          <span>지게차 속도 제한</span>
        </button>

        <button className="action-button" type="button">
          <span className="action-icon action-icon-manager">
            <FaShieldAlt size={20} />
          </span>
          <span>관리자 호출</span>
        </button>
      </div>
    </div>
  );
}