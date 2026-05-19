// 최근 알림 원본 조회와 화면용 알림 데이터 변환을 함께 제공하는 React 훅
import { useCallback, useMemo } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getEventEpisodes } from '../api/eventsApi';
import { useCameras } from '../../cameras/hooks/useCameras';
import type { EpisodeItem, EpisodesResponse, RecentAlertItemData } from '../types/event';
import { toRecentAlertItemsFromEpisodes } from '../utils/alertViewModel';

export interface UseRecentAlertsReturn {
  // API 원본 응답이며 전체 알림 팝업이나 pagination 구현 시 사용
  data: EpisodesResponse | null;

  // API 원본 사건 배열이며 상세 팝업이나 디버깅 시 사용
  events: EpisodeItem[];

  // 화면에 바로 표시할 수 있게 변환된 최근 알림 배열
  alertItems: RecentAlertItemData[];

  // 최초 조회 또는 재조회 중임을 표시
  loading: boolean;

  // API 요청 실패 메시지
  error: string | null;
}

export function useRecentAlerts(limit = 8, intervalMs = 10_000): UseRecentAlertsReturn {
  const camerasQuery = useCameras();

  const queryFn = useCallback(async () => {
    return getEventEpisodes({
      limit,
      offset: 0,
      since_hours: 24,
    });
  }, [limit]);

  const query = usePollingQuery(queryFn, { intervalMs });

  const events = query.data?.items ?? [];
  const cameras = camerasQuery.data?.cameras ?? [];

  const alertItems = useMemo(
    () => toRecentAlertItemsFromEpisodes(events, cameras),
    [events, cameras],
  );

  return {
    data: query.data,
    events,
    alertItems,
    loading: query.loading || camerasQuery.loading,
    error: query.error ?? camerasQuery.error,
  };
}
