// 위험 구역 히트맵 — 구역별 위험도 시각화 (SVG 그리드).
//
// 데이터 소스: GET /zones (useZones, 15s 폴링)
//
// 각 구역(정문 통로 / 창고 입구 / 작업장 A / 작업장 B)의 위험 레벨에 따라
// 색상 강도로 표현. 영상 내 픽셀 좌표가 아닌 "도면상 어느 구역이 위험한가"
// 를 나타내는 공간 위험도 뷰.
//
// 위험 레벨 → 색상:
//   긴급 → #ef4444 (빨강), 위험 → #f97316 (주황)
//   주의 → #f59e0b (노랑), 정상 → #22c55e (초록)

import { useZones } from '../hooks/useSystem'
import type { ZoneRiskLevel } from '../types/api'

const LEVEL_COLOR: Record<ZoneRiskLevel, string> = {
  긴급: '#ef4444',
  위험: '#f97316',
  주의: '#f59e0b',
  정상: '#22c55e',
}

const LEVEL_OPACITY: Record<ZoneRiskLevel, number> = {
  긴급: 0.85,
  위험: 0.65,
  주의: 0.45,
  정상: 0.2,
}

// 4개 구역을 2×2 그리드로 배치 (도면 느낌)
const ZONE_GRID = [
  { col: 0, row: 0 },  // zone-01: 정문 통로 (좌상)
  { col: 1, row: 0 },  // zone-02: 창고 입구 (우상)
  { col: 0, row: 1 },  // zone-03: 작업장 A (좌하)
  { col: 1, row: 1 },  // zone-04: 작업장 B (우하)
]

const CELL_W = 72
const CELL_H = 52
const GAP = 4
const PAD = 6

export function HeatmapView() {
  const { data, loading } = useZones()

  const zones = data?.zones ?? []

  return (
    <div className="heatmap-view">
      <h3 className="widget-title">위험 구역 현황</h3>
      {loading && !data && <p className="loading-msg">로딩 중...</p>}
      <svg
        viewBox={`0 0 ${PAD * 2 + CELL_W * 2 + GAP} ${PAD * 2 + CELL_H * 2 + GAP}`}
        className="heatmap-svg"
      >
        {zones.map((zone, i) => {
          const pos = ZONE_GRID[i] ?? { col: i % 2, row: Math.floor(i / 2) }
          const x = PAD + pos.col * (CELL_W + GAP)
          const y = PAD + pos.row * (CELL_H + GAP)
          const color = LEVEL_COLOR[zone.level]
          const opacity = LEVEL_OPACITY[zone.level]

          return (
            <g key={zone.id}>
              <rect x={x} y={y} width={CELL_W} height={CELL_H} rx="4"
                fill={color} opacity={opacity} />
              <rect x={x} y={y} width={CELL_W} height={CELL_H} rx="4"
                fill="none" stroke={color} strokeWidth="1" opacity="0.6" />
              {/* 구역명 */}
              <text x={x + CELL_W / 2} y={y + CELL_H / 2 - 8}
                textAnchor="middle" fontSize="9" fontWeight="600" fill="#f3f4f6">
                {zone.name}
              </text>
              {/* 위험 레벨 배지 */}
              <text x={x + CELL_W / 2} y={y + CELL_H / 2 + 6}
                textAnchor="middle" fontSize="11" fontWeight="bold" fill={color}
                style={{ filter: 'brightness(1.4)' }}>
                {zone.level}
              </text>
              {/* 이벤트 건수 */}
              <text x={x + CELL_W / 2} y={y + CELL_H / 2 + 18}
                textAnchor="middle" fontSize="8" fill="#d1d5db">
                {zone.event_count}건
              </text>
            </g>
          )
        })}
        {/* 구역 데이터 없을 때 */}
        {zones.length === 0 && !loading && (
          <text
            x={(PAD * 2 + CELL_W * 2 + GAP) / 2}
            y={(PAD * 2 + CELL_H * 2 + GAP) / 2}
            textAnchor="middle" fontSize="9" fill="#6b7280"
          >
            구역 데이터 없음
          </text>
        )}
      </svg>
    </div>
  )
}
