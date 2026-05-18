"""점선 화살표 + breathing GPS pulse 시각화.

  forklift bbox ╌╌╌╌▶ ● ╌╌╌╌▶ ●  ◌  ◌  ◌  (호흡하듯 확장-수축하는 점선 동심원)
                      1초         2초

설계:
  - 마커 위치 = forklift bbox 가장자리 기준 → 1초 마커가 bbox 안에 안 들어감
  - 점선 촘촘 (dash 5 / gap 4) + 얇은 선
  - 색: vivid red / vivid amber (진한 형광)
  - 동심원 breathing — sin pulse 로 반경이 1→2→3→2→1 확장-수축 (ring 별 위상 약간 다름)
"""

import math

import cv2

# 진한 형광 (BGR)
ZONE_COLORS = {
    1.0: (50, 50, 255),  # vivid red — 1초 위급
    2.0: (50, 200, 255),  # vivid amber — 2초 경고
}
WHITE = (255, 255, 255)

# 사람 trajectory 색 (BGR) — cyan 톤, forklift 와 구분
PERSON_COLOR = (255, 200, 80)

# 애니메이션 위상 (module state). 매 draw_zones 호출마다 +8도 회전.
_anim_phase = [0]


def _draw_dashed_line(img, p1, p2, color, thickness, dash_len=5, gap_len=4):
    """점선 직선 — 짧은 dash + 짧은 gap (촘촘)."""
    x1, y1 = p1
    x2, y2 = p2
    dist = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    if dist < 1:
        return
    ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
    cycle = dash_len + gap_len
    s = 0.0
    while s < dist:
        e = min(s + dash_len, dist)
        sx, sy = int(x1 + ux * s), int(y1 + uy * s)
        ex, ey = int(x1 + ux * e), int(y1 + uy * e)
        cv2.line(img, (sx, sy), (ex, ey), color, thickness, cv2.LINE_AA)
        s += cycle


def _draw_arrow_head(img, tip, direction, size, color, thickness):
    """화살표 머리 (실선) — tip 에서 양옆 28도 꺾인 두 선."""
    ux, uy = direction
    angle = math.radians(28)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    lx = tip[0] + size * (-ux * cos_a + uy * sin_a)
    ly = tip[1] + size * (-ux * sin_a - uy * cos_a)
    rx = tip[0] + size * (-ux * cos_a - uy * sin_a)
    ry = tip[1] + size * (ux * sin_a - uy * cos_a)
    cv2.line(img, tip, (int(lx), int(ly)), color, thickness, cv2.LINE_AA)
    cv2.line(img, tip, (int(rx), int(ry)), color, thickness, cv2.LINE_AA)


def _draw_dashed_circle(img, center, radius, color, thickness, dash_deg=6, gap_deg=4, phase=0):
    """점선 원 — 촘촘한 호 segment 반복. phase 로 회전."""
    if radius < 2:
        return
    cycle = dash_deg + gap_deg
    start = phase % cycle
    while start < 360:
        end = min(start + dash_deg, 360)
        cv2.ellipse(
            img,
            center,
            (radius, radius),
            0,
            start,
            end,
            color,
            thickness,
            cv2.LINE_AA,
        )
        start += cycle


