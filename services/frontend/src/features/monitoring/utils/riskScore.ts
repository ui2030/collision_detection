// 실시간 탐지 프레임에서 대시보드 위험 점수와 최고 위험 객체 표시값을 계산하는 유틸리티
import type { EpisodeItem } from '../../stats/types/stats';
import type { CollisionAlert, DetectionFrame, Track } from '../types/detection';

const GAUGE_LENGTH = 251.2;

export interface RealtimeRiskViewModel {
  score: number;
  statusLabel: '낮음' | '보통' | '높음';
  gaugeOffset: number;
}

export interface TopRiskObjectViewModel {
  name: string;
  location: string;
  time: string;
  score: number;
}

function normalizeRiskScore(risk: number) {
  // 0~1 risk와 0~100 risk가 섞여 들어와도 화면은 0~100 기준으로 고정.
  const normalized = risk <= 1 ? risk * 100 : risk;

  return Math.max(0, Math.min(100, Math.round(normalized)));
}

function getHighestAlert(alerts: CollisionAlert[]) {
  // 현재 프레임의 충돌 알림 중 가장 위험도가 높은 알림 선택.
  return alerts.reduce<CollisionAlert | null>((highest, alert) => {
    if (!highest) {
      return alert;
    }

    return alert.risk > highest.risk ? alert : highest;
  }, null);
}

function isForkliftTrack(track: Track) {
  // forklift, truck 표기 차이 흡수.
  const className = track.class_name.toLowerCase();

  return className.includes('forklift') || className.includes('truck');
}

function getTrackRisk(track: Track) {
  // 객체별 risk가 없으면 0점 처리.
  return normalizeRiskScore(track.risk ?? 0);
}

function getHighestRiskTrack(frame: DetectionFrame | null) {
  if (!frame) {
    return null;
  }

  // 지게차가 있으면 지게차를 우선 최고 위험 객체 후보로 사용.
  const forkliftTracks = frame.tracks.filter(isForkliftTrack);
  const targetTracks = forkliftTracks.length > 0 ? forkliftTracks : frame.tracks;

  return targetTracks.reduce<Track | null>((highest, track) => {
    if (!highest) {
      return track;
    }

    return getTrackRisk(track) > getTrackRisk(highest) ? track : highest;
  }, null);
}

function getTopRiskNameFromEpisode(episode: EpisodeItem) {
  const trackIds = episode.track_ids ?? [];
  const trackClasses = episode.track_classes ?? [];

  // episode 안에 지게차 class가 있으면 해당 track_id를 우선 표시.
  const forkliftIndex = trackClasses.findIndex((className) => {
    const lowerClassName = className.toLowerCase();

    return lowerClassName.includes('forklift') || lowerClassName.includes('truck');
  });

  const forkliftTrackId = forkliftIndex >= 0 ? trackIds[forkliftIndex] : trackIds[0];

  if (!forkliftTrackId) {
    return '최고 위험 객체';
  }

  return `지게차 #${forkliftTrackId}`;
}

export function getRealtimeRiskViewModel(frame: DetectionFrame | null): RealtimeRiskViewModel {
  const highestAlert = frame ? getHighestAlert(frame.alerts) : null;
  const score = normalizeRiskScore(highestAlert?.risk ?? 0);

  // 게이지 strokeDashoffset 계산.
  const gaugeOffset = GAUGE_LENGTH * (1 - score / 100);

  if (score >= 70) {
    return {
      score,
      statusLabel: '높음',
      gaugeOffset,
    };
  }

  if (score >= 40) {
    return {
      score,
      statusLabel: '보통',
      gaugeOffset,
    };
  }

  return {
    score,
    statusLabel: '낮음',
    gaugeOffset,
  };
}

export function getTopRiskObjectViewModel(
  frame: DetectionFrame | null,
  locationName: string,
  topRiskEpisode?: EpisodeItem | null,
): TopRiskObjectViewModel {
  if (topRiskEpisode) {
    return {
      name: getTopRiskNameFromEpisode(topRiskEpisode),
      location: locationName,
      time: new Date(topRiskEpisode.started_at).toLocaleTimeString('ko-KR', { hour12: false }),
      score: normalizeRiskScore(topRiskEpisode.max_risk),
    };
  }

  const highestTrack = getHighestRiskTrack(frame);
  const highestAlert = frame ? getHighestAlert(frame.alerts) : null;

  if (!highestTrack) {
    return {
      name: '감지 객체 없음',
      location: locationName,
      time: '-',
      score: 0,
    };
  }

  const score = normalizeRiskScore(highestTrack.risk ?? highestAlert?.risk ?? 0);
  const isForklift = isForkliftTrack(highestTrack);

  return {
    name: isForklift
      ? highestTrack.asset_id
        ? `지게차 ${highestTrack.asset_id}`
        : `지게차 #${highestTrack.track_id}`
      : highestTrack.class_name,
    location: locationName,
    time: frame ? new Date(frame.timestamp).toLocaleTimeString('ko-KR', { hour12: false }) : '-',
    score,
  };
}

export function isSelectedCameraFrame(frame: DetectionFrame | null, selectedCameraId: string) {
  // camera_id가 없는 개발 단계 프레임은 단일 카메라 데이터로 보고 표시.
  return !frame?.camera_id || frame.camera_id === selectedCameraId;
}