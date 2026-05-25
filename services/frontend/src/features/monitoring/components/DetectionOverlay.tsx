// 실시간 탐지 프레임의 bbox와 충돌 위험 표시를 렌더링하는 컴포넌트
import { useState, type CSSProperties } from 'react';
import { MdForklift } from 'react-icons/md';
import { FaWalking } from 'react-icons/fa';
import { PiSirenDuotone } from 'react-icons/pi';
import type {
  CollisionAlert,
  DetectionFrame,
  FrameSize,
  Track,
} from '../types/detection';

interface DetectionOverlayProps {
  selectedCameraId: string;
  latestFrame: DetectionFrame | null;
}

// Alert ON 판정 기준. rendering/render_risk_score_video.py 의 헤더와 동일하게 0.6 (≈ 60점).
// 추후 백엔드 ENV 또는 prop 으로 외부에서 주입할 수 있도록 빼낼 수 있음.
const ALERT_THRESHOLD = 0.6;

function isSelectedCameraFrame(frame: DetectionFrame | null, selectedCameraId: string) {
  // camera_id가 아직 없는 개발 단계 프레임은 단일 카메라 데이터로 보고 표시.
  return !frame?.camera_id || frame.camera_id === selectedCameraId;
}

function isForkliftTrack(track: Track) {
  // class_name 표기 차이를 흡수.
  const className = track.class_name.toLowerCase();

  return className.includes('forklift') || className.includes('truck');
}

function isPersonTrack(track: Track) {
  // person, worker 표기 차이를 흡수.
  const className = track.class_name.toLowerCase();

  return className.includes('person') || className.includes('worker');
}

function getTrackClassName(track: Track) {
  if (isForkliftTrack(track)) {
    return 'bbox bbox-forklift';
  }

  if (isPersonTrack(track)) {
    return 'bbox bbox-person';
  }

  return 'bbox';
}

function getTrackLabel(track: Track) {
  if (isForkliftTrack(track)) {
    // asset_id가 생기면 실제 지게차 번호를 우선 표시.
    return track.asset_id ? `지게차 ${track.asset_id}` : `지게차 #${track.track_id}`;
  }

  if (isPersonTrack(track)) {
    return '사람';
  }

  return track.class_name;
}

function getTrackIcon(track: Track) {
  if (isForkliftTrack(track)) {
    return <MdForklift size={16} />;
  }

  if (isPersonTrack(track)) {
    return <FaWalking size={15} />;
  }

  return null;
}

// rendering/render_risk_score_video.py:196-203 의 4단계 색 매핑을 그대로 옮긴 함수.
// BGR(OpenCV) → CSS hex. 시각화 톤을 mp4 출력본과 동일하게 맞추려는 목적.
function getRiskColor(risk: number): string {
  if (risk >= 0.8) return '#ff0000'; // Danger
  if (risk >= 0.6) return '#ffa500'; // Alert
  if (risk >= 0.3) return '#ffff00'; // Warning
  return '#00dc00'; // Safe
}

// 트랙이 속한 alert 들 중 가장 높은 risk 를 반환. track.risk 자체도 후보로 포함.
function getTrackMaxRisk(track: Track, alerts: CollisionAlert[]): number {
  let max = track.risk ?? 0;
  for (const alert of alerts) {
    if (alert.track_ids.includes(track.track_id) && alert.risk > max) {
      max = alert.risk;
    }
  }
  return max;
}

function getTrackCenter(track: Track): { x: number; y: number } {
  return {
    x: track.bbox.x + track.bbox.width / 2,
    y: track.bbox.y + track.bbox.height / 2,
  };
}

// alert.predicted_point 우선, 없으면 collision_point 배열 폴백.
function getAlertPoint(alert: CollisionAlert): { x: number; y: number } | null {
  if (alert.predicted_point) {
    return { x: alert.predicted_point.x, y: alert.predicted_point.y };
  }
  if (alert.collision_point) {
    return { x: alert.collision_point[0], y: alert.collision_point[1] };
  }
  return null;
}

// 현재 프레임 모든 alert 중 최댓값. 헤더 박스의 Risk Score 와 테두리 색이 이 값을 따라감.
function getFrameMaxRisk(alerts: CollisionAlert[]): number {
  let max = 0;
  for (const alert of alerts) {
    if (alert.risk > max) max = alert.risk;
  }
  return max;
}

