// 실시간 탐지 프레임의 bbox와 충돌 위험 표시를 렌더링하는 컴포넌트
import type { CSSProperties } from 'react';
import { MdForklift } from 'react-icons/md';
import { FaWalking } from 'react-icons/fa';
import { PiSirenDuotone } from 'react-icons/pi';
import { useDetectionStream } from '../hooks/useDetectionStream';
import type { CollisionAlert, DetectionFrame, Track } from '../types/detection';

interface DetectionOverlayProps {
  selectedCameraId: string;
}

function isSelectedCameraFrame(frame: DetectionFrame | null, selectedCameraId: string) {
  // camera_id가 아직 없는 개발 단계 프레임은 단일 카메라 데이터로 보고 표시.
  return !frame?.camera_id || frame.camera_id === selectedCameraId;
}

function isForkliftTrack(track: Track) {
  // class_name 표기 차이를 흡수.
  const className = track.class_name.toLowerCase();

  return className.includes('forklift') || className.includes('truck');
}

function isPersonTrack(track: Track) {
  // person, worker 표기 차이를 흡수.
  const className = track.class_name.toLowerCase();

  return className.includes('person') || className.includes('worker');
}

function getTrackClassName(track: Track) {
  if (isForkliftTrack(track)) {
    return 'bbox bbox-forklift';
  }

  if (isPersonTrack(track)) {
    return 'bbox bbox-person';
  }

  return 'bbox';
}

function getTrackLabel(track: Track) {
  if (isForkliftTrack(track)) {
    // asset_id가 생기면 실제 지게차 번호를 우선 표시.
    return track.asset_id ? `지게차 ${track.asset_id}` : `지게차 #${track.track_id}`;
  }

  if (isPersonTrack(track)) {
    return '사람';
  }

  return track.class_name;
}

function getTrackIcon(track: Track) {
  if (isForkliftTrack(track)) {
    return <MdForklift size={16} />;
  }

  if (isPersonTrack(track)) {
    return <FaWalking size={15} />;
  }

  return null;
}

function getBboxStyle(track: Track, frame: DetectionFrame): CSSProperties {
  const frameWidth = frame.frame_size?.w ?? 1920;
  const frameHeight = frame.frame_size?.h ?? 1080;

  // 원본 영상 좌표를 화면 비율 좌표로 변환.
  return {
    left: `${(track.bbox.x / frameWidth) * 100}%`,
    top: `${(track.bbox.y / frameHeight) * 100}%`,
    width: `${(track.bbox.width / frameWidth) * 100}%`,
    height: `${(track.bbox.height / frameHeight) * 100}%`,
  };
}

function getMainAlert(alerts: CollisionAlert[]) {
  // 위험도가 가장 높은 충돌 알림 하나만 배너 기준으로 사용.
  return alerts.reduce<CollisionAlert | null>((highest, alert) => {
    if (!highest) {
      return alert;
    }

    return alert.risk > highest.risk ? alert : highest;
  }, null);
}

export function DetectionOverlay({ selectedCameraId }: DetectionOverlayProps) {
  const detectionStream = useDetectionStream();
  const latestFrame = detectionStream.latestFrame;

  if (!isSelectedCameraFrame(latestFrame, selectedCameraId)) {
    return null;
  }

  if (!latestFrame) {
    return null;
  }

  const mainAlert = getMainAlert(latestFrame.alerts);

  return (
    <>
      {latestFrame.tracks.map((track) => (
        <div
          key={track.track_id}
          className={getTrackClassName(track)}
          style={getBboxStyle(track, latestFrame)}
        >
          <span className="bbox-label">
            {getTrackIcon(track)} {getTrackLabel(track)}
          </span>
        </div>
      ))}

      {mainAlert && <div className="danger-zone-beam" />}

      {mainAlert && (
        <div className="alert-overlay-banner">
          <div className="alert-icon">
            <PiSirenDuotone size={24} color="#fff8d2" />
          </div>
          충돌 위험 감지
        </div>
      )}
    </>
  );
}