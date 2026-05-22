// ────────────────────────────────────────────────────────────────────────────
// File: services/frontend/src/types/detection.ts
//
// 무엇인가 (What)
// ────────────────────────────────────────────────────────────────────────────
// 백엔드와 주고받는 실시간 검출/추적/예측 데이터 타입 정의 (TypeScript).
//
// 왜 있는가 (Why)
// ────────────────────────────────────────────────────────────────────────────
// 1. 타입 안전성 — 잘못된 필드명/타입 사용 시 컴파일 시점에 잡힘
// 2. 자동완성 — 에디터가 필드 목록 보여줌 → 백엔드 schema 외워둘 필요 없음
// 3. 단일 진실 원천 — backend Pydantic / 이 파일 / inference 가 모두 같은 모양
//
// 어디에 쓰이는가 (Where)
// ────────────────────────────────────────────────────────────────────────────
// - hooks/useDetectionStream.ts : WebSocket 메시지 파싱 결과 타입
// - components/VideoView.tsx    : tracks props 타입
// - components/DetectionOverlay.tsx : SVG 박스/화살표/예측점선/충돌점 렌더 데이터
// - App.tsx                     : useDetectionStream 반환값 사용
//
// 어떤 상황 (When)
// ────────────────────────────────────────────────────────────────────────────
// inference 가 한 프레임 처리할 때마다 DetectionFrame 1개를 backend 가 broadcast.
// 보통 1-30 fps 사이 (구현마다 다름). 한 메시지 = 한 프레임의 모든 객체 상태 (snapshot).
//
// 사용법 (How)
// ────────────────────────────────────────────────────────────────────────────
//   import type { DetectionFrame, Track } from './types/detection'
//   const frame: DetectionFrame = JSON.parse(event.data)
//   for (const track of frame.tracks) { /* SVG 렌더 */ }
//
// 백엔드 매핑 (Related)
// ────────────────────────────────────────────────────────────────────────────
// - services/backend/schemas.py 의 streaming 섹션과 1:1 매핑.
//   한쪽 바꾸면 양쪽 같이 업데이트 — 자동 sync 없음 (수동 관리).
// - 책임 분담:
//     inference: YOLO 검출 → DeepSORT 트래킹 → 위험도 계산 → DetectionFrame 생성
//     backend:   /ws/detect 로 fan-out + DB 영구 저장 + 인증
//     frontend:  useDetectionStream 수신 → DetectionOverlay SVG 렌더
//   (위험도가 ML 기반 충돌 예측으로 발전 시 분리 검토 — README 참고)
// ────────────────────────────────────────────────────────────────────────────

// 픽셀 좌표계 — 영상 원본 해상도 기준 (예: 1920x1080).
// 좌상단 (0, 0), x 양수 = 오른쪽, y 양수 = 아래쪽 (DOM/SVG 와 동일).
// 화면 표시 시 VideoView 가 SVG viewBox 로 좌표 자동 정규화.
export interface BBox {
  x: number       // top-left x (px, 영상 원본 좌표)
  y: number       // top-left y (px, 영상 원본 좌표)
  width: number   // bbox 너비 (px)
  height: number  // bbox 높이 (px)
}

// 프레임 원본 해상도 (px). bbox 좌표가 이 좌표계 기준.
// SVG viewBox = "0 0 {w} {h}" 로 두면 영상 컨테이너 크기와 무관하게 박스 위치 정확.
// 카메라마다 해상도 다를 수 있어 매 DetectionFrame 에 동봉.
export interface FrameSize {
  w: number   // frame width (px)
  h: number   // frame height (px)
}

// DeepSORT 가 추정한 진행방향 — 픽셀/프레임 단위 속도 벡터.
// 화살표 각도 = atan2(vy, vx). 길이는 magnitude 에 비례 (DetectionOverlay ARROW_SCALE).
// 초당 속도가 아닌 이유: fps 환경마다 달라서 frame 단위가 환경 무관함.
export interface Direction {
  vx: number   // x 속도 (px/frame, 양수 = 오른쪽)
  vy: number   // y 속도 (px/frame, 양수 = 아래쪽)
}

