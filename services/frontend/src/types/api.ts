// REST API 응답 타입 — services/backend/schemas.py 의 TypeScript 미러.
// Python Pydantic 모델과 1:1 대응. 한쪽 바꾸면 양쪽 함께 업데이트.
//
// Python datetime → 직렬화 시 ISO 8601 문자열 (예: "2026-05-13T14:00:00+00:00")
// Python float/int → TypeScript number
// Python str | None → TypeScript string | null

export type RiskLevel = '주의' | '경고' | '위험'
export type ZoneRiskLevel = '정상' | '주의' | '위험' | '긴급'
export type CameraStatus = 'online' | 'offline'

// ── GET /events ──────────────────────────────────────────────────────────────

export interface TrackSnapshot {
  track_id: number
  class_name: string | null
  bbox: { x: number; y: number; width: number; height: number } | null
  vx: number | null
  vy: number | null
}

export interface EventItem {
  id: number
  created_at: string      // ISO 8601 UTC
  frame_id: number
  // 어느 카메라에서 발생한 이벤트인지 ("cam-01", "cam-02" 등).
  // multi-camera 환경에서 카메라별 알림 필터링/표시에 사용.
  // null: 이 컬럼이 DB 에 추가되기 이전 (= 단일 카메라 시절) 의 옛 row.
  // backend(services/backend/schemas.py) + DB 컬럼 (services/backend/db.py) 과 동기화.
  cam_id: string | null
  track_ids: number[]
  risk: number            // 0.0 ~ 1.0
  level: RiskLevel
  reason: string | null
  ttc_seconds: number | null
  tracks_snapshot: TrackSnapshot[] | null
  ring_buffer: Record<string, unknown>[] | null
  episode_id: string | null  // 같은 충돌 에피소드의 모든 행이 동일한 UUID 공유
}

export interface EventsResponse {
  items: EventItem[]
  total: number
  limit: number
  offset: number
}

// "최근 알림" 패널용 — 사건(episode) 단위 집계.
//
// GET /api/events/episodes 의 한 항목. 같은 episode_id 의 frame row 들을
// backend 가 group by 해서 1줄로 반환합니다.
//
// EventItem (frame 단위) 과의 관계:
//   EventItem    = frame 1개 row (디버깅 / 학습용)
//   EpisodeItem  = 사건 전체를 1줄로 집계 (운영 화면용)
//
// 자세한 spec / 화면 매핑 가이드: docs/frontend/recent-alerts-episode-api.md
export interface EpisodeItem {
  episode_id: string              // 사건 UUID — 같은 사건의 모든 frame row 가 공유
  cam_id: string | null           // 카메라 ("cam-01"). null = 옛 데이터 (단일 카메라 시절)
  started_at: string              // ISO 8601 UTC. 사건 첫 frame 시각
  ended_at: string                // ISO 8601 UTC. 사건 마지막 frame 시각
  max_risk: number                // 0.0 ~ 1.0. 사건 동안 가장 큰 위험도
  level: RiskLevel                // max_risk 에서 파생: "주의" | "경고" | "위험"
  // 충돌 관련 두 객체 종류 (예: ["forklift", "person"]).
  // null = 사건 첫 row 의 tracks_snapshot 이 비어있는 케이스 (드뭄).
  track_classes: [string, string] | null
  reason: string | null           // 사건 첫 row 의 reason 영어 코드 ("imminent" 등)
  frame_count: number             // 이 episode 의 DB row 수 (참고용)
}

export interface EpisodesResponse {
  items: EpisodeItem[]
  total: number
  limit: number
  offset: number
}

// ── GET /stats/summary ───────────────────────────────────────────────────────

export interface LevelCounts {
  주의: number
  경고: number
  위험: number
}

export interface StatsSummaryResponse {
  today_total: number
  by_level: LevelCounts
  latest_risk: number | null
}

// ── GET /stats/hourly ────────────────────────────────────────────────────────

export interface HourlyBucket {
  hour: string            // ISO 8601 UTC
  count: number
}

export interface StatsHourlyResponse {
  buckets: HourlyBucket[]
  hours: number
}

// ── GET /stats/risk-type ─────────────────────────────────────────────────────

export interface RiskTypeResponse {
  접근: number
  교차: number
  추월: number
  충돌: number
  기타: number
  total: number
}

// ── GET /stats/risk-history ──────────────────────────────────────────────────

export interface RiskHistoryPoint {
  timestamp: string       // ISO 8601 UTC
  risk: number
}

export interface RiskHistoryResponse {
  points: RiskHistoryPoint[]
  minutes: number
}

// ── GET /cameras ─────────────────────────────────────────────────────────────

export interface CameraInfo {
  id: string
  name: string
  stream_url: string
  status: CameraStatus
}

export interface CamerasResponse {
  cameras: CameraInfo[]
  total: number
}

// ── GET /system/status ───────────────────────────────────────────────────────

export interface SystemStatusResponse {
  uptime_seconds: number
  camera_count: number
}

// ── GET /heatmap ─────────────────────────────────────────────────────────────

export interface HeatmapPoint {
  x: number
  y: number
  weight: number
}

export interface HeatmapResponse {
  points: HeatmapPoint[]
  total_events: number
}

// ── GET /zones ───────────────────────────────────────────────────────────────

export interface ZoneStatus {
  id: string
  name: string
  level: ZoneRiskLevel
  event_count: number
}

export interface ZonesResponse {
  zones: ZoneStatus[]
  total: number
}
