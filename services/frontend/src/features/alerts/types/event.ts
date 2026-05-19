// 최근 알림과 전체 알림 목록에서 사용하는 이벤트 타입 정의
import type { RiskLevel } from '../../stats/types/stats';

export interface TrackSnapshot {
  // 이벤트 발생 당시 객체 추적 번호
  track_id: number;

  // person, forklift 같은 원본 객체 클래스명
  class_name: string | null;

  // 이벤트 발생 당시 bbox 정보이며, backend 값이 없을 수 있음
  bbox: {
    x: number;
    y: number;
    width: number;
    height: number;
  } | null;

  // 이벤트 발생 당시 객체 이동 방향 x축 성분
  vx: number | null;

  // 이벤트 발생 당시 객체 이동 방향 y축 성분
  vy: number | null;
}

// 최근 알림과 실 사고 이력을 분리하기 위한 이벤트 종류
export type EventKind = 'threshold_alert' | 'collision_incident' | 'near_miss';

export interface EventItem {
  // 이벤트 고유 ID
  id: number;

  // 이벤트 발생 시각
  created_at: string;

  // 이벤트가 만들어진 원본 프레임 번호
  frame_id: number;

  // 이벤트에 관련된 객체 track_id 목록
  track_ids: number[];

  // backend 기준 0~1 위험 점수
  risk: number;

  // threshold 기반 최종 알림 단계
  level: RiskLevel;

  // backend가 내려주는 위험 사유 원문
  reason: string | null;

  // 충돌 예상 시간이며 계산 불가 시 null
  ttc_seconds: number | null;

  // 이벤트 당시 객체 정보 스냅샷
  tracks_snapshot: TrackSnapshot[] | null;

  // 이벤트 전후 프레임 저장 정보이며 UI에서는 당장 사용하지 않음
  ring_buffer: Record<string, unknown>[] | null;

  // 동일 위험 상황을 묶는 episode ID
  episode_id: string | null;

  // backend 확장 후 실 사고와 threshold 알림을 구분할 값
  event_type?: EventKind;

  // backend 확장 후보이며 카메라별 알림 필터링에 필요
  camera_id?: string;

  // backend가 실제로 내려주는 카메라 ID
  cam_id?: string | null;

  // backend 확장 후보이며 최근 알림 위치 문구에 필요
  location_name?: string;
}

export interface EventsResponse {
  // 현재 페이지의 이벤트 목록
  items: EventItem[];

  // 전체 이벤트 수
  total: number;

  // 한 번에 가져온 개수
  limit: number;

  // pagination 시작 위치
  offset: number;
}

export interface EpisodeItem {
  // 사건 고유 ID
  episode_id: string;

  // 사건이 발생한 카메라 ID
  cam_id: string | null;

  // 사건 시작 시각
  started_at: string;

  // 사건 종료 시각
  ended_at: string;

  // 사건 동안 가장 높았던 위험 점수
  max_risk: number;

  // max_risk 기준 위험 단계
  level: RiskLevel;

  // 사건 관련 객체 track_id 목록
  track_ids: number[] | null;

  // 사건 관련 객체 class 목록
  track_classes: string[] | null;

  // 사건 원인 코드
  reason: string | null;

  // 해당 episode에 포함된 frame row 수
  frame_count: number;
}

export interface EpisodesResponse {
  // 현재 페이지의 사건 목록
  items: EpisodeItem[];

  // 전체 사건 수
  total: number;

  // 한 번에 가져온 개수
  limit: number;

  // pagination 시작 위치
  offset: number;
}

export interface RecentAlertItemData {
  // React key와 상세 팝업 연결에 사용할 이벤트 ID
  id: number | string;

  // 화면 표시용 위험 단계
  level: RiskLevel;

  // CSS 상태 클래스에 사용할 위험 단계
  levelType: 'caution' | 'warning' | 'danger';

  // 화면 표시용 카메라 이름. backend에 없으면 기본 문구 사용
  camera: string;

  // 화면 표시용 위치명. backend에 없으면 기본 문구 사용
  location: string;

  // 사용자에게 보여줄 한국어 알림 문장
  message: string;

  // 화면 표시용 발생 시각
  time: string;

  // 화면 표시용 알림 ID
  displayId: string;

  // 위험 점수 0~100
  riskScore: number;

  // 원본 발생 원인 또는 한국어 변환 문구
  reason: string;
}
