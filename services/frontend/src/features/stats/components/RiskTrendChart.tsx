// 시간대별 위험 추세 차트를 API 데이터로 표시하는 컴포넌트
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useRiskTrendData } from '../hooks/useRiskTrendData';

type RiskTrendDotPayload = {
  showDot?: boolean;
};

type RiskTrendDotProps = {
  cx?: number;
  cy?: number;
  stroke?: string;
  payload?: RiskTrendDotPayload;
};

function renderHourlyDot({ cx, cy, stroke, payload }: RiskTrendDotProps) {
  // 30분 데이터는 유지하되, 실제 점은 정각 bucket만 표시.
  if (!payload?.showDot || cx === undefined || cy === undefined) {
    return <g />;
  }

  return (
    <circle
      cx={cx}
      cy={cy}
      r={3}
      fill={stroke ?? '#ef4444'}
      stroke={stroke ?? '#ef4444'}
    />
  );
}

export function RiskTrendChart() {
  const riskTrendQuery = useRiskTrendData(24, 30);

  // 30분 bucket의 최고 위험 점수와 측정 수를 차트 표시 키로 변환.
  const chartData = (riskTrendQuery.data ?? []).map((point) => ({
    time: point.time,
    score: point.riskScoreMax ?? 0,
    count: point.detectionCount,
    showDot: point.showDot,
  }));

  return (
    <div className="panel-box trend-panel">
      <div className="panel-heading-row">
        <h4 className="section-title">시간대별 위험 추세</h4>

        <div className="chart-legend">
          <span className="legend-score">위험 점수</span>
          <span className="legend-count">위험 감지 건수</span>
        </div>
      </div>

      <div className="chart-container">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 12, right: 18, bottom: 4, left: -20 }}>
            <XAxis
              dataKey="time"
              stroke="#7f94b4"
              fontSize={11}
              tickLine={false}
              axisLine={false}
            />

            <YAxis
              stroke="#7f94b4"
              fontSize={11}
              tickLine={false}
              axisLine={false}
            />

            <Tooltip
              contentStyle={{
                backgroundColor: '#0b1a30',
                borderColor: '#334155',
                color: '#fff',
              }}
            />

            <Line
              type="monotone"
              dataKey="score"
              stroke="#ef4444"
              strokeWidth={3}
              dot={renderHourlyDot}
              name="위험 점수"
            />

            <Line
              type="monotone"
              dataKey="count"
              stroke="#eab308"
              strokeWidth={2.5}
              dot={renderHourlyDot}
              name="위험 감지 건수"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}