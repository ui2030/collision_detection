// 위험 점수 시계열 조회 상태를 관리하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getRiskHistory } from '../api/statsApi';

export function useRiskHistory(minutes = 1440, intervalMs = 30_000) {
  // minutes가 바뀌면 12시간, 24시간 등 다른 기간을 조회할 수 있음
  const queryFn = useCallback(() => getRiskHistory(minutes), [minutes]);

  return usePollingQuery(queryFn, { intervalMs });
}
