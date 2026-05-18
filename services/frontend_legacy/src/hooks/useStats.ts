// 통계 관련 REST API 훅 모음.
// GET /stats/summary / /stats/hourly / /stats/risk-type / /stats/risk-history

import type {
  RiskHistoryResponse,
  RiskTypeResponse,
  StatsHourlyResponse,
  StatsSummaryResponse,
} from '../types/api'
import { usePollingFetch } from './useFetch'

// KPI 카드용: 오늘 총 건수, 단계별 건수, 최근 위험도.
export function useStatsSummary(intervalMs = 10_000) {
  return usePollingFetch<StatsSummaryResponse>('/api/stats/summary', intervalMs)
}

// 시간대별 막대 차트용: 최근 hours 시간 동안의 1시간 단위 집계.
export function useStatsHourly(hours = 24, intervalMs = 30_000) {
  return usePollingFetch<StatsHourlyResponse>(`/api/stats/hourly?hours=${hours}`, intervalMs)
}

// 위험 유형 파이 차트용: reason 별 건수.
export function useRiskType(hours = 24, intervalMs = 30_000) {
  return usePollingFetch<RiskTypeResponse>(`/api/stats/risk-type?hours=${hours}`, intervalMs)
}

// 위험도 추세 라인 차트용: 최근 minutes 분간의 이벤트별 risk 값 시계열.
export function useRiskHistory(minutes = 60, intervalMs = 15_000) {
  return usePollingFetch<RiskHistoryResponse>(`/api/stats/risk-history?minutes=${minutes}`, intervalMs)
}
