"""CV(등속도) 외삽으로 forklift 진행방향 reachable zone 시각화.

vx, vy는 외부(BoT-SORT 내부 STrack.mean)에서 받아서 사다리꼴 zone 그림.
포함 관계: 1초 안 ⊂ 2초 안 (큰 노랑 먼저, 작은 빨강 위에 덮음).
"""

import cv2
import numpy as np

# 시간(초)별 zone 색상 (BGR)
ZONE_COLORS = {
    1.0: (0, 0, 255),  # 빨강 — 1초 안
    2.0: (0, 255, 255),  # 노랑 — 1~2초 안
}


def draw_zones(frame, forklift_track, time_levels=(1.0, 2.0), fps=30, alpha=0.35):
    """forklift_track: {'cx', 'cy', 'vx', 'vy', 'bbox_w', 'bbox_h'} (vx, vy: px/frame)"""
    vx = forklift_track["vx"]
    vy = forklift_track["vy"]
    v_mag = (vx**2 + vy**2) ** 0.5

    # 정지·저속 시 zone 의미 없음
    if v_mag < 1.0:
        return

    cx = forklift_track["cx"]
    cy = forklift_track["cy"]
    bbox_w = forklift_track["bbox_w"]
    bbox_h = forklift_track["bbox_h"]

    ux, uy = vx / v_mag, vy / v_mag
    nx, ny = -uy, ux

    # 외삽 거리 cap — 화면 긴 변 이내 (vx, vy 일시 폭주 시에만 적용).
    # forklift bbox * N 으로 cap 하면 두 zone 이 동시에 cap 걸려서
    # 같은 끝점에 폭만 다른 모양으로 깨짐 → 화면 크기 기반으로 완화.
    max_extrap = max(frame.shape[0], frame.shape[1])

    # 시작점: bbox 가장자리
    edge_dist = (abs(ux) * bbox_w + abs(uy) * bbox_h) / 2
    start_x = cx + ux * edge_dist
    start_y = cy + uy * edge_dist

    # 측면 폭 — 시작 = 객체 측면의 1/4, 끝 = 1.5배 (부채꼴)
    start_side = (abs(uy) * bbox_w + abs(ux) * bbox_h) / 4
    end_side = start_side * 1.5
    max_t = max(time_levels)

    def side_at(t):
        return start_side + (end_side - start_side) * (t / max_t)

    overlay = frame.copy()

    # 큰 t(노랑) 먼저 → 작은 t(빨강) 위에 덮음
    for t in sorted(time_levels, reverse=True):
        extrap_dist = v_mag * t * fps
        capped_dist = min(extrap_dist, max_extrap)
        end_x = cx + ux * capped_dist
        end_y = cy + uy * capped_dist

        seg_len = ((end_x - start_x) ** 2 + (end_y - start_y) ** 2) ** 0.5
        if seg_len < 1:
            continue

        w_start = start_side
        w_end = side_at(t)

        pts = np.array(
            [
                [start_x + nx * w_start, start_y + ny * w_start],
                [start_x - nx * w_start, start_y - ny * w_start],
                [end_x - nx * w_end, end_y - ny * w_end],
                [end_x + nx * w_end, end_y + ny * w_end],
            ],
            dtype=np.int32,
        )

        color = ZONE_COLORS.get(t, (255, 255, 255))
        cv2.fillPoly(overlay, [pts], color)

    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
