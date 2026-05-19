// 실 사고 건수 카드와 사고 이력 모달에서 사용하는 타입 정의

export type IncidentSeverity = 'minor' | 'major' | 'critical';

export interface IncidentItem {
  // 더미데이터와 향후 실제 API에서 공통으로 사용할 사고 ID
  id: string;

  // 실제 사고가 발생한 시각
  occurredAt: string;

  // 사고가 발생한 카메라 ID
  cameraId: string;

  // 사고가 발생한 위치명
  locationName: string;

  // 사고에 관련된 지게차 표시 번호
  forkliftLabel: string;

  // 사고 상황 요약
  description: string;

  // 사고 심각도
  severity: IncidentSeverity;

  // 향후 실제 사고 영상 또는 스냅샷 연결 시 사용할 선택 필드
  evidenceUrl?: string;
}

export interface IncidentSummary {
  // 오늘 실제 사고 건수
  todayTotal: number;

  // 사고 이력 모달에 표시할 목록
  items: IncidentItem[];
}
