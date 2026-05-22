// GET /events 페이지네이션 훅.
// 알림 이력 리스트 컴포넌트에서 사용.

import type { EventsResponse } from '../types/api'
import { usePollingFetch } from './useFetch'

export function useEvents(limit = 20, offset = 0, intervalMs = 10_000) {
  return usePollingFetch<EventsResponse>(
    `/api/events?limit=${limit}&offset=${offset}`,
    intervalMs,
  )
}
