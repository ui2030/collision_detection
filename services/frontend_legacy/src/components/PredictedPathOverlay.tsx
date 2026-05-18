// IMM/Linear 예측 경로 시각화 — Track.predicted_path 의 점들을 곡선으로 잇는다.
//
// 왜 별도 컴포넌트?
//   bbox/방향 화살표(현재 상태) 와 predicted_path(미래 예측) 는 서로 다른 책임.
//   토글 단일 지점 + 후속 확장(점선 패턴/투명도/시간 라벨) 단순화 목적.
//
// 사용처:
//   VideoPanel.tsx 의 기존 <svg> 안에 <g> 그룹으로 삽입한다. viewBox 공유.
//   토글 off 면 호출측이 아예 렌더 안 함.
//
// 좌표계:
//   bbox/predicted_path 모두 frame_size 기준 절대 픽셀 좌표 → 변환 없이 그대로 그림.
//   상위 <svg viewBox="0 0 W H"> 가 동일 좌표계.
//
// 시작점:
//   bbox 중심 (x + w/2, y + h/2). 박스 → 미래 경로 가 자연스럽게 이어짐.
//
// 미래 = 점선/반투명:
//   "현재 박스" 와 헷갈리지 않도록 strokeDasharray + opacity 로 *예측임을* 시각 신호.

import type { Track } from "../types/detection";

interface Props {
  tracks: Track[];
  // 트랙별 색상 정책은 호출측이 결정 (VideoPanel 의 class_name 기반 색과 일치시키기 위함).
  getColor: (track: Track) => string;
}

export function PredictedPathOverlay({ tracks, getColor }: Props) {
  return (
    <g className="predicted-path-overlay">
      {tracks.map((track) => {
        // 점선을 그리려면 점이 최소 1 개는 필요 (시작점 + 1 점 = 선분 1).
        // 0 개는 그릴 수 없으니 skip.
        if (track.predicted_path.length < 1) return null;

        const { x, y, width, height } = track.bbox;
        const startX = x + width / 2;
        const startY = y + height / 2;

        // polyline points: "x1,y1 x2,y2 x3,y3 ..." 형식.
        const points = [
          `${startX},${startY}`,
          ...track.predicted_path.map((p) => `${p.x},${p.y}`),
        ].join(" ");

        const color = getColor(track);

        return (
          <g key={`pred-${track.track_id}`}>
            <polyline
              points={points}
              fill="none"
              stroke={color}
              strokeWidth={2}
              strokeOpacity={0.65}
              // 점선 = 미래(가상)임을 시각적으로 구분.
              strokeDasharray="6 4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            {/* 마지막 예측 점에 작은 동그라미 — horizon 끝을 명시. */}
            {track.predicted_path.length > 0 && (() => {
              const last = track.predicted_path[track.predicted_path.length - 1];
              return (
                <circle
                  cx={last.x}
                  cy={last.y}
                  r={4}
                  fill={color}
                  fillOpacity={0.7}
                  stroke="white"
                  strokeWidth={1}
                />
              );
            })()}
          </g>
        );
      })}
    </g>
  );
}
