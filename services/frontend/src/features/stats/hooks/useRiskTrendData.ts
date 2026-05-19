// 위험 추세 차트에 바로 넣을 30분 단위 병합 데이터를 제공하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getDetectionCounts, getRiskHistory } from '../api/statsApi';
import { buildRiskTrendPoints } from '../utils/riskTrend';

export function useRiskTrendData(hours = 24, intervalMinutes = 30, intervalMs = 30_000) {
  const queryFn = useCallback(async () => {
    const [riskHistory, detectionCounts] = await Promise.all([
      // 위험 점수 원본 조회
      getRiskHistory(hours * 60),
      // 감지 건수 원본 조회
      getDetectionCounts(hours, intervalMinutes),
    ]);

    // 차트 컴포넌트는 이 hook만 쓰면 risk와 count를 따로 병합하지 않아도 됨
    return buildRiskTrendPoints(
      riskHistory.points,
      detectionCounts.buckets,
      hours,
      intervalMinutes,
    );
  }, [hours, intervalMinutes]);

  return usePollingQuery(queryFn, { intervalMs });
}
