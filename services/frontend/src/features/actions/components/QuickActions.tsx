// 단계별 대응 버튼 UI를 표시하는 컴포넌트
import { MdPerson, MdSpeed } from 'react-icons/md';
import { PiMegaphoneDuotone } from 'react-icons/pi';

export function QuickActions() {
  return (
    <div className="panel-box actions-panel">
      <h4 className="section-title">단계별 대응</h4>

      <div className="step-action-grid">
        <button type="button" className="step-card card-step1">
          <span className="step-badge badge-step1">1단계</span>
          <span className="step-icon">
            <PiMegaphoneDuotone color="#ffffff" />
          </span>
          <p className="step-title">경고방송</p>
          <p className="step-desc">현장 경고 및 방송 송출</p>
        </button>

        <button type="button" className="step-card card-step2">
          <span className="step-badge badge-step2">2단계</span>
          <span className="step-icon">
            <MdSpeed color="#ffffff" />
          </span>
          <p className="step-title">지게차 속도 제한</p>
          <p className="step-desc">지게차 최고 속도 제한</p>
        </button>

        <button type="button" className="step-card card-step3">
          <span className="step-badge badge-step3">3단계</span>
          <span className="step-icon">
            <MdPerson color="#ffffff" />
          </span>
          <p className="step-title">관리자 호출</p>
          <p className="step-desc">관리자에게 긴급 알림</p>
        </button>
      </div>
    </div>
  );
}