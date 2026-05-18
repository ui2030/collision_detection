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


# ──────────────────────────── CPA + 충돌 알람 (Phase 1b) ─────────────────────────────

# 알람 색 (BGR)
ALERT_RED = (50, 50, 255)  # vivid red — 위급 강조
ALERT_BG = (30, 30, 30)  # 어두운 회색 — 알람 박스 배경


def compute_cpa(forklift, person, fps, ttc_max_sec=3.0, dist_safety_px=60):
    """두 객체의 CPA (Closest Point of Approach) 계산 — 자율주행 표준.

    forklift, person: {'id', 'cx', 'cy', 'vx', 'vy', 'w', 'h'} (vx, vy: px/frame)
    fps: 영상 fps
    ttc_max_sec: 충돌 판정 TTC 임계 (초). 이보다 멀면 무시.
    dist_safety_px: 두 객체 반경 합에 추가할 안전 마진 (px).

    Returns:
        충돌 위험 시 dict {fk_id, ps_id, ttc_sec, collision_x, collision_y, distance}
        아니면 None
    """
    # 상대 위치 + 상대 속도
    rx = forklift["cx"] - person["cx"]
    ry = forklift["cy"] - person["cy"]
    vx = forklift["vx"] - person["vx"]
    vy = forklift["vy"] - person["vy"]

    v_dot_v = vx * vx + vy * vy
    if v_dot_v < 1e-6:
        return None  # 상대 속도 ≈ 0 (평행 운동) → CPA 정의 불가

    # 가장 가까워지는 시점 (frame 단위)
    t_cpa = -(rx * vx + ry * vy) / v_dot_v
    if t_cpa <= 0:
        return None  # 과거 — 이미 멀어지는 중

    ttc_sec = t_cpa / fps
    if ttc_sec > ttc_max_sec:
        return None  # 너무 먼 미래

    # CPA 시점의 상대 위치 → 최소 거리
    r_cpa_x = rx + vx * t_cpa
    r_cpa_y = ry + vy * t_cpa
    d_cpa = (r_cpa_x**2 + r_cpa_y**2) ** 0.5

    # 충돌 임계 거리 = 두 객체 짧은 변 절반 합 + 안전 마진
    fk_radius = min(forklift["w"], forklift["h"]) / 2
    ps_radius = min(person["w"], person["h"]) / 2
    collision_threshold = fk_radius + ps_radius + dist_safety_px

    if d_cpa > collision_threshold:
        return None  # CPA 시점에도 충분히 떨어져 있음

    # 충돌 지점 = forklift 의 CPA 시점 위치 (대표값)
    collision_x = int(forklift["cx"] + forklift["vx"] * t_cpa)
    collision_y = int(forklift["cy"] + forklift["vy"] * t_cpa)

    return {
        "fk_id": forklift["id"],
        "ps_id": person["id"],
        "ttc_sec": ttc_sec,
        "collision_x": collision_x,
        "collision_y": collision_y,
        "distance": d_cpa,
    }


def compute_zone_overlap(
    forklift, person, fps, time_levels=(0.5, 1.0, 1.5, 2.0, 2.5, 3.0), dist_safety_px=50
):
    """forklift 의 미래 zone (1·2초 후 위치) 안에 person 이 있는지 판정.

    CPA 가 못 잡는 케이스 보완 — 정지·저속 person 옆을 forklift 가 지나가는 경우.
    person 의 현재 위치 기준 (person 미래 운동은 CPA 가 담당).

    가장 가까운 t (1초 → 2초 순) 부터 체크해서 첫 충돌 반환.

    Returns:
        충돌 시 dict {fk_id, ps_id, ttc_sec, collision_x, collision_y, distance}
        아니면 None
    """
    fk_radius = min(forklift["w"], forklift["h"]) / 2
    ps_radius = min(person["w"], person["h"]) / 2
    threshold = fk_radius + ps_radius + dist_safety_px

    for t_sec in sorted(time_levels):
        fk_fx = forklift["cx"] + forklift["vx"] * t_sec * fps
        fk_fy = forklift["cy"] + forklift["vy"] * t_sec * fps
        dx = fk_fx - person["cx"]
        dy = fk_fy - person["cy"]
        d = (dx * dx + dy * dy) ** 0.5
        if d < threshold:
            return {
                "fk_id": forklift["id"],
                "ps_id": person["id"],
                "ttc_sec": t_sec,
                "collision_x": int(fk_fx),
                "collision_y": int(fk_fy),
                "distance": d,
            }
    return None


def draw_collision_alert(frame, collision, alpha=0.85):
    """충돌 위험 알람 — 충돌 지점 X 마커 + 하단 알람 박스."""
    h, w = frame.shape[:2]
    short_side = min(h, w)

    # [1] 충돌 지점 X 마커 (vivid red, 두꺼운 선)
    cx, cy = collision["collision_x"], collision["collision_y"]
    marker_size = max(int(short_side * 0.025), 14)
    marker_thickness = max(int(short_side * 0.005), 4)
    cv2.line(
        frame,
        (cx - marker_size, cy - marker_size),
        (cx + marker_size, cy + marker_size),
        ALERT_RED,
        marker_thickness,
        cv2.LINE_AA,
    )
    cv2.line(
        frame,
        (cx - marker_size, cy + marker_size),
        (cx + marker_size, cy - marker_size),
        ALERT_RED,
        marker_thickness,
        cv2.LINE_AA,
    )

    # [2] 하단 알람 박스 (반투명 배경 + 빨강 외곽선 + 텍스트)
    # cv2.putText 는 한글 미지원 → 영문 사용
    text = (
        f"!! COLLISION WARNING !!  "
        f"FKL #{collision['fk_id']} <-> P #{collision['ps_id']}  "
        f"TTC {collision['ttc_sec']:.1f}s"
    )
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = max(short_side * 0.0011, 0.6)
    font_thickness = max(int(short_side * 0.0025), 2)

    (tw, th), baseline = cv2.getTextSize(text, font, font_scale, font_thickness)
    pad = max(int(short_side * 0.018), 12)
    box_x1 = max((w - tw) // 2 - pad, 5)
    box_x2 = min(box_x1 + tw + 2 * pad, w - 5)
    box_y2 = h - pad
    box_y1 = box_y2 - th - 2 * pad

    overlay = frame.copy()
    cv2.rectangle(overlay, (box_x1, box_y1), (box_x2, box_y2), ALERT_BG, -1)
    cv2.rectangle(overlay, (box_x1, box_y1), (box_x2, box_y2), ALERT_RED, 2, cv2.LINE_AA)
    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)

    cv2.putText(
        frame,
        text,
        (box_x1 + pad, box_y2 - pad),
        font,
        font_scale,
        ALERT_RED,
        font_thickness,
        cv2.LINE_AA,
    )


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
