// 추론 WebSocket 메시지를 프론트 표준 DetectionFrame 형태로 정규화하는 유틸리티
import type {
  BBox,
  CollisionAlert,
  DetectionFrame,
  Direction,
  PredictedPoint,
  Track,
} from '../types/detection';

type RawRecord = Record<string, unknown>;

function isRecord(value: unknown): value is RawRecord {
  // JSON 파싱 결과가 객체인지 확인
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function toNumber(value: unknown, fallback = 0) {
  // 숫자 문자열이 들어와도 좌표 계산에 사용할 수 있게 변환
  return typeof value === 'number' ? value : Number(value) || fallback;
}

function toStringValue(value: unknown, fallback = '') {
  // class, id 같은 표시 값이 비어 있을 때 안전한 기본값 사용
  return typeof value === 'string' ? value : fallback;
}

function normalizeBbox(value: unknown): BBox {
  if (Array.isArray(value)) {
    const [x1, y1, x2, y2] = value.map((item) => toNumber(item));

    // 추론팀 문서의 [x1, y1, x2, y2] 형식을 프론트 표준 bbox로 변환
    return {
      x: x1,
      y: y1,
      width: Math.max(x2 - x1, 0),
      height: Math.max(y2 - y1, 0),
    };
  }

  if (isRecord(value)) {
    // 현재 backend의 { x, y, width, height } 형식을 그대로 사용
    return {
      x: toNumber(value.x),
      y: toNumber(value.y),
      width: toNumber(value.width),
      height: toNumber(value.height),
    };
  }

  return { x: 0, y: 0, width: 0, height: 0 };
}

function normalizeDirection(value: unknown): Direction | null {
  if (!isRecord(value)) {
    return null;
  }

  return {
    vx: toNumber(value.vx),
    vy: toNumber(value.vy),
  };
}

function normalizeTrack(value: unknown): Track {
  const raw = isRecord(value) ? value : {};

  // 현재 backend는 track_id/class_name/confidence를 쓰고, 추론팀 문서는 id/class/conf를 쓸 수 있음
  const trackId = toNumber(raw.track_id ?? raw.id);
  const className = toStringValue(raw.class_name ?? raw.class, 'unknown');
  const direction = normalizeDirection(raw.direction ?? raw.velocity);

  return {
    track_id: trackId,
    class_name: className,
    bbox: normalizeBbox(raw.bbox),
    direction,
    velocity: direction ?? undefined,
    confidence: toNumber(raw.confidence ?? raw.conf, 0),
    risk: raw.risk === undefined || raw.risk === null ? undefined : toNumber(raw.risk),
    predicted_path: Array.isArray(raw.predicted_path)
      ? (raw.predicted_path as PredictedPoint[])
      : [],
    state: raw.state === 'active' || raw.state === 'predict' || raw.state === 'lost'
      ? raw.state
      : undefined,
    asset_id: typeof raw.asset_id === 'string' ? raw.asset_id : undefined,
  };
}

function riskFromTtc(ttcSeconds: number | undefined) {
  if (ttcSeconds === undefined) {
    return 1;
  }

  // 추론팀 JSON에 risk가 없을 때 UI 표시용으로만 TTC를 위험도에 매핑
  if (ttcSeconds < 1) {
    return 1;
  }

  if (ttcSeconds < 2) {
    return 0.8;
  }

  return 0.6;
}

function normalizePredictedPoint(value: unknown): PredictedPoint | undefined {
  if (Array.isArray(value)) {
    const [x, y] = value.map((item) => toNumber(item));

    // 추론팀 collision_point [x, y]를 기존 predicted_point 형식으로 변환
    return {
      x,
      y,
      frame_offset: 0,
    };
  }

  if (isRecord(value)) {
    return {
      x: toNumber(value.x),
      y: toNumber(value.y),
      frame_offset: toNumber(value.frame_offset),
    };
  }

  return undefined;
}

function normalizeAlert(value: unknown): CollisionAlert {
  const raw = isRecord(value) ? value : {};
  const ttcSeconds = raw.ttc_seconds ?? raw.ttc_sec;
  const risk = raw.risk === undefined || raw.risk === null
    ? riskFromTtc(typeof ttcSeconds === 'number' ? ttcSeconds : undefined)
    : toNumber(raw.risk);

  return {
    track_ids: Array.isArray(raw.track_ids)
      ? [toNumber(raw.track_ids[0]), toNumber(raw.track_ids[1])]
      : [toNumber(raw.fk_id), toNumber(raw.ps_id)],
    risk,
    reason: typeof raw.reason === 'string' ? raw.reason : undefined,
    ttc_seconds: ttcSeconds === undefined || ttcSeconds === null ? undefined : toNumber(ttcSeconds),
    predicted_point: normalizePredictedPoint(raw.predicted_point ?? raw.collision_point),
    collision_point: Array.isArray(raw.collision_point)
      ? [toNumber(raw.collision_point[0]), toNumber(raw.collision_point[1])]
      : undefined,
    distance_px: raw.distance_px === undefined || raw.distance_px === null
      ? undefined
      : toNumber(raw.distance_px),
    detected_by: raw.detected_by === 'cpa' || raw.detected_by === 'zone'
      ? raw.detected_by
      : undefined,
    prediction_confidence:
      raw.prediction_confidence === undefined || raw.prediction_confidence === null
        ? undefined
        : toNumber(raw.prediction_confidence),
  };
}

export function normalizeDetectionFrame(message: unknown): DetectionFrame {
  const frame = isRecord(message) ? message : {};
  const rawTracks = Array.isArray(frame.tracks) ? frame.tracks : frame.objects;
  const rawAlerts = Array.isArray(frame.alerts) ? frame.alerts : frame.collisions;

  return {
    // frame_idx만 있는 추론팀 JSON도 기존 overlay가 frame_id로 읽을 수 있게 보정
    frame_id: toNumber(frame.frame_id ?? frame.frame_idx),
    timestamp: toNumber(
      frame.timestamp ?? (
        typeof frame.timestamp_sec === 'number'
          ? frame.timestamp_sec * 1000
          : Date.now()
      ),
    ),
    frame_idx: frame.frame_idx === undefined ? undefined : toNumber(frame.frame_idx),
    timestamp_sec: frame.timestamp_sec === undefined ? undefined : toNumber(frame.timestamp_sec),
    // camera_id와 cam_id를 프론트 표준 camera_id로 통일.
    camera_id: typeof frame.camera_id === 'string'
      ? frame.camera_id
      : typeof frame.cam_id === 'string'
        ? frame.cam_id
        : undefined,
    frame_size: isRecord(frame.frame_size)
      ? {
          w: toNumber(frame.frame_size.w),
          h: toNumber(frame.frame_size.h),
        }
      : undefined,
    tracks: Array.isArray(rawTracks) ? rawTracks.map(normalizeTrack) : [],
    alerts: Array.isArray(rawAlerts) ? rawAlerts.map(normalizeAlert) : [],
    objects: undefined,
    collisions: undefined,
    ring_buffer: Array.isArray(frame.ring_buffer)
      ? (frame.ring_buffer as Record<string, unknown>[])
      : null,
    episode_id: typeof frame.episode_id === 'string' ? frame.episode_id : null,
  };
}
