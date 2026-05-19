// 30분 같은 지정 간격 감지 건수 API를 조회하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getDetectionCounts } from '../api/statsApi';

export function useDetectionCounts(hours = 24, intervalMinutes = 30, intervalMs = 30_000) {
  // 새 대시보드 위험 추세는 hourly가 아니라 interval 기반 count를 사용
  const queryFn = useCallback(
    () => getDetectionCounts(hours, intervalMinutes),
    [hours, intervalMinutes],
  );

  return usePollingQuery(queryFn, { intervalMs });
}
