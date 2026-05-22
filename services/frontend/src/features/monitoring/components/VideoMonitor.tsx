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
const FALLBACK_VIDEO_WIDTH = 1920;
const FALLBACK_VIDEO_HEIGHT = 1080;

export function VideoMonitor({ selectedCameraId, latestFrame }: VideoMonitorProps) {
  const [streamState, setStreamState] = useState({
    streamUrl: '',
    isLoaded: false,
    isError: false,
  });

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

  // 현재 streamUrl과 일치하는 상태만 현재 영상 상태로 인정.
  const isCurrentStreamState = streamState.streamUrl === streamUrl;
  const isStreamLoaded = isCurrentStreamState ? streamState.isLoaded : false;
  const isStreamError = isCurrentStreamState ? streamState.isError : false;

  // 현재 선택 카메라 프레임만 해상도와 overlay 기준으로 사용.
  const selectedFrame = !latestFrame?.camera_id || latestFrame.camera_id === selectedCameraId
    ? latestFrame
    : null;

  const videoWidth = selectedFrame?.frame_size?.w ?? FALLBACK_VIDEO_WIDTH;
  const videoHeight = selectedFrame?.frame_size?.h ?? FALLBACK_VIDEO_HEIGHT;

  // backend 현재 응답은 location을 사용하고, 기존 프론트 확장 후보는 location_name을 사용.
  const cameraTitle =
    selectedCamera?.location
    ?? selectedCamera?.location_name
    ?? selectedCamera?.name
    ?? selectedCameraId.toUpperCase();

  // 등록 상태와 실제 <img> 로딩 결과를 함께 보고 화면 상태 결정.
  const videoStatus = selectedCamera?.status === 'offline' || isStreamError
    ? 'offline'
    : isStreamLoaded
      ? 'live'
      : 'loading';

  const liveLabel = videoStatus === 'live'
    ? 'LIVE'
    : videoStatus === 'loading'
      ? 'CONNECTING'
      : 'OFFLINE';

  return (
    <main className="main-video-stream">
      <div className="video-header">
        <div className="video-title">
          <span>{cameraTitle}</span>
          <span className={videoStatus === 'live' ? 'live-badge' : 'live-badge offline-live-badge'}>
            ● {liveLabel}
          </span>
        </div>

        <span className="video-specs">
          {videoWidth} x {videoHeight}&nbsp;&nbsp;|&nbsp;&nbsp;H.264
        </span>
      </div>

      <div className="video-screen-area">
        <div className="video-placeholder-bg" />

        <div
          className="video-render-layer"
          style={{ aspectRatio: `${videoWidth} / ${videoHeight}` }}
        >
          <img
            key={streamUrl}
            className={`video-stream-image ${isStreamLoaded ? 'loaded' : ''}`}
            src={streamUrl}
            alt={`${cameraTitle} CCTV 영상`}
            onLoad={() => {
              // 현재 스트림 기준 로딩 성공 상태 저장.
              setStreamState({
                streamUrl,
                isLoaded: true,
                isError: false,
              });
            }}
            onError={() => {
              // 현재 스트림 기준 연결 실패 상태 저장.
              setStreamState({
                streamUrl,
                isLoaded: false,
                isError: true,
              });
            }}
          />

          <div className="video-dim-layer" />

          <DetectionOverlay selectedCameraId={selectedCameraId} latestFrame={selectedFrame} />
        </div>

        {videoStatus === 'loading' && (
          <div className="video-status-message">
            영상 연결 중입니다.
          </div>
        )}

        {videoStatus === 'offline' && (
          <div className="video-status-message video-status-error">
            영상이 없거나 카메라에 연결할 수 없습니다.
          </div>
        )}
      </div>
    </main>
  );
}