// 이벤트 API 응답을 최근 알림 표시 데이터로 변환하는 유틸리티
import { formatTime } from '../../../shared/utils/date';
import type { EventItem, RecentAlertItemData } from '../types/event';

const REASON_LABELS: Record<string, string> = {
  fast_approach: '빠른 접근 감지',
  collision_path: '충돌 예상 경로 감지',
  sudden_stop: '급정지 위험 감지',
  collision: '충돌 위험 감지',
};

function getLevelType(level: EventItem['level']) {
  // CSS 클래스는 기존 정적 레이아웃의 caution/warning/danger 명칭과 맞춤
  if (level === '위험') {
    return 'danger';
  }

  if (level === '경고') {
    return 'warning';
  }

  return 'caution';
}

function getAlertMessage(event: EventItem) {
  // backend reason이 정의된 값이면 한국어 문구로 변환
  if (event.reason && REASON_LABELS[event.reason]) {
    return REASON_LABELS[event.reason];
  }

  // ttc가 있으면 관제자가 바로 이해할 수 있도록 초 단위 포함
  if (event.ttc_seconds !== null && event.ttc_seconds !== undefined) {
    return `충돌 예상 ${event.ttc_seconds.toFixed(1)}초 전 위험 감지`;
  }

  return '지게차-사람 근접 위험 감지';
}

export function toRecentAlertItem(event: EventItem): RecentAlertItemData {
  return {
    id: event.id,
    level: event.level,
    levelType: getLevelType(event.level),
    // 현재 EventItem에는 camera_id가 없을 수 있어 기본 문구로 보완
    camera: event.camera_id ? event.camera_id.toUpperCase() : 'CAM --',
    location: event.location_name ?? '위치 정보 없음',
    message: getAlertMessage(event),
    time: formatTime(event.created_at),
  };
}

export function toRecentAlertItems(events: EventItem[]) {
  // 최근 알림 화면의 임시 alertItems를 대체할 배열 생성
  return events.map(toRecentAlertItem);
}
