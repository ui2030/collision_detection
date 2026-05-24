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

  // 30분 bucket의 위험/경고/주의 episode 수를 차트 표시 키로 변환.
  const chartData = (riskTrendQuery.data ?? []).map((point) => ({
    time: point.time,
    bucketStart: point.bucketStart,
    danger: point.dangerCount,
    warning: point.warningCount,
    caution: point.cautionCount,
    showDot: point.showDot,
  }));

  return (
    <div className="panel-box trend-panel">
      <div className="panel-heading-row">
        <h4 className="section-title">시간대별 위험 추세</h4>

        <div className="chart-legend">
          <span className="legend-danger">위험</span>
          <span className="legend-warning">경고</span>
          <span className="legend-caution">주의</span>
        </div>
      </div>

      <div className="chart-container">
        <ResponsiveContainer width="100%" height="100%" minHeight={160}>
          <LineChart data={chartData} margin={{ top: 12, right: 18, bottom: 4, left: -20 }}>
            <XAxis
              dataKey="bucketStart"
              tickFormatter={(_, index) => chartData[index]?.time ?? ''}
              stroke="#7f94b4"
              fontSize={11}
              tickLine={false}
              axisLine={false}
              interval={7}
            />

            <YAxis
              allowDecimals={false}
              stroke="#7f94b4"
              fontSize={11}
              tickLine={false}
              axisLine={false}
            />

            <Tooltip
              labelFormatter={(_, payload) => payload?.[0]?.payload?.time ?? ''}
              contentStyle={{
                backgroundColor: '#0b1a30',
                borderColor: '#334155',
                color: '#fff',
              }}
            />

            <Line
              type="monotone"
              dataKey="danger"
              stroke="#ef4444"
              strokeWidth={3}
              dot={renderHourlyDot}
              name="위험"
            />

            <Line
              type="monotone"
              dataKey="warning"
              stroke="#f59e0b"
              strokeWidth={2.5}
              dot={renderHourlyDot}
              name="경고"
            />

            <Line
              type="monotone"
              dataKey="caution"
              stroke="#ffffff"
              strokeWidth={2.5}
              dot={renderHourlyDot}
              name="주의"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
