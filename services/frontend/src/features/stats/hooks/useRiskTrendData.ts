// 위험 추세 차트에 바로 넣을 30분 단위 episode 카운트 데이터를 제공하는 React 훅
import { useCallback } from 'react';
import { getAllEventEpisodes } from '../../alerts/api/eventsApi';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { buildRiskTrendPoints } from '../utils/riskTrend';

export function useRiskTrendData(hours = 24, intervalMinutes = 30, intervalMs = 30_000) {
  const queryFn = useCallback(async () => {
    // 위험 추세는 frame row가 아니라 episode 시작 시각 기준으로 집계.
    const episodes = await getAllEventEpisodes({
      since_hours: hours,
    });

    return buildRiskTrendPoints(
      episodes.items,
      hours,
      intervalMinutes,
    );
  }, [hours, intervalMinutes]);

  return usePollingQuery(queryFn, { intervalMs });
}