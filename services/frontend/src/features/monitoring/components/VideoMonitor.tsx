// 선택된 카메라의 CCTV 영상 영역을 기존 대시보드 디자인 그대로 표시하는 컴포넌트
import { useMemo, useState } from 'react';
import { MdForklift } from 'react-icons/md';
import { FaWalking } from 'react-icons/fa';
import { PiSirenDuotone } from 'react-icons/pi';
import { useCameras } from '../../cameras/hooks/useCameras';
import { getDisplayStreamUrl, getCameraStreamPath } from '../streams/videoStream';

interface VideoMonitorProps {
  selectedCameraId: string;
}

export function VideoMonitor({ selectedCameraId }: VideoMonitorProps) {
  const [isStreamLoaded, setIsStreamLoaded] = useState(false);
  const [isStreamError, setIsStreamError] = useState(false);

  const camerasQuery = useCameras();
  const cameras = camerasQuery.data?.cameras ?? [];

  // 선택된 카메라가 목록에 없으면 첫 번째 카메라를 표시 기준으로 사용.
  const selectedCamera = useMemo(
    () => cameras.find((camera) => camera.id === selectedCameraId) ?? cameras[0] ?? null,
    [cameras, selectedCameraId],
  );

  // backend stream_url이 있으면 우선 사용하고, 없으면 기존 /stream/{id}.mjpg 규칙 사용.
  const streamUrl = selectedCamera
    ? getDisplayStreamUrl(selectedCamera)
    : getCameraStreamPath(selectedCameraId);

  // 카메라 이름이 없을 때 기존 화면 제목 유지.
  const cameraTitle = selectedCamera?.location_name ?? selectedCamera?.name ?? '1F 입구-북측';

  // 오프라인 카메라는 LIVE 대신 OFFLINE 표시.
  const isLive = selectedCamera?.status !== 'offline';

  return (
    <main className="main-video-stream">
      <div className="video-header">
        <div className="video-title">
          <span>{cameraTitle}</span>
          <span className={isLive ? 'live-badge' : 'live-badge offline-live-badge'}>
            ● {isLive ? 'LIVE' : 'OFFLINE'}
          </span>
        </div>

        <span className="video-specs">1920 x 1080&nbsp;&nbsp;|&nbsp;&nbsp;H.264</span>
      </div>

      <div className="video-screen-area">
        <div className="video-placeholder-bg" />

        {/* 스트림 로드 성공 시 기존 배경 위에 실제 CCTV 영상을 덮어서 표시. */}
        {!isStreamError && (
          <img
            className={`video-stream-image ${isStreamLoaded ? 'loaded' : ''}`}
            src={streamUrl}
            alt={`${cameraTitle} CCTV 영상`}
            onLoad={() => setIsStreamLoaded(true)}
            onError={() => setIsStreamError(true)}
          />
        )}

        <div className="video-dim-layer" />

        <div className="bbox bbox-person">
          <span className="bbox-label">
            <FaWalking size={15} /> 사람
          </span>
        </div>

        <div className="bbox bbox-forklift">
          <span className="bbox-label">
            <MdForklift size={16} /> 지게차
          </span>
        </div>

        <div className="danger-zone-beam" />

        <div className="alert-overlay-banner">
          <div className="alert-icon">
            <PiSirenDuotone size={24} color="#fff8d2" />
          </div>
          충돌 위험 감지
        </div>
      </div>
    </main>
  );
}