// inference / backend → frontend 데이터 타입 정의.
//
// 이 파일의 인터페이스는 inference 의 출력 schema (Pydantic, services/inference/schemas.py 예정)
// 와 정합돼야 함. backend 는 이 schema 그대로 패스스루 broadcast.
// 한쪽 바뀌면 inference / frontend 양쪽 같이 업데이트 (backend 는 자동 동기화).
//
// 데이터 흐름 (책임 분담):
//   inference: YOLO 검출 → DeepSORT 트래킹 → 위험도 계산 → DetectionFrame 생성
//   backend:   /ws/detect 로 다중 클라이언트에 fan-out + DB 영구 저장 + 인증
//   frontend:  useDetectionStream 훅이 수신 → DetectionOverlay 가 SVG 로 렌더
//
// (위험도가 ML 기반 충돌 예측으로 발전 시 분리 가능 — README 참고.)

// 픽셀 좌표계 — 영상 원본 해상도 기준 (예: 1920x1080).
// 화면 표시 시 VideoView 가 SVG viewBox 로 좌표 자동 정규화.
export interface BBox {
  x: number       // top-left x (px, 영상 원본 좌표)
  y: number       // top-left y (px, 영상 원본 좌표)
  width: number   // bbox 너비 (px)
  height: number  // bbox 높이 (px)
}

// DeepSORT 가 추정한 진행방향 — 픽셀/프레임 단위 속도 벡터.
// 화살표 각도 = atan2(vy, vx). 길이는 magnitude 에 비례 (DetectionOverlay 에서 ARROW_SCALE 적용).
export interface Direction {
  vx: number   // x 속도 (px/frame, 양수 = 오른쪽)
  vy: number   // y 속도 (px/frame, 양수 = 아래쪽)
}

// YOLO 단일 검출 결과 (트래킹 ID 없음).
// DeepSORT 통과 전 단계 — 디버깅/raw 검출 표시용.
export interface Detection {
  class_id: number
  class_name: string  // 'person', 'car', 'bicycle', ...
  confidence: number  // 0.0 ~ 1.0
  bbox: BBox
}

// DeepSORT 트래킹 결과. 같은 객체에 시간이 지나도 동일한 track_id 유지.
// 충돌 위험도(risk) 는 inference 가 두 트랙의 거리·속도·궤적으로 계산해서 채워줌
// (TTC/거리 기반, 추후 ML trajectory prediction 도입 시 별도 분리 검토 — README 참고).
export interface Track {
  track_id: number
  class_name: string
  bbox: BBox
  // 첫 프레임은 방향 추정 불가 → null. 두 번째 프레임부터 값 들어옴.
  direction: Direction | null
  confidence: number
  // 0.0 ~ 1.0. 임계값 미만 (예: < 0.5) 인 트랙은 backend 가 risk 필드 자체를 보내지 않을 수 있음.
  risk?: number
}

// 두 객체 간 충돌 위험 알림 — 임계값 초과 시 inference 가 채워서 내보냄.
// 한 프레임에 여러 쌍 발생 가능 (예: 교차로에서 차 3대 동시 위험).
export interface CollisionAlert {
  track_ids: [number, number]   // 두 객체의 track_id (튜플 — 항상 2개)
  risk: number                   // 0.0 ~ 1.0
  reason?: string                // 'fast_approach' | 'collision_path' | 'sudden_stop' 등
}

// WebSocket 한 메시지 = 한 프레임 전체 상태.
// 매 프레임마다 backend 가 통째로 broadcast (delta 가 아닌 snapshot 패턴).
// 이유: 클라이언트 재연결 시 마지막 메시지만 받아도 정확한 상태 복원 가능.
export interface DetectionFrame {
  frame_id: number
  timestamp: number             // unix epoch ms
  tracks: Track[]
  alerts: CollisionAlert[]      // 비어있을 수 있음 ([])
}
