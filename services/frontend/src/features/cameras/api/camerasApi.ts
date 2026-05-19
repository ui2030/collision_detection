// 카메라 목록 REST API 호출을 담당하는 모듈
import { getJson } from '../../../shared/api/httpClient';
import type { CamerasResponse } from '../types/camera';

export function getCameras() {
  // 좌측 카메라 목록에서 사용할 등록 카메라 조회
  return getJson<CamerasResponse>('/api/cameras');
}
