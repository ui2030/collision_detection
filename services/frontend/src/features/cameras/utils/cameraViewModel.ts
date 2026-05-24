// 카메라 API 응답을 좌측 카메라 목록 표시 데이터로 변환하는 유틸리티
import type { CameraInfo, CameraListItemData, CameraStatus } from '../types/camera';

export function formatCameraDisplayId(cameraId: string) {
  // cam-01 같은 내부 ID를 관제 화면 표시 형식인 CAM 01로 변환
  const matched = cameraId.match(/(\d+)$/);

  if (!matched) {
    return cameraId.toUpperCase();
  }

  return `CAM ${matched[1].padStart(2, '0')}`;
}

export function getCameraStatusLabel(status: CameraStatus) {
  // backend 상태값을 현장 관제 화면의 한국어 배지로 변환
  return status === 'online' ? '실시간' : '오프라인';
}

export function getCameraStatusType(status: CameraStatus) {
  // CSS 클래스는 기존 정적 레이아웃의 live/offline 명칭과 맞춤
  return status === 'online' ? 'live' : 'offline';
}

export function toCameraListItem(
  camera: CameraInfo,
  selectedCameraId: string,
  liveStatus?: Record<string, CameraStatus>,
): CameraListItemData {
  // DashboardPage의 임시 cameraItems를 대체할 화면 표시 데이터 생성.
  // liveStatus 가 있고 해당 카메라에 값이 있으면 backend status 를 override.
  // (backend 의 status 는 "등록되어 있음" 의미이고, 실제 live 여부는 WS 메시지로 판단)
  const effectiveStatus = liveStatus?.[camera.id] ?? camera.status;
  return {
    id: camera.id,
    displayId: formatCameraDisplayId(camera.id),
    name: camera.location ?? camera.location_name ?? camera.name,
    status: effectiveStatus,
    statusLabel: getCameraStatusLabel(effectiveStatus),
    statusType: getCameraStatusType(effectiveStatus),
    active: camera.id === selectedCameraId,
  };
}

export function toCameraListItems(
  cameras: CameraInfo[],
  selectedCameraId: string,
  liveStatus?: Record<string, CameraStatus>,
) {
  // API 카메라 목록 전체를 좌측 목록 렌더링용 배열로 변환
  return cameras.map((camera) => toCameraListItem(camera, selectedCameraId, liveStatus));
}
