// 시간대별 감지 건수 조회 상태를 관리하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getStatsHourly } from '../api/statsApi';

export function useStatsHourly(hours = 24, intervalMs = 30_000) {
  // hours가 바뀌면 다른 조회 범위를 요청해야 하므로 dependency에 포함
  const queryFn = useCallback(() => getStatsHourly(hours), [hours]);

  return usePollingQuery(queryFn, { intervalMs });
}
