// 대시보드 통계 REST API 호출을 담당하는 모듈
import { getJson } from '../../../shared/api/httpClient';
import type {
  RiskHistoryResponse,
  StatsHourlyResponse,
  StatsSummaryResponse,
} from '../types/stats';

export function getStatsSummary() {
  // 우측 오늘 알림 수와 단계별 알림 건수 조회
  return getJson<StatsSummaryResponse>('/api/stats/summary');
}

export function getStatsHourly(hours = 24) {
  // 시간대별 감지 건수 조회
  return getJson<StatsHourlyResponse>('/api/stats/hourly', {
    query: { hours },
  });
}

export function getRiskHistory(minutes = 1440) {
  // 위험 점수 시계열 조회
  return getJson<RiskHistoryResponse>('/api/stats/risk-history', {
    query: { minutes },
  });
}
