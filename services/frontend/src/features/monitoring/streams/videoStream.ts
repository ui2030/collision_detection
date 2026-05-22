// 카메라 ID를 브라우저 표시용 MJPEG 스트림 경로로 변환하는 모듈
import type { CameraInfo } from '../../cameras/types/camera';

export function getCameraStreamPath(cameraId: string) {
  // inference CAMERA_SLOTS 키와 같은 cam-01 형식을 그대로 사용.
  return `/stream/${cameraId}.mjpg`;
}

export function getDisplayStreamUrl(camera: Pick<CameraInfo, 'id' | 'stream_url'>) {
  // backend가 이미 브라우저 표시용 경로를 주면 그대로 사용.
  if (camera.stream_url.startsWith('/stream')) {
    return camera.stream_url;
  }

  // backend의 stream_url이 RTSP 원본 주소일 경우 프론트 표시용 내부 프록시 경로 생성.
  return getCameraStreamPath(camera.id);
}