// 미래 시점의 예측 좌표 — Track.predicted_path 와 CollisionAlert.predicted_point 에 사용.
//
// frame_offset 의미:
//   현재 프레임 (DetectionFrame.frame_id) 으로부터 +N 프레임 뒤.
//   예: frame_offset=10 → "10 프레임 후 위치 예상".
//   실제 시간 환산: frame_offset / fps (예: 30fps → 333ms 후).
export interface PredictedPoint {
  x: number
  y: number
  frame_offset: number   // 현재로부터 +N 프레임 뒤. 1 이상 정수.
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
//
// risk 가 optional 인 이유:
//   - inference 가 위험도 계산 안 한 단계엔 미존재
//   - 임계값 미만이면 backend 가 필드 자체를 안 보내서 절약 가능
//
// predicted_path 가 빈 배열 가능한 이유:
//   - 첫 프레임은 direction 추정 불가 → 예측도 불가
//   - 정지 객체 (vx ≈ 0) 는 예측 의미 없음
//   - 단순 알고리즘 (직선 외삽) 은 1-2 점만 채워도 OK
export interface Track {
  track_id: number
  class_name: string
  bbox: BBox
  // 첫 프레임은 방향 추정 불가 → null. 두 번째 프레임부터 값 들어옴.
  direction: Direction | null
  confidence: number  // YOLO 검출 신뢰도 (0-1)
  // 0.0 ~ 1.0. 임계값 미만이면 inference 가 risk 필드 자체를 안 보낼 수 있음.
  risk?: number
  // 미래 N 프레임의 예측 좌표 리스트 (시간순). frontend 가 점선으로 시각화.
  // 백엔드 default_factory=list 라 항상 배열 (빈 배열 가능).
  predicted_path: PredictedPoint[]
  // 트래커 내부 상태. 박스 스타일 분기에 사용.
  //   active  → 이번 프레임 YOLO 검출됨. 실선 박스.
  //   predict → 검출 안 됐지만 tracker 가 외삽 중. 점선 박스 (occlusion 회복 대기).
  //   lost    → 곧 삭제 예정 (max_age 임박). 흐림/투명 처리.
  //   null/undefined → 구버전 호환. active 로 fallback 권장.
  state?: 'active' | 'predict' | 'lost' | null
}

// 두 객체 간 충돌 위험 알림 — 임계값 초과 시 inference 가 채워서 내보냄.
// 한 프레임에 여러 쌍 발생 가능 (예: 교차로에서 차 3대 동시 위험 → 3 alerts).
//
// 예측 필드들 (ttc / predicted_point / prediction_confidence):
//   - 단순 거리 기반 위험도 만 있으면 셋 다 undefined
//   - 진행방향 외삽으로 계산하면 ttc 와 predicted_point 채울 수 있음
//   - ML 기반 trajectory prediction 도입 시 prediction_confidence 도 의미 있음
//
// risk 와 prediction_confidence 의 차이:
//   - risk = "얼마나 위험한가"
//   - prediction_confidence = "예측 자체가 얼마나 정확한가"
//   둘은 별개 — 위험은 명백하지만 예측은 불확실할 수 있음 (그 반대도 가능).
export interface CollisionAlert {
  track_ids: [number, number]      // 두 객체의 track_id (튜플 — 항상 2개)

  // 두 객체의 클래스명 두 개를 묶어둔 것 (예: ['forklift', 'person']).
  // track_ids 와 같은 순서로 들어옵니다 — track_ids[0]=10 이면 track_classes[0] 은
  // 10번 트랙의 class_name (forklift / person 같은 단순 종류).
  //
  // 왜 따로 두나? Track.class_name 에도 이미 있는 정보인데?
  //   Track.class_name 은 *그 프레임에 화면에 있는* 트랙의 종류 — 트랙이 화면에서
  //   사라지면 함께 사라짐. CollisionAlert.track_classes 는 *이 알림이 발생한
  //   그 순간* 의 종류를 알림 안에 같이 박아두는 것. 알림이 DB 에 저장되거나
  //   과거 이력으로 조회될 때 (= 트랙이 이미 사라진 후에도) "지게차랑 사람의
  //   충돌이었구나" 가 알림 자체만 봐도 보임.
  //
  // 어디에 쓰나?
  //   - 알림 카드의 "지게차 ↔ 사람" 표시
  //   - 지난 알림 목록 (RecentAlertsList) — 그 시점 트랙 정보 없이 카드 단독 표시
  //   - 통계 (forklift↔person vs forklift↔forklift 비율 등)
  //
  // 동기화: backend(services/backend/schemas.py) + inference(services/inference/schemas.py)
  // 의 같은 필드와 항상 같은 모양 유지. 한 곳 바꾸면 세 곳 다 바꾸기.
  track_classes?: [string, string]

