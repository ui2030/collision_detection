// 카메라 ID를 브라우저 표시용 MJPEG 스트림 경로로 변환하는 모듈
import type { CameraInfo } from '../../cameras/types/camera';

function getCameraNumericId(cameraId: string) {
  // cam-01, camera-02 같은 ID에서 마지막 숫자만 추출
  const matched = cameraId.match(/\d+$/);

  // 01을 1로 바꿔 inference의 /stream/1.mjpg 규칙과 맞춤
  return matched ? String(Number(matched[0])) : cameraId;
}

export function getCameraStreamPath(cameraId: string) {
  // inference는 현재 /stream/1.mjpg, /stream/2.mjpg 형태를 사용
  return `/stream/${getCameraNumericId(cameraId)}.mjpg`;
}

export function getDisplayStreamUrl(camera: Pick<CameraInfo, 'id' | 'stream_url'>) {
  // backend가 이미 브라우저 표시용 경로를 주면 그대로 사용
  if (camera.stream_url.startsWith('/stream')) {
    return camera.stream_url;
  }

  // backend의 stream_url이 RTSP 원본 주소일 경우 프론트 표시용 내부 프록시 경로 생성
  return getCameraStreamPath(camera.id);
}
