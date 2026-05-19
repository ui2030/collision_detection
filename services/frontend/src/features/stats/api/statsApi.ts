// 대시보드 통계 REST API 호출을 담당하는 모듈
import { getJson } from '../../../shared/api/httpClient';
import type {
  RiskHistoryResponse,
  StatsDetectionCountsResponse,
  StatsSummaryResponse,
} from '../types/stats';

export function getStatsSummary() {
  // 우측 오늘 알림 수와 단계별 알림 건수 조회
  return getJson<StatsSummaryResponse>('/api/stats/summary');
}

export function getDetectionCounts(hours = 24, intervalMinutes = 30) {
  // 시간대별 위험 추세에서 사용할 지정 간격 감지 건수 조회
  return getJson<StatsDetectionCountsResponse>('/api/stats/detection-counts', {
    query: { hours, interval_minutes: intervalMinutes },
  });
}

export function getRiskHistory(minutes = 1440) {
  // 위험 점수 시계열 조회
  return getJson<RiskHistoryResponse>('/api/stats/risk-history', {
    query: { minutes },
  });
}
