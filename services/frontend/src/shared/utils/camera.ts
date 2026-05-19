// 카메라 표시명과 선택 상태 처리를 돕는 유틸리티
import type { CameraInfo } from '../../features/cameras/types/camera';

export function getDefaultCameraId(cameras: CameraInfo[]) {
  // API 응답이 아직 없을 때도 화면이 깨지지 않도록 기본 카메라 ID 제공
  return cameras[0]?.id ?? 'cam-01';
}

export function getCameraDisplayName(camera: CameraInfo | null | undefined) {
  // 선택된 카메라를 찾지 못한 경우 사용자에게 빈 문자열 대신 안내 문구 표시
  return camera?.name ?? '카메라 정보 없음';
}