function getBboxStyle(
  track: Track,
  frame: DetectionFrame,
  borderColor: string | null,
): CSSProperties {
  const frameWidth = frame.frame_size?.w ?? 1920;
  const frameHeight = frame.frame_size?.h ?? 1080;

  // 원본 영상 좌표를 화면 비율 좌표로 변환.
  const style: CSSProperties = {
    left: `${(track.bbox.x / frameWidth) * 100}%`,
    top: `${(track.bbox.y / frameHeight) * 100}%`,
    width: `${(track.bbox.width / frameWidth) * 100}%`,
    height: `${(track.bbox.height / frameHeight) * 100}%`,
  };

  // risk 색이 정해진 트랙은 클래스별 고정색을 inline 으로 덮어쓰기.
  if (borderColor) {
    style.borderColor = borderColor;
  }

  return style;
}

function getDirectionStyle(track: Track): CSSProperties | null {
  const direction = track.direction ?? track.velocity;

  if (!direction) {
    return null;
  }

  const { vx, vy } = direction;
  const speed = Math.hypot(vx, vy);

  // 정지에 가까운 객체는 이동 방향 표시 생략.
  if (speed < 0.01) {
    return null;
  }

  const angle = Math.atan2(vy, vx) * 180 / Math.PI;
  const length = Math.max(24, Math.min(76, 24 + speed * 8));

  return {
    width: `${length}px`,
    transform: `rotate(${angle}deg)`,
  };
}

function getMainAlert(alerts: CollisionAlert[]) {
  // 위험도가 가장 높은 충돌 알림 하나만 배너 기준으로 사용.
  return alerts.reduce<CollisionAlert | null>((highest, alert) => {
    if (!highest) {
      return alert;
    }

    return alert.risk > highest.risk ? alert : highest;
  }, null);
}

// alert 한 건의 시각화에 필요한 좌표 묶음. SVG layer 와 label div 가 같은 데이터를 공유.
interface AlertGeometry {
  alert: CollisionAlert;
  c1: { x: number; y: number };
  c2: { x: number; y: number };
  point: { x: number; y: number } | null;
  color: string;
}

function buildAlertGeometries(
  alerts: CollisionAlert[],
  tracks: Track[],
): AlertGeometry[] {
  const result: AlertGeometry[] = [];
  for (const alert of alerts) {
    const [id1, id2] = alert.track_ids;
    const t1 = tracks.find((t) => t.track_id === id1);
    const t2 = tracks.find((t) => t.track_id === id2);
    // 트랙 둘 다 현재 프레임에 살아 있어야 거리선/충돌점을 그릴 수 있음.
    if (!t1 || !t2) continue;

    result.push({
      alert,
      c1: getTrackCenter(t1),
      c2: getTrackCenter(t2),
      point: getAlertPoint(alert),
      color: getRiskColor(alert.risk),
    });
  }
  return result;
}

