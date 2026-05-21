// 위험 추세 차트에 바로 넣을 30분 단위 병합 데이터를 제공하는 React 훅
import { useCallback } from 'react';
import { getAllEventEpisodes } from '../../alerts/api/eventsApi';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getRiskHistory } from '../api/statsApi';
import { buildRiskTrendPoints } from '../utils/riskTrend';

export function useRiskTrendData(hours = 24, intervalMinutes = 30, intervalMs = 30_000) {
  const queryFn = useCallback(async () => {
    const [riskHistory, episodes] = await Promise.all([
      // 위험 점수 원본 조회
      getRiskHistory(hours * 60),

      // 위험 감지 건수는 frame row가 아니라 episode 수로 집계
      getAllEventEpisodes({
        since_hours: hours,
      }),
    ]);

    return buildRiskTrendPoints(
      riskHistory.points,
      episodes.items,
      hours,
      intervalMinutes,
    );
  }, [hours, intervalMinutes]);

  return usePollingQuery(queryFn, { intervalMs });
}