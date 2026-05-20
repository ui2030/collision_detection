// 오늘 알림 수 요약 카드를 표시하는 컴포넌트
import { FaBell } from 'react-icons/fa';
import { useStatsSummary } from '../hooks/useStatsSummary';

export function TodayAlertCard() {
  const statsSummaryQuery = useStatsSummary();
  const statsSummary = statsSummaryQuery.data;

  // API 응답이 아직 없을 때 화면 깨짐 방지.
  const todayTotal = statsSummary?.today_total ?? 0;

  // 위험 단계별 알림 수 기본값 처리.
  const dangerCount = statsSummary?.by_level?.['위험'] ?? 0;
  const warningCount = statsSummary?.by_level?.['경고'] ?? 0;
  const cautionCount = statsSummary?.by_level?.['주의'] ?? 0;

  return (
    <div className="metric-card alert-card">
      <span className="metric-icon">
        <FaBell color="#f3ef10" />
      </span>

      <div className="alert-summary-content">
        <p className="metric-label">오늘 알림 수</p>

        <p className="metric-value value-amber">
          {todayTotal} <span className="unit">건</span>
        </p>

        <div className="metric-sub-stats">
          <span className="sub-red">위험 {dangerCount}</span>
          <span>|</span>
          <span className="sub-amber">경고 {warningCount}</span>
          <span>|</span>
          <span className="sub-white">주의 {cautionCount}</span>
        </div>
      </div>
    </div>
  );
}