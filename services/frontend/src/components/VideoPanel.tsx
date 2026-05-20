import { useState } from 'react'
import type { DetectionFrame, Track } from '../types/detection'
import { PredictedPathOverlay } from './PredictedPathOverlay'

interface Props {
  latestFrame: DetectionFrame | null
  connected: boolean
  hasAlert: boolean
  selectedCam: string
  streamUrl: string
}
// 영상 해상도는 latestFrame.frame_size 에서 직접 읽음 (inference 가 매 frame 동봉).
// frame_size 없으면 overlay 자체를 안 그림 — 잘못된 fallback 좌표계로 박스 어긋남 방지.

const CLASS_COLORS: Record<string, string> = {
  person: '#60a5fa',
  forklift: '#f59e0b',
}

function trackColor(cls: string): string {
  return CLASS_COLORS[cls] ?? '#a3e635'
}

// PredictedPathOverlay 에 전달할 색상 함수 — bbox 색과 곡선 색을 일치시켜
// "어느 트랙의 미래인지" 한눈에 인식 가능.
function trackColorForOverlay(track: Track): string {
  return trackColor(track.class_name)
}

export function VideoPanel({
  latestFrame,
  connected,
  hasAlert,
  selectedCam,
  streamUrl,
}: Props) {
  // 예측 경로 곡선 표시 토글 — 기본 off.
  // 운영자가 IMM 곡선 vs Linear 직선 차이를 시각 검증할 때만 켜는 옵션.
  // 기본 off 인 이유: 평시 시각 노이즈 회피 + 검출 박스에 집중.
  const [showPredictedPath, setShowPredictedPath] = useState(false)

  return (
    <div className="video-panel">
      <div className="video-panel__bar">
        <span className="video-panel__cam">{selectedCam}</span>
        <span className={`video-panel__ws video-panel__ws--${connected ? 'on' : 'off'}`}>
          {connected ? '● 실시간' : '○ 연결 끊김'}
        </span>
        {hasAlert && (
          <span className="video-panel__alert-badge">⚠ 충돌 위험 감지</span>
        )}
        {/* 예측 경로 토글 — 곡선 overlay on/off. label > input 패턴 = 라벨 클릭으로도 토글. */}
        <label className="video-panel__toggle">
          <input
            type="checkbox"
            checked={showPredictedPath}
            onChange={(e) => setShowPredictedPath(e.target.checked)}
          />
          예측 경로
        </label>
      </div>

      <div className="video-panel__content">
        <img
          key={streamUrl}
          src={streamUrl}
          alt="CCTV 스트림"
          className="video-panel__img"
          onError={(e) => {
            const img = e.target as HTMLImageElement
            img.style.display = 'none'
          }}
        />

        {/* frame_size 가 있을 때만 SVG overlay 렌더 — 좌표계 명확 */}
        {latestFrame?.frame_size && latestFrame.tracks.length > 0 && (
          <svg
            className="video-panel__overlay"
            viewBox={`0 0 ${latestFrame.frame_size.w} ${latestFrame.frame_size.h}`}
            preserveAspectRatio="xMidYMid meet"
          >
            {latestFrame.tracks.map(track => {
              const c = trackColor(track.class_name)
              const { x, y, width, height } = track.bbox
              const labelW = Math.min(width, 100)
              return (
                <g key={track.track_id}>
                  <rect
                    x={x} y={y} width={width} height={height}
                    fill="none" stroke={c} strokeWidth={2}
                  />
                  <rect
                    x={x} y={y - 18} width={labelW} height={16}
                    fill={c} fillOpacity={0.85} rx={2}
                  />
                  <text x={x + 4} y={y - 6} fill="#fff" fontSize={12} fontWeight={600}>
                    {track.class_name} #{track.track_id}
                  </text>
                  {track.direction && (
                    <line
                      x1={x + width / 2}
                      y1={y + height / 2}
                      x2={x + width / 2 + track.direction.vx * 12}
                      y2={y + height / 2 + track.direction.vy * 12}
                      stroke={c} strokeWidth={2.5} strokeLinecap="round"
                    />
                  )}
                </g>
              )
            })}

            {latestFrame.alerts.map((alert, i) =>
              alert.predicted_point ? (
                <text
                  key={i}
                  x={alert.predicted_point.x}
                  y={alert.predicted_point.y}
                  fontSize={28}
                  textAnchor="middle"
                  dominantBaseline="middle"
                >
                  ⚠
                </text>
              ) : null,
            )}

            {/* 예측 경로 곡선 — 토글 켜졌을 때만 렌더. bbox/화살표 위에 점선으로 겹쳐 그림. */}
            {showPredictedPath && (
              <PredictedPathOverlay
                tracks={latestFrame.tracks}
                getColor={trackColorForOverlay}
              />
            )}
          </svg>
        )}
      </div>
    </div>
  )
}
