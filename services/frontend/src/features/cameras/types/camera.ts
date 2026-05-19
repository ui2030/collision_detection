// 카메라 목록과 스트림 표시에서 사용하는 타입 정의

// backend 카메라 상태값과 화면 상태 배지를 맞추기 위한 타입
export type CameraStatus = 'online' | 'offline';

export interface CameraInfo {
  // 카메라 선택, stream path 생성, 목록 key에 공통으로 사용하는 내부 ID
  id: string;

  // 좌측 카메라 목록과 중앙 CCTV 제목에 표시할 이름
  name: string;

  // backend 원본 값이며, RTSP일 수 있으므로 브라우저 표시용으로 그대로 쓰지 않음
  stream_url: string;

  // 실시간/오프라인 배지 표시 기준
  status: CameraStatus;
}

export interface CamerasResponse {
  // 화면에 표시할 카메라 목록
  cameras: CameraInfo[];

  // 전체 카메라 수 표시용 값
  total: number;
}
