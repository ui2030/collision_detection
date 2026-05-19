// 실시간 객체 탐지와 충돌 위험 WebSocket 메시지 타입 정의

export interface BBox {
  // bbox 좌측 상단 x 좌표
  x: number;

  // bbox 좌측 상단 y 좌표
  y: number;

  // bbox 너비
  width: number;

  // bbox 높이
  height: number;
}

export interface Direction {
  // 객체 이동 방향 x축 성분
  vx: number;

  // 객체 이동 방향 y축 성분
  vy: number;
}

export interface PredictedPoint {
  // 충돌 예상 지점 x 좌표
  x: number;

  // 충돌 예상 지점 y 좌표
  y: number;

  // 현재 프레임 기준 몇 프레임 뒤 예측인지 표시
  frame_offset: number;
}

export interface Detection {
  // YOLO class ID
  class_id: number;

  // person, forklift 같은 원본 클래스명
  class_name: string;

  // 탐지 신뢰도
  confidence: number;

  // 객체 위치 bbox
  bbox: BBox;
}

export interface Track {
  // DeepSORT 추적 번호이며 프레임 안에서 같은 객체를 이어주는 값
  track_id: number;

  // person, forklift 같은 추적 객체 클래스명
  class_name: string;

  // 현재 프레임의 객체 위치
  bbox: BBox;

  // 이동 방향이며 계산 불가 시 null
  direction: Direction | null;

  // 추적 객체 신뢰도
  confidence: number;

  // 객체별 위험도이며 backend에서 없을 수 있음
  risk?: number;

  // 예측 이동 경로 좌표 목록
  predicted_path: PredictedPoint[];

  // 운영용 지게차 자산 ID이며 추후 backend 확장 시 사용
  asset_id?: string;
}

export interface CollisionAlert {
  // 충돌 위험에 관련된 두 객체 track_id
  track_ids: [number, number];

  // 충돌 위험도 0~1 값
  risk: number;

  // 위험 사유 원문
  reason?: string;

  // 충돌 예상 시간
  ttc_seconds?: number;

  // 충돌 예상 위치
  predicted_point?: PredictedPoint;

  // 예측 신뢰도
  prediction_confidence?: number;
}

export interface DetectionFrame {
  // WebSocket으로 들어온 프레임 번호
  frame_id: number;

  // 프레임 생성 시각 timestamp
  timestamp: number;

  // 현재 프레임에서 추적 중인 객체 목록
  tracks: Track[];

  // 현재 프레임에서 발생한 충돌 위험 알림 목록
  alerts: CollisionAlert[];

  // 이벤트 전후 프레임 보관 데이터
  ring_buffer?: Record<string, unknown>[] | null;

  // 같은 위험 상황을 묶는 episode ID
  episode_id?: string | null;
}
