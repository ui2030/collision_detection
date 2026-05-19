// 최근 알림 원본 조회와 화면용 알림 데이터 변환을 함께 제공하는 React 훅
import { useCallback, useMemo } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getEvents } from '../api/eventsApi';
import type { EventItem, EventsResponse, RecentAlertItemData } from '../types/event';
import { toRecentAlertItems } from '../utils/alertViewModel';

function isThresholdAlert(event: EventItem) {
  // 실 사고는 incidents feature에서 따로 관리하므로 최근 알림에서 제외
  return !event.event_type || event.event_type === 'threshold_alert';
}

export interface UseRecentAlertsReturn {
  // API 원본 응답이며 전체 알림 팝업이나 pagination 구현 시 사용
  data: EventsResponse | null;

  // API 원본 이벤트 배열이며 상세 팝업이나 디버깅 시 사용
  events: EventItem[];

  // 화면에 바로 표시할 수 있게 변환된 최근 알림 배열
  alertItems: RecentAlertItemData[];

  // 최초 조회 또는 재조회 중임을 표시
  loading: boolean;

  // API 요청 실패 메시지
  error: string | null;
}

export function useRecentAlerts(limit = 8, intervalMs = 10_000): UseRecentAlertsReturn {
  const queryFn = useCallback(async () => {
    const response = await getEvents({ limit, offset: 0 });

    return {
      ...response,
      // threshold 알림만 최근 알림 UI에 전달
      items: response.items.filter(isThresholdAlert),
    };
  }, [limit]);

  const query = usePollingQuery(queryFn, { intervalMs });

  // data가 없을 때 화면 컴포넌트에서 null 체크를 반복하지 않도록 빈 배열 제공
  const events = query.data?.items ?? [];

  const alertItems = useMemo(
    () => toRecentAlertItems(events),
    [events],
  );

  return {
    data: query.data,
    events,
    alertItems,
    loading: query.loading,
    error: query.error,
  };
}
