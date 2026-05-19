// 통계 카드와 위험 추세 그래프에서 사용하는 타입 정의

// threshold 기반 알림 단계이며 실 사고 단계와는 분리
export type RiskLevel = '주의' | '경고' | '위험';

export interface LevelCounts {
  // 오늘 알림 수 카드에서 단계별 건수로 표시
  주의: number;
  경고: number;
  위험: number;
}

export interface StatsSummaryResponse {
  // 오늘 발생한 threshold 알림 총합
  today_total: number;

  // 오늘 발생한 threshold 알림의 단계별 건수
  by_level: LevelCounts;

  // backend가 제공하는 최신 위험도 값이며 없을 수 있음
  latest_risk: number | null;
}

export interface DetectionCountBucket {
  // /stats/detection-counts 기준 지정 간격 bucket 시작 시각
  bucket_start: string;

  // 해당 bucket의 감지 건수
  count: number;
}

export interface StatsDetectionCountsResponse {
  // 30분 등 지정 간격 단위 감지 건수 목록
  buckets: DetectionCountBucket[];

  // 요청한 조회 시간 범위
  hours: number;

  // backend가 실제로 사용한 집계 간격
  interval_minutes: number;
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

  // 30분 bucket의 평균 위험 점수
  riskScoreAvg: number | null;

  // 30분 bucket의 감지 건수
  detectionCount: number;
}
