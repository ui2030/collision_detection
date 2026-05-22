// 이벤트 API 응답을 최근 알림 표시 데이터로 변환하는 유틸리티
import { formatTime } from '../../../shared/utils/date';
import type { CameraInfo } from '../../cameras/types/camera';
import type { EpisodeItem, EventItem, RecentAlertItemData } from '../types/event';

const REASON_LABELS: Record<string, string> = {
  fast_approach: '빠른 접근 감지',
  collision_path: '충돌 예상 경로 감지',
  sudden_stop: '급정지 위험 감지',
  collision: '충돌 위험 감지',
  imminent: '충돌 임박',
  approach: '접근 중',
  proximity: '근접 감지',
};

const CLASS_LABELS: Record<string, string> = {
  forklift: '지게차',
  truck: '지게차',
  person: '사람',
};

function getCameraDisplayInfo(cameraId: string | null, cameras: CameraInfo[] = []) {
  const camera = cameras.find((item) => item.id === cameraId);

  if (!camera) {
    return {
      camera: cameraId ? cameraId.toUpperCase() : 'CAM --',
      location: '위치 정보 없음',
    };
  }

  return {
    camera: camera.name,
    location: camera.location ?? camera.location_name ?? camera.name,
  };
}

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

function getEpisodeMessage(episode: EpisodeItem) {
  const classes = episode.track_classes ?? [];

  if (classes.length >= 2) {
    const firstClass = CLASS_LABELS[classes[0]] ?? classes[0];
    const secondClass = CLASS_LABELS[classes[1]] ?? classes[1];
    const reason = episode.reason
      ? REASON_LABELS[episode.reason] ?? episode.reason
      : '근접 위험 감지';

    return `${firstClass}-${secondClass} ${reason}`;
  }

  if (episode.reason && REASON_LABELS[episode.reason]) {
    return REASON_LABELS[episode.reason];
  }

  return '지게차-사람 근접 위험 감지';
}

function getEventCameraId(event: EventItem) {
  // backend의 cam_id와 frontend 확장 후보 camera_id를 모두 허용.
  return event.camera_id ?? event.cam_id ?? null;
}

function normalizeRiskScore(risk: number) {
  // 0~1 risk와 0~100 risk가 섞여도 화면은 0~100으로 고정.
  const score = risk <= 1 ? risk * 100 : risk;

  return Math.max(0, Math.min(100, Math.round(score)));
}

export function toRecentAlertItem(event: EventItem): RecentAlertItemData {
  const cameraId = getEventCameraId(event);
  const message = getAlertMessage(event);

  return {
    id: event.id,
    displayId: `AL-${String(event.id).padStart(4, '0')}`,
    level: event.level,
    levelType: getLevelType(event.level),
    camera: cameraId ? cameraId.toUpperCase() : 'CAM --',
    location: event.location_name ?? '위치 정보 없음',
    message,
    reason: message,
    riskScore: normalizeRiskScore(event.risk),
    time: formatTime(event.created_at),
  };
}

export function toRecentAlertItems(events: EventItem[]) {
  // frame row 기반 이벤트를 최근 알림 화면용 데이터로 변환.
  return events.map(toRecentAlertItem);
}

export function toRecentAlertItemFromEpisode(
  episode: EpisodeItem,
  cameras: CameraInfo[] = [],
): RecentAlertItemData {
  const message = getEpisodeMessage(episode);
  const cameraInfo = getCameraDisplayInfo(episode.cam_id, cameras);

  return {
    id: episode.episode_id,
    displayId: `EP-${episode.episode_id.slice(0, 8)}`,
    level: episode.level,
    levelType: getLevelType(episode.level),
    camera: cameraInfo.camera,
    location: cameraInfo.location,
    message,
    reason: message,
    riskScore: normalizeRiskScore(episode.max_risk),
    time: formatTime(episode.started_at),
  };
}

export function toRecentAlertItemsFromEpisodes(
  episodes: EpisodeItem[],
  cameras: CameraInfo[] = [],
) {
  // 최근 알림 화면은 episode 단위로 표시.
  return episodes.map((episode) => toRecentAlertItemFromEpisode(episode, cameras));
}