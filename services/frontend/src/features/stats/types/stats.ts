// 통계 카드와 위험 추세 그래프에서 사용하는 타입 정의

// threshold 기반 알림 단계이며 실 사고 단계와는 분리
export type RiskLevel = '주의' | '경고' | '위험';

export interface LevelCounts {
  // 오늘 알림 수 카드에서 단계별 건수로 표시
  주의: number;
  경고: number;
  위험: number;
}

export interface EpisodeItem {
  // 사건 고유 ID
  episode_id: string;

  // 사건이 발생한 카메라 ID
  cam_id: string | null;

  // 사건 시작 시각
  started_at: string;

  // 사건 종료 시각
  ended_at: string;

  // 해당 사건의 최고 위험 점수
  max_risk: number;

  // 최고 위험 점수 기준 위험 단계
  level: RiskLevel;

  // 사건 관련 객체 track_id 목록
  track_ids: number[] | null;

  // 사건 관련 객체 class 목록
  track_classes: string[] | null;

  // 사건 원인 코드
  reason: string | null;

  // 이 episode에 포함된 DB row 수
  frame_count: number;
}

export interface StatsSummaryResponse {
  // 오늘 발생한 threshold 알림 총합
  today_total: number;

  // 오늘 발생한 threshold 알림의 단계별 건수
  by_level: LevelCounts;

  // backend가 제공하는 최신 위험도 값이며 없을 수 있음
  latest_risk: number | null;

  // 오늘 기준 가장 위험 점수가 높았던 사건
  top_risk_episode: EpisodeItem | null;
}

export interface RiskHistoryPoint {
  // 위험 점수가 기록된 시각
  timestamp: string;

  // backend 기준 0~1 위험 점수
  risk: number;
}

export interface RiskHistoryResponse {
  // 위험 점수 시계열 데이터
  points: RiskHistoryPoint[];

  // 요청한 조회 분 단위 범위
  minutes: number;
}

export interface RiskTrendPoint {
  // 그래프 tooltip에 표시할 30분 단위 시각
  time: string;

  // 데이터 병합 기준 bucket 시작 시각
  bucketStart: string;

  // 30분 bucket의 주의 episode 수
  cautionCount: number;

  // 30분 bucket의 경고 episode 수
  warningCount: number;

  // 30분 bucket의 위험 episode 수
  dangerCount: number;

  // 정각 bucket만 그래프 점 표시
  showDot: boolean;
}