export function DetectionOverlay({ selectedCameraId, latestFrame }: DetectionOverlayProps) {
  // 시각화 요소별 토글. 시연 중 화면 정돈을 위해 사용자가 끄고 켤 수 있도록.
  // default off — 깔끔한 영상이 기본이고, 필요할 때만 켜는 흐름.
  const [showDirection, setShowDirection] = useState(false);
  const [showRiskLines, setShowRiskLines] = useState(false);

  if (!isSelectedCameraFrame(latestFrame, selectedCameraId)) {
    return null;
  }

  if (!latestFrame) {
    return null;
  }

  const mainAlert = getMainAlert(latestFrame.alerts);
  const frameSize: FrameSize = latestFrame.frame_size ?? { w: 1920, h: 1080 };
  const alertGeometries = buildAlertGeometries(latestFrame.alerts, latestFrame.tracks);

  const frameMaxRisk = getFrameMaxRisk(latestFrame.alerts);
  const frameRiskColor = getRiskColor(frameMaxRisk);
  const alertOn = frameMaxRisk >= ALERT_THRESHOLD;

  return (
    <>
      {/* rendering 의 헤더 박스를 좌상단에 옮긴 형태. 테두리 색이 max risk 단계를 따라감. */}
      <div
        className="alert-header"
        style={{ borderColor: frameRiskColor }}
      >
        <div className="alert-header-title" style={{ color: frameRiskColor }}>
          Risk Score: {(frameMaxRisk * 100).toFixed(1)} / 100
        </div>
        <div className="alert-header-meta">
          Alert: <span style={{ color: frameRiskColor }}>{alertOn ? 'ON' : 'OFF'}</span>
          {'   '}threshold={Math.round(ALERT_THRESHOLD * 100)}
        </div>
      </div>

      {/* 시각화 토글 패널 — 정보 박스와 분리해서 controls 임을 시각적으로 구분. */}
      <div className="overlay-controls">
        <label className="overlay-control-toggle">
          <input
            type="checkbox"
            checked={showDirection}
            onChange={(e) => setShowDirection(e.target.checked)}
          />
          이동 방향 화살표
        </label>
        <label className="overlay-control-toggle">
          <input
            type="checkbox"
            checked={showRiskLines}
            onChange={(e) => setShowRiskLines(e.target.checked)}
          />
          Risk 거리선/라벨
        </label>
      </div>

      {latestFrame.tracks.map((track) => {
        const directionStyle = showDirection ? getDirectionStyle(track) : null;
        const trackRisk = getTrackMaxRisk(track, latestFrame.alerts);
        const borderColor = trackRisk > 0 ? getRiskColor(trackRisk) : null;
        const riskText = trackRisk > 0 ? ` · RS:${Math.round(trackRisk * 100)}` : '';

        return (
          <div
            key={track.track_id}
            className={getTrackClassName(track)}
            style={getBboxStyle(track, latestFrame, borderColor)}
          >
            <span className="bbox-label">
              {getTrackIcon(track)} {getTrackLabel(track)}
              {riskText}
            </span>

            {directionStyle && (
              <span className="bbox-direction-arrow" style={directionStyle} />
            )}
          </div>
        );
      })}

      {/* 충돌 위험 쌍별 거리선 + 예상 충돌점. SVG viewBox 를 영상 좌표계에 맞춤. */}
      {showRiskLines && alertGeometries.length > 0 && (
        <svg
          className="alert-svg-layer"
          viewBox={`0 0 ${frameSize.w} ${frameSize.h}`}
          preserveAspectRatio="none"
        >
          {alertGeometries.map((g, i) => (
            <g key={`alert-svg-${i}`}>
              <line
                x1={g.c1.x}
                y1={g.c1.y}
                x2={g.c2.x}
                y2={g.c2.y}
                stroke={g.color}
                strokeWidth={2.5}
                vectorEffect="non-scaling-stroke"
              />
              {g.point && (
                <circle
                  cx={g.point.x}
                  cy={g.point.y}
                  r={8}
                  fill={g.color}
                  stroke="#0f0f0f"
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                />
              )}
            </g>
          ))}
        </svg>
      )}

      {/* 충돌 라벨은 SVG 가 아닌 DOM div 로 — 폰트 크기를 화면 픽셀 단위로 고정하기 위해. */}
      {showRiskLines && alertGeometries.map((g, i) => {
        if (!g.point) return null;
        const ttcText =
          g.alert.ttc_seconds !== undefined && g.alert.ttc_seconds !== null
            ? `${g.alert.ttc_seconds.toFixed(2)}s`
            : 'N/A';
        return (
          <div
            key={`alert-label-${i}`}
            className="alert-label"
            style={{
              left: `${(g.point.x / frameSize.w) * 100}%`,
              top: `${(g.point.y / frameSize.h) * 100}%`,
              color: g.color,
              borderColor: g.color,
            }}
          >
            PAIR {g.alert.track_ids[0]}-{g.alert.track_ids[1]} · RS:
            {Math.round(g.alert.risk * 100)} · TTC:{ttcText}
          </div>
        );
      })}

      {mainAlert && <div className="danger-zone-beam" />}

      {mainAlert && (
        <div className="alert-overlay-banner">
          <div className="alert-icon">
            <PiSirenDuotone size={24} color="#fff8d2" />
          </div>
          충돌 위험 감지
        </div>
      )}
    </>
  );
}
