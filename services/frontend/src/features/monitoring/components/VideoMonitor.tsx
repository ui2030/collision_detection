// 선택된 카메라의 CCTV 영상 영역을 기존 대시보드 디자인 그대로 표시하는 컴포넌트
import { useMemo, useState } from 'react';
import { DetectionOverlay } from './DetectionOverlay';
import { useCameras } from '../../cameras/hooks/useCameras';
import type { CameraInfo } from '../../cameras/types/camera';
import { getCameraStreamPath, getDisplayStreamUrl } from '../streams/videoStream';
import type { DetectionFrame } from '../types/detection';

interface VideoMonitorProps {
  selectedCameraId: string;
  latestFrame: DetectionFrame | null;
}

const EMPTY_CAMERAS: CameraInfo[] = [];

export function VideoMonitor({ selectedCameraId, latestFrame }: VideoMonitorProps) {
  const [isStreamLoaded, setIsStreamLoaded] = useState(false);
  const [isStreamError, setIsStreamError] = useState(false);

  const camerasQuery = useCameras();
  const cameras = camerasQuery.data?.cameras ?? EMPTY_CAMERAS;

  // 선택된 카메라가 실제 목록에 있을 때만 메인 화면 표시 기준으로 사용.
  const selectedCamera = useMemo(
    () => cameras.find((camera) => camera.id === selectedCameraId) ?? null,
    [cameras, selectedCameraId],
  );

  // 카메라 API가 늦거나 실패해도 선택 ID 기준 스트림은 유지.
  const streamUrl = selectedCamera
    ? getDisplayStreamUrl(selectedCamera)
    : getCameraStreamPath(selectedCameraId);

  // backend 현재 응답은 location을 사용하고, 기존 프론트 확장 후보는 location_name을 사용.
  const cameraTitle =
    selectedCamera?.location
    ?? selectedCamera?.location_name
    ?? selectedCamera?.name
    ?? selectedCameraId.toUpperCase();

  // 카메라 상태를 모르면 기존 화면 송출을 막지 않기 위해 LIVE로 표시.
  const isLive = selectedCamera ? selectedCamera.status === 'online' : true;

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

        {selectedCamera && (
          <DetectionOverlay selectedCameraId={selectedCameraId} latestFrame={latestFrame} />
        )}
      </div>
    </main>
  );
}