  risk: number                      // 0.0 ~ 1.0
  reason?: string                   // 'fast_approach' | 'collision_path' | 'proximity' 등
  // Time-to-Collision (초). 현재 속도/방향 유지 시 충돌까지 남은 시간.
  // undefined: 미계산 또는 평행/멀어지는 궤적 (충돌 없음).
  ttc_seconds?: number
  // 예상 충돌 지점 (영상 픽셀 좌표). frontend 가 ⚠ 아이콘 위치 결정에 사용.
  predicted_point?: PredictedPoint
  // 예측 자체의 신뢰도 (0.0 ~ 1.0). 관측 프레임 적거나 궤적 불규칙하면 낮음.
  prediction_confidence?: number
  // 두 객체 bbox 중심 간 현재 픽셀 거리.
  // inference 가 TTC/risk 계산 시 사용한 raw 거리값을 그대로 노출.
  // 용도: "왜 이 알람이 위험한지" 상세 설명 / 디버깅 패널.
  // 미계산 시 undefined. 픽셀→미터 환산은 카메라 캘리브레이션 이후 작업.
  distance_px?: number
}

// WebSocket 한 메시지 = 한 프레임 전체 상태.
// 매 프레임마다 backend 가 통째로 broadcast (delta 가 아닌 snapshot 패턴).
// 이유: 클라이언트 재연결 시 마지막 메시지만 받아도 정확한 상태 복원 가능.
//
// frame_id vs timestamp 둘 다 있는 이유:
//   - frame_id: 영상 내 순서 (드롭 감지, predicted_path frame_offset 기준)
//   - timestamp: 절대 시각 (UI 시간 표시, 다중 카메라 동기화)
//
// alerts 가 tracks 안이 아닌 별도 리스트인 이유:
//   - tracks 는 객체 단위, alerts 는 쌍 단위 — 단위가 다름
//   - alert 가 없는 프레임이 대부분 → tracks 안에 null 필드로 두면 낭비
//   - frontend 가 alerts 만 따로 모아 배너 표시 시 효율적
export interface DetectionFrame {
  cam_id: string                // 카메라 식별자 ('cam-01', 'cam-02', ...). useDetectionStream 이 cam_id 별 frame 라우팅에 사용.
  frame_id: number
  timestamp: number             // unix epoch ms
  frame_size: FrameSize         // 원본 해상도. App.tsx 의 viewBox 동적 설정에 사용.
  tracks: Track[]
  alerts: CollisionAlert[]      // 비어있을 수 있음 ([])
  // 충돌 에피소드 ID (UUID4). 같은 에피소드의 모든 프레임이 동일한 ID 공유 — frontend 가
  // "이 알림은 직전 알림과 같은 사건" 그룹핑에 사용. 에피소드 활성 중이거나 종료 프레임에만 포함,
  // 그 외엔 null/undefined. inference 의 hysteresis 머신이 생성. backend/schemas.py + inference/schemas.py 동기화.
  episode_id?: string | null
  // 에피소드 종료 프레임에만 채워지는 직전 N초 추론 결과 스냅샷 배열.
  // 각 원소: { frame_id, timestamp, tracks: [{track_id, class_name, bbox, risk, vx, vy}] }.
  // 사건 리플레이 / 사후 분석용. backend/schemas.py + inference/schemas.py 동기화.
  ring_buffer?: Record<string, unknown>[] | null
}
