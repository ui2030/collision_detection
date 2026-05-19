// 오늘 알림 수와 단계별 알림 건수 조회 상태를 관리하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getStatsSummary } from '../api/statsApi';

export function useStatsSummary(intervalMs = 10_000) {
  // 통계 요약은 대시보드 상단성 데이터라 비교적 짧은 주기로 갱신
  const queryFn = useCallback(() => getStatsSummary(), []);

  return usePollingQuery(queryFn, { intervalMs });
}
