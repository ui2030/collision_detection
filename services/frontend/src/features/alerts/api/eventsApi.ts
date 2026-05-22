// 이벤트 목록 REST API 호출을 담당하는 모듈
import { getJson } from '../../../shared/api/httpClient';
import type { RiskLevel } from '../../stats/types/stats';
import type { EpisodesResponse, EventsResponse } from '../types/event';

export interface GetEventsParams {
  limit?: number;
  offset?: number;
  level?: RiskLevel;
}

export interface GetEpisodesParams {
  limit?: number;
  offset?: number;
  since_hours?: number;
  cam_id?: string;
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

export function getEventEpisodes(params: GetEpisodesParams = {}) {
  // 최근 알림은 frame row가 아니라 episode 단위로 조회.
  const { limit = 20, offset = 0, since_hours = 24, cam_id, level } = params;

  return getJson<EpisodesResponse>('/api/events/episodes', {
    query: { limit, offset, since_hours, cam_id, level },
  });
}

export async function getAllEventEpisodes(
  params: Omit<GetEpisodesParams, 'limit' | 'offset'> = {},
) {
  const limit = 100;
  let offset = 0;
  const items: EpisodesResponse['items'] = [];

  while (true) {
    const response = await getEventEpisodes({
      ...params,
      limit,
      offset,
    });

    items.push(...response.items);

    if (items.length >= response.total || response.items.length === 0) {
      return {
        ...response,
        items,
      };
    }

    offset += limit;
  }
}