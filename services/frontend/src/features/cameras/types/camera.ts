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

  // backend 현재 응답의 카메라 설치 위치
  location?: string | null;

  // 카메라 관리 API 확장 후보. 현재 backend에는 없을 수 있음
  location_name?: string;

  // 카메라 관리 API 확장 후보. 관리자가 입력하는 원본 카메라 주소
  source_url?: string;
}

export interface CamerasResponse {
  // 화면에 표시할 카메라 목록
  cameras: CameraInfo[];

  // 전체 카메라 수 표시용 값
  total: number;
}

export interface CameraListItemData {
  // 실제 선택 상태와 API 요청에 사용하는 내부 ID
  id: string;

  // 화면 표시용 ID. 예: cam-01 → CAM 01
  displayId: string;

  // 화면 표시용 카메라 이름
  name: string;

  // 실시간/오프라인 원본 상태
  status: CameraStatus;

  // 화면 표시용 상태 라벨. 예: online → 실시간
  statusLabel: string;

  // CSS 상태 클래스에 사용할 값
  statusType: 'live' | 'offline';

  // 현재 선택된 카메라인지 표시
  active: boolean;
}

export interface CameraFormValues {
  // 카메라 관리 팝업에서 관리자가 입력하는 표시명
  name: string;

  // 카메라 관리 팝업에서 관리자가 입력하는 위치명
  locationName: string;

  // 카메라 관리 팝업에서 관리자가 입력하는 원본 RTSP 주소
  sourceUrl: string;

  // 사용 여부. false면 목록에서 오프라인 또는 비활성으로 표시
  enabled: boolean;

  // 현장 설명이나 설치 위치 보충 메모
  description?: string;
}
