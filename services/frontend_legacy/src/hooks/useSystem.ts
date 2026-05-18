// 시스템·카메라·히트맵·구역 관련 REST API 훅 모음.
// GET /cameras / /system/status / /heatmap / /zones

import type {
  CamerasResponse,
  HeatmapResponse,
  SystemStatusResponse,
  ZonesResponse,
} from '../types/api'
import { usePollingFetch } from './useFetch'

// 카메라 상태 그리드용: 등록된 카메라 목록 + online/offline 상태.
export function useCameras(intervalMs = 30_000) {
  return usePollingFetch<CamerasResponse>('/api/cameras', intervalMs)
}

// 시스템 상태 카드용: 업타임, 카메라 수.
export function useSystemStatus(intervalMs = 15_000) {
  return usePollingFetch<SystemStatusResponse>('/api/system/status', intervalMs)
}

// 위험 구역 히트맵용: predicted_point 집계 좌표 + weight.
export function useHeatmap(intervalMs = 30_000) {
  return usePollingFetch<HeatmapResponse>('/api/heatmap', intervalMs)
}

// 구역별 현황 테이블용: 최근 minutes 분간 구역별 위험 단계 + 건수.
export function useZones(minutes = 30, intervalMs = 15_000) {
  return usePollingFetch<ZonesResponse>(`/api/zones?minutes=${minutes}`, intervalMs)
}
