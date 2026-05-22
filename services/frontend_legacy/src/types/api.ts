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
// 자세한 spec / 화면 매핑 가이드: docs/api-contract/recent-alerts-episode-api.md
export interface EpisodeItem {
  episode_id: string              // 사건 UUID — 같은 사건의 모든 frame row 가 공유
  cam_id: string | null           // 카메라 ("cam-01"). null = 옛 데이터 (단일 카메라 시절)
  started_at: string              // ISO 8601 UTC. 사건 첫 frame 시각
  ended_at: string                // ISO 8601 UTC. 사건 마지막 frame 시각
  max_risk: number                // 0.0 ~ 1.0. 사건 동안 가장 큰 위험도
  level: RiskLevel                // max_risk 에서 파생: "주의" | "경고" | "위험"
  // 사건의 두 트랙 ID (예: [10, 20]). 사건 첫 row 의 track_ids.
  // "최고 위험 객체" 카드의 "지게차 #7" 같은 표시에 사용 (#7 = track_ids[0]).
  // ⚠ track_id 는 *세션 식별자* — 영구 ID 아님 (재검출 시 새 번호 부여).
  // 영구 운영번호 (asset_id "FK-007") 가 필요하면 자산관리 시스템 도입 후.
  // null = tracks_snapshot 이 비어있는 비정상 케이스 (드뭄).
  track_ids: number[] | null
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

// GET /stats/summary 응답 — 대시보드 KPI 카드 통합.
//
// 모든 수치는 *사건(episode) 단위*. 같은 사고 (30 fps × 5초 = 150 row) 가
// 1 사건으로 카운트. episode_id NULL row (단발성 alert) 는 통계에서 제외.
//
// 자세한 카드별 화면 매핑: docs/api-contract/today-kpi-cards.md
export interface StatsSummaryResponse {
  // 오늘 자정 UTC 이후 발생한 사건 수 (= 고유 episode_id 수).
  today_total: number
  // 사건의 max_risk 기준 단계별 분류 — *한 사건 = 한 단계에만* 카운트.
  // 예: risk 0.5 → 0.9 변화한 사건은 max=0.9 라 "위험" 1건에만 들어감.
  by_level: LevelCounts
  // 가장 최근 *사건* 의 max_risk. DB 비어있으면 null.
  latest_risk: number | null
  // 오늘의 *최고 위험* 사건 1개 — "최고 위험 객체" 카드용. DB 비어있으면 null.
  top_risk_episode: EpisodeItem | null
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

// ── GET /stats/risk-trend ────────────────────────────────────────────────────
//
// "시간대별 위험 추세" 차트용 — *사건(episode) 단위* 집계.
// 같은 사고가 30 fps × 5초 = ~150 row 라도 *1 사건* 으로 카운트.
//
// 두 라인:
//   위험 점수 = max_risk × 100 (좌측 y축 0~100)
//   위험 감지 건수 = episode_count (우측 y축)
//
// 자세한 spec: docs/frontend/risk-trend-chart.md
export interface RiskTrendBucket {
  start_at: string         // ISO 8601 UTC. bucket 시작 시각 (분 단위로 floor)
  max_risk: number         // 0.0 ~ 1.0. 이 bucket 안 사건들의 최대 max_risk
  episode_count: number    // 이 bucket 안에 *시작한* 사건 수
}

export interface RiskTrendResponse {
  buckets: RiskTrendBucket[]   // 빈 bucket 은 응답에 없음 — frontend 가 0 채움
  hours: number                 // 조회 범위
  bucket_minutes: number        // bucket 크기 (분)
}

// ── GET /cameras ─────────────────────────────────────────────────────────────

export interface CameraInfo {
  id: string                  // 카메라 식별자 ("cam-01")
  name: string                // UI 헤더용 짧은 이름 ("CAM 01")
  // 카메라 설치 위치 라벨 ("1층 자재창고 입구"). 알림 위치 표시 등에 사용.
  // null = 옛 데이터 또는 미설정 — frontend 가 cam_id 자체 표시 fallback.
  location: string | null
  // frontend 가 바로 표시 가능한 MJPEG 경로 ("/stream/cam-01.mjpg").
  // RTSP URL 아님 — 브라우저는 RTSP 직접 못 봐서 backend 가 MJPEG endpoint 로 변환.
  stream_url: string
  // 백엔드 측 등록 상태 ("online"/"offline"). 실제 영상 가용성은 frontend 가
  // <img onError> 또는 WS 메시지 부재로 별도 감지해서 "오프라인" 표시.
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
