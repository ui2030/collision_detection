// 실시간 탐지 프레임의 bbox와 충돌 위험 표시를 렌더링하는 컴포넌트
import type { CSSProperties } from 'react';
import { MdForklift } from 'react-icons/md';
import { FaWalking } from 'react-icons/fa';
import { PiSirenDuotone } from 'react-icons/pi';
import type { CollisionAlert, DetectionFrame, Track } from '../types/detection';

interface DetectionOverlayProps {
  selectedCameraId: string;
  latestFrame: DetectionFrame | null;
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

function getDirectionStyle(track: Track): CSSProperties | null {
  const direction = track.direction ?? track.velocity;

  if (!direction) {
    return null;
  }

  const { vx, vy } = direction;
  const speed = Math.hypot(vx, vy);

  // 정지에 가까운 객체는 이동 방향 표시 생략.
  if (speed < 0.01) {
    return null;
  }

  const angle = Math.atan2(vy, vx) * 180 / Math.PI;
  const length = Math.max(24, Math.min(76, 24 + speed * 8));

  return {
    width: `${length}px`,
    transform: `rotate(${angle}deg)`,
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

export function DetectionOverlay({ selectedCameraId, latestFrame }: DetectionOverlayProps) {
  if (!isSelectedCameraFrame(latestFrame, selectedCameraId)) {
    return null;
  }

  if (!latestFrame) {
    return null;
  }

  const mainAlert = getMainAlert(latestFrame.alerts);

  return (
    <>
      {latestFrame.tracks.map((track) => {
        const directionStyle = getDirectionStyle(track);

        return (
          <div
            key={track.track_id}
            className={getTrackClassName(track)}
            style={getBboxStyle(track, latestFrame)}
          >
            <span className="bbox-label">
              {getTrackIcon(track)} {getTrackLabel(track)}
            </span>

            {directionStyle && (
              <span className="bbox-direction-arrow" style={directionStyle} />
            )}
          </div>
        );
      })}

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