def draw_zones(frame, forklift_track, time_levels=(1.0, 2.0), fps=30, alpha=0.9):
    """forklift_track: {'cx', 'cy', 'vx', 'vy', 'bbox_w', 'bbox_h'} (vx, vy: px/frame)"""
    _anim_phase[0] = (_anim_phase[0] + 8) % 360
    phase = _anim_phase[0]

    vx = forklift_track["vx"]
    vy = forklift_track["vy"]
    v_mag = (vx**2 + vy**2) ** 0.5
    if v_mag < 1.0:
        return

    cx = forklift_track["cx"]
    cy = forklift_track["cy"]
    bbox_w = forklift_track["bbox_w"]
    bbox_h = forklift_track["bbox_h"]

    ux, uy = vx / v_mag, vy / v_mag

    max_extrap = max(frame.shape[0], frame.shape[1])

    # 두께·크기 — 더 얇고 작게
    short_side = min(frame.shape[0], frame.shape[1])
    line_thickness = max(int(short_side * 0.003), 2)
    head_size = max(int(short_side * 0.018), 10)
    marker_radius = max(int(min(bbox_w, bbox_h) * 0.07), 4)

    overlay = frame.copy()

    # bbox 진행방향 가장자리 (마커 위치 기준 = 가장자리 + center_dist)
    edge_dist = (abs(ux) * bbox_w + abs(uy) * bbox_h) / 2
    bbox_edge_x = cx + ux * edge_dist
    bbox_edge_y = cy + uy * edge_dist

    anchor_x = bbox_edge_x
    anchor_y = bbox_edge_y

    sorted_t = sorted(time_levels)
    max_t = max(sorted_t)

    for t in sorted_t:
        # 마커 위치 = bbox 가장자리 + center_dist
        # (forklift 중심 기준이면 느린 forklift 의 1초 마커가 bbox 안에 들어감)
        center_dist = min(v_mag * t * fps, max_extrap)
        marker_cx = bbox_edge_x + ux * center_dist
        marker_cy = bbox_edge_y + uy * center_dist
        color = ZONE_COLORS.get(t, WHITE)

        # 화살표 끝 = 마커 가장자리 직전
        arrow_tip_x = marker_cx - ux * marker_radius
        arrow_tip_y = marker_cy - uy * marker_radius

        # [1] 점선 화살표 (촘촘)
        _draw_dashed_line(
            overlay,
            (int(anchor_x), int(anchor_y)),
            (int(arrow_tip_x), int(arrow_tip_y)),
            color,
            line_thickness,
        )
        # [2] 화살표 머리 (실선)
        _draw_arrow_head(
            overlay,
            (int(arrow_tip_x), int(arrow_tip_y)),
            (ux, uy),
            head_size,
            color,
            line_thickness,
        )
        # [3] 마커 점 (작은 채운 원)
        cv2.circle(
            overlay,
            (int(marker_cx), int(marker_cy)),
            marker_radius,
            color,
            -1,
            cv2.LINE_AA,
        )

        # [4] 가장 먼 마커 주변 GPS pulse — breathing 동심원
        if t == max_t:
            for ring_i in range(3):
                # 베이스 반경 (마커의 2, 4, 6배) — ring 간격 넓게
                base_r = marker_radius * (2 + ring_i * 2)
                # breathing: sin pulse 로 ±25% 변화. ring 별 위상 약간 다름.
                pulse = math.sin(math.radians(phase * 2 + ring_i * 40))
                ring_r = int(base_r * (1 + 0.25 * pulse))
                # 점선 자체도 회전 (위상 다르게)
                ring_phase = (phase + ring_i * 60) % 360
                _draw_dashed_circle(
                    overlay,
                    (int(marker_cx), int(marker_cy)),
                    ring_r,
                    color,
                    max(line_thickness - 1, 1),
                    dash_deg=6,
                    gap_deg=4,
                    phase=ring_phase,
                )

        # 다음 anchor = 이번 마커 먼 쪽 가장자리
        anchor_x = marker_cx + ux * marker_radius
        anchor_y = marker_cy + uy * marker_radius

    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)


def draw_person_arrow(frame, person_track, t_sec=2.0, fps=30, alpha=0.85):
    """사람 진행방향 화살표 — 점선만 (GPS pulse·마커 X, forklift 보다 단순).

    person_track: {'cx', 'cy', 'vx', 'vy', 'bbox_w', 'bbox_h'} (vx, vy: px/frame)
    t_sec: 외삽 시간 (초). 기본 2초.
    """
    vx = person_track["vx"]
    vy = person_track["vy"]
    v_mag = (vx**2 + vy**2) ** 0.5
    if v_mag < 1.0:
        return

    cx = person_track["cx"]
    cy = person_track["cy"]
    bbox_w = person_track["bbox_w"]
    bbox_h = person_track["bbox_h"]

    ux, uy = vx / v_mag, vy / v_mag

    # 시작점 = bbox 진행방향 가장자리
    edge_dist = (abs(ux) * bbox_w + abs(uy) * bbox_h) / 2
    start_x = cx + ux * edge_dist
    start_y = cy + uy * edge_dist

    # 끝점 = t_sec 후 위치 (cap 적용)
    max_extrap = max(frame.shape[0], frame.shape[1])
    end_dist = min(v_mag * t_sec * fps, max_extrap)
    end_x = start_x + ux * end_dist
    end_y = start_y + uy * end_dist

    short_side = min(frame.shape[0], frame.shape[1])
    line_thickness = max(int(short_side * 0.003), 2)
    head_size = max(int(short_side * 0.018), 10)

    overlay = frame.copy()

    # 점선 화살표
    _draw_dashed_line(
        overlay,
        (int(start_x), int(start_y)),
        (int(end_x), int(end_y)),
        PERSON_COLOR,
        line_thickness,
    )
    _draw_arrow_head(
        overlay,
        (int(end_x), int(end_y)),
        (ux, uy),
        head_size,
        PERSON_COLOR,
        line_thickness,
    )

    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
