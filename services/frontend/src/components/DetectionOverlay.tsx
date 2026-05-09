// SVG 오버레이 — bbox + track ID + 진행방향 화살표 렌더링.
//
// SVG vs Canvas 선택 이유:
//   - 선언형: React state 변경 시 자연스럽게 re-render (Canvas 는 imperative redraw 필요).
//   - 텍스트 (track ID, class name) 가 깨끗하게 렌더 (Canvas fillText 는 안티에일리어싱 차이).
//   - 박스 < 100개 수준이면 SVG 성능 충분. 그 이상이면 Canvas / WebGL 검토.
//
// viewBox 트릭:
//   부모 (VideoView) 가 영상 크기와 같은 컨테이너로 stretch 시켜놨으므로,
//   SVG viewBox 를 영상 원본 해상도로 잡으면 좌표 변환 불필요.
//   preserveAspectRatio="none" 으로 영상이 늘어나도 박스도 같은 비율로 늘어남.
//
// 위험도 색상 매핑:
//   risk < 0.5 또는 undefined → 초록 (정상)
//   0.5 ≤ risk < 0.8         → 주황 (주의)
//   0.8 ≤ risk               → 빨강 (위험)
//   임계값은 운영 데이터 보고 튜닝 필요 — 현재는 가설.

import type { Track } from '../types/detection'

// 위험도 색상 — defs 로 미리 정의해서 marker (화살촉) 재사용.
const RISK_COLORS = {
  safe: '#2e7d32',     // green
  warning: '#f9a825',  // amber
  danger: '#c62828',   // red
} as const

function riskColor(risk: number | undefined): string {
  if (risk === undefined || risk < 0.5) return RISK_COLORS.safe
  if (risk < 0.8) return RISK_COLORS.warning
  return RISK_COLORS.danger
}

// 진행방향 화살표 시각적 강조 배율. vx/vy 가 너무 작아도 화살표가 보이도록.
// 운영 시 영상 fps / 해상도에 맞춰 조정 (예: 30fps + 1920x1080 → 4~6 정도가 적절).
const ARROW_SCALE = 8

const arrowMarkerId = (color: string) => `arrow-${color.replace('#', '')}`

interface DetectionOverlayProps {
  tracks: Track[]
  videoWidth: number
  videoHeight: number
}

export function DetectionOverlay({ tracks, videoWidth, videoHeight }: DetectionOverlayProps) {
  return (
    <svg
      viewBox={`0 0 ${videoWidth} ${videoHeight}`}
      preserveAspectRatio="none"
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        width: '100%',
        height: '100%',
        // 오버레이가 video 컨트롤 (재생/일시정지 등) 클릭을 막지 않도록.
        pointerEvents: 'none',
      }}
    >
      {/* 화살촉 marker 미리 정의 — 색상별로 한 번씩만. */}
      <defs>
        {Object.values(RISK_COLORS).map((color) => (
          <marker
            key={color}
            id={arrowMarkerId(color)}
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill={color} />
          </marker>
        ))}
      </defs>

      {tracks.map((track) => {
        const color = riskColor(track.risk)
        const { x, y, width, height } = track.bbox
        return (
          <g key={track.track_id}>
            {/* bounding box */}
            <rect
              x={x}
              y={y}
              width={width}
              height={height}
              fill="none"
              stroke={color}
              strokeWidth={2}
            />
            {/* 라벨 — track ID + class name. bbox 위쪽에 표시. */}
            <text
              x={x + 4}
              y={y - 6}
              fill={color}
              fontSize={14}
              fontWeight="bold"
              // 영상이 어둑할 때도 가독성 확보용 — 흰색 stroke 으로 윤곽.
              stroke="white"
              strokeWidth={0.5}
              paintOrder="stroke"
            >
              #{track.track_id} {track.class_name}
              {track.risk !== undefined && ` · ${Math.round(track.risk * 100)}%`}
            </text>
            {/* 진행방향 화살표 — 첫 프레임은 direction null 이라 skip. */}
            {track.direction && (
              <line
                x1={x + width / 2}
                y1={y + height / 2}
                x2={x + width / 2 + track.direction.vx * ARROW_SCALE}
                y2={y + height / 2 + track.direction.vy * ARROW_SCALE}
                stroke={color}
                strokeWidth={2}
                markerEnd={`url(#${arrowMarkerId(color)})`}
              />
            )}
          </g>
        )
      })}
    </svg>
  )
}
