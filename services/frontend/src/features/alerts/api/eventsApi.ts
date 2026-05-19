// 이벤트 목록 REST API 호출을 담당하는 모듈
import { getJson } from '../../../shared/api/httpClient';
import type { RiskLevel } from '../../stats/types/stats';
import type { EventsResponse } from '../types/event';

export interface GetEventsParams {
  limit?: number;
  offset?: number;
  level?: RiskLevel;
}

export function getEvents(params: GetEventsParams = {}) {
  // 기본값은 최근 이벤트 20개 조회
  const { limit = 20, offset = 0, level } = params;

  return getJson<EventsResponse>('/api/events', {
    // level이 undefined면 httpClient에서 query에 넣지 않음
    query: { limit, offset, level },
  });
}
