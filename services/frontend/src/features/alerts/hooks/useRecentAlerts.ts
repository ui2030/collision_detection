// 최근 알림 목록 조회와 실 사고 제외 필터링을 담당하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getEvents } from '../api/eventsApi';
import type { EventItem } from '../types/event';

function isThresholdAlert(event: EventItem) {
  // 현재 backend에는 event_type이 없으므로 기존 이벤트는 threshold 알림으로 취급
  return !event.event_type || event.event_type === 'threshold_alert';
}

export function useRecentAlerts(limit = 8, intervalMs = 10_000) {
  const queryFn = useCallback(async () => {
    const response = await getEvents({ limit, offset: 0 });

    return {
      ...response,
      // 실 사고는 최근 알림이 아니라 incidents feature에서 따로 표시
      items: response.items.filter(isThresholdAlert),
    };
  }, [limit]);

  return usePollingQuery(queryFn, { intervalMs });
}
