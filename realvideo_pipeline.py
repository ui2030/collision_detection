"""End-to-end real-video collision-prediction demo with the dashboard CCTV
overlay style requested by the instructor mockup:
  - FKL_xxx / P_xxxx multi-line labels
  - solid-blue actual path + dashed-blue 2.5 s predicted path
  - red filled "위험 영역" polygon in front of moving forklifts
  - ✕ collision-prediction point
  - bottom-right "충돌 위험!" panel with TTC + Risk Score
  - top-left 4-item legend, top-right CAM label / time

Stack: YOLO (Ultralytics) for detection, Deep SORT (deep-sort-realtime)
for persistent ID tracking — one tracker per class to avoid ID collision.
"""
from __future__ import annotations

import argparse
import math
import shutil
import subprocess
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

PERSON_CLASS_NAMES = {"person"}
FORKLIFT_CLASS_NAMES = {"forklift", "fork lift", "fork-lift"}

REACTION_S = 1.0
BRAKE_DECEL = 1.5
MIN_R = 1.5
HORIZONS = (1.0, 2.0, 3.0)
PRED_T = 2.5  # seconds for path prediction & danger zone

KFONT = r"C:\Windows\Fonts\malgun.ttf"
KFONT_BD = r"C:\Windows\Fonts\malgunbd.ttf"

# RGB colors (traffic-light palette)
COLOR_SAFE = (34, 197, 94)        # green: 안전
COLOR_CAUTION = (251, 146, 60)    # orange: 주의
COLOR_DANGER = (239, 68, 68)      # red: 위험 (≤3s 충돌 예측)
COLOR_TRAJ = (96, 165, 250)
COLOR_DANGER_ZONE = (239, 68, 68)
COLOR_CROSS = (239, 68, 68)
COLOR_PANEL = (15, 23, 42)
COLOR_TEXT = (226, 232, 240)
COLOR_TEXT_DIM = (148, 163, 184)


def status_color(status: str):
    return {"safe": COLOR_SAFE, "caution": COLOR_CAUTION, "danger": COLOR_DANGER}.get(status, COLOR_SAFE)


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    p = KFONT_BD if bold else KFONT
    if Path(p).exists():
        return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def load_model(weights: str):
    from ultralytics import YOLO
    return YOLO(weights)


def class_role(name: str) -> str | None:
    n = name.lower()
    if n in PERSON_CLASS_NAMES:
        return "person"
    if n in FORKLIFT_CLASS_NAMES:
        return "forklift"
    return None


def pseudo_meter_per_px(y_pixel: float, img_h: int) -> float:
    return max(0.05, (img_h - y_pixel) / img_h)


def adaptive_radius(v: float) -> float:
    v = max(0.0, v)
    return MIN_R + REACTION_S * v + (v ** 2) / (2 * BRAKE_DECEL)


def predict_distance(p1, p2, v1, v2, T):
    fx = (p1[0] + v1[0] * T) - (p2[0] + v2[0] * T)
    fy = (p1[1] + v1[1] * T) - (p2[1] + v2[1] * T)
    return math.hypot(fx, fy)


def pair_key(ap: dict) -> tuple:
    if ap["kind"] == "fk-fk":
        lo, hi = sorted((ap["a_id"], ap["b_id"]))
        return ap["kind"], lo, hi
    return ap["kind"], ap["a_id"], ap["b_id"]


def confirm_alarm(ap: dict, history: dict, frame_idx: int,
                  window_frames: int, min_hits: int) -> bool:
    frames = history[pair_key(ap)]
    frames.append(frame_idx)
    while frames and frame_idx - frames[0] >= window_frames:
        frames.popleft()
    ap["confirm_hits"] = len(frames)
    ap["confirm_window"] = window_frames
    return len(frames) >= min_hits


def h264_reencode_in_place(path: Path) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    tmp = path.with_name(f"{path.stem}.h264.tmp{path.suffix}")
    cmd = [
        ffmpeg, "-y", "-i", str(path),
        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-an", str(tmp),
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        tmp.replace(path)
        return True
    except Exception:
        if tmp.exists():
            tmp.unlink()
        return False


# ── CLAHE preprocessor (LAB-L channel) ──
# Equalizes brightness/contrast adaptively; helps YOLO on dim warehouse CCTV.
# Re-uses the same CLAHE instance (cheaper than recreating per-frame).
_CLAHE = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))


def apply_clahe(frame_bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l2 = _CLAHE.apply(l)
    return cv2.cvtColor(cv2.merge((l2, a, b)), cv2.COLOR_LAB2BGR)


def remove_privacy_masks(frame_bgr: np.ndarray,
                         dark_thresh: int = 28,
                         min_area: int = 150,
                         max_area: int = 6000,
                         circularity_min: float = 0.55) -> np.ndarray:
    """Detect roughly circular near-black blobs (LiveLeak-style privacy
    masks on workers' faces) and inpaint them away.

    Why: keremberke yolov8s-forklift was trained on Roboflow forklift
    images with visible operator. Black circles on the operator's head
    fall outside the learned distribution and partially break forklift
    confidence/bbox regression. Inpainting restores a plausible texture so
    the operator silhouette looks closer to training data.

    Detection rule: very dark connected components within an area window,
    with circularity (4πA / P²) ≥ circularity_min — circles only, not
    elongated shadows or tall dark cabinets."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    _, dark = cv2.threshold(gray, dark_thresh, 255, cv2.THRESH_BINARY_INV)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, kernel)

    n, labels, stats, _ = cv2.connectedComponentsWithStats(dark, 8)
    final = np.zeros_like(dark)
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < min_area or area > max_area:
            continue
        # circularity from contour perimeter
        comp_mask = (labels == i).astype(np.uint8) * 255
        contours, _ = cv2.findContours(comp_mask, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_NONE)
        if not contours:
            continue
        peri = cv2.arcLength(contours[0], True)
        if peri < 1:
            continue
        circ = 4.0 * math.pi * area / (peri * peri)
        if circ >= circularity_min:
            final[labels == i] = 255

    if final.sum() == 0:
        return frame_bgr
    # Dilate so inpaint has slight margin around each blob.
    final = cv2.dilate(final, cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (5, 5)), iterations=2)
    return cv2.inpaint(frame_bgr, final, 3, cv2.INPAINT_TELEA)


def windowed_velocity(history, fps, window_frames=8, max_mag=60.0):
    """Median-of-pairwise-velocities over recent frames.
    More robust than first-vs-last finite difference: a single spike from
    track-id re-acquisition or detector hop only contaminates one pairwise
    velocity, so the median rejects it. Also caps magnitude at max_mag
    px/s — anything above is physically impossible indoors and almost
    certainly a tracker error."""
    if len(history) < 2:
        return 0.0, 0.0
    recent = list(history)[-window_frames:]
    if len(recent) < 2:
        return 0.0, 0.0
    pairs = []
    for i in range(len(recent) - 1):
        f0, x0, y0 = recent[i]
        f1, x1, y1 = recent[i + 1]
        dt = max((f1 - f0) / fps, 1e-3)
        vx = (x1 - x0) / dt
        vy = (y1 - y0) / dt
        pairs.append((math.hypot(vx, vy), vx, vy))
    pairs.sort()
    mid = pairs[len(pairs) // 2]
    vx, vy = mid[1], mid[2]
    mag = math.hypot(vx, vy)
    if mag > max_mag:
        scale = max_mag / mag
        vx *= scale; vy *= scale
    return vx, vy


def is_likely_forklift_box(x1, y1, x2, y2, w_img, h_img,
                           max_aspect=1.8, max_area_frac=0.30,
                           min_area=200) -> bool:
    """Heuristic: drop bboxes that are too tall+narrow (rack columns), too
    small, or covering most of the frame — common keremberke FP modes."""
    bw = x2 - x1; bh = y2 - y1
    if bw < 10 or bh < 10:
        return False
    if bh / max(1.0, bw) > max_aspect:
        return False
    if bw * bh > max_area_frac * w_img * h_img:
        return False
    if bw * bh < min_area:
        return False
    return True


def is_static_track(history, fps, min_seconds=1.5, max_radius_px=30.0) -> bool:
    """A track whose center never moves further than max_radius_px from its
    first observed position — treat as stationary false-positive. Using
    distance-from-anchor (not range) makes this robust to bbox jitter that
    would otherwise inflate the apparent motion."""
    need = max(3, int(fps * min_seconds))
    if len(history) < need:
        return False
    _, x0, y0 = history[0]
    max_d = 0.0
    for _, x, y in history:
        d = math.hypot(x - x0, y - y0)
        if d > max_d:
            max_d = d
            if max_d >= max_radius_px:
                return False
    return True


def is_meaningfully_moving(history, fps,
                           min_speed_px_s: float = 8.0,
                           min_history_frames: int = 5,
                           window_frames: int = 15) -> bool:
    """True when the track is currently moving above min_speed_px_s
    (≈ 0.5 km/h at default scale). Uses a longer window for direction
    stability. Hides stationary props the user explicitly does not want
    visible — they neither render nor enter alarm pairing."""
    if len(history) < min_history_frames:
        return False
    vx, vy = windowed_velocity(history, fps, window_frames=window_frames)
    return math.hypot(vx, vy) >= min_speed_px_s


def draw_dashed(draw: ImageDraw.ImageDraw, p1, p2, color, width=2, dash=10, gap=6):
    x1, y1 = p1; x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 1:
        return
    ux, uy = dx / L, dy / L
    d = 0.0
    drawing = True
    rgba = color + (255,) if len(color) == 3 else color
    while d < L:
        seg = dash if drawing else gap
        nd = min(L, d + seg)
        if drawing:
            draw.line([(x1 + ux * d, y1 + uy * d),
                       (x1 + ux * nd, y1 + uy * nd)], fill=rgba, width=width)
        d = nd
        drawing = not drawing


def draw_arrow_head(draw, p_from, p_to, color, size=10):
    x1, y1 = p_from; x2, y2 = p_to
    angle = math.atan2(y2 - y1, x2 - x1)
    a1 = angle + math.radians(150); a2 = angle - math.radians(150)
    pts = [(x2, y2),
           (x2 + size * math.cos(a1), y2 + size * math.sin(a1)),
           (x2 + size * math.cos(a2), y2 + size * math.sin(a2))]
    draw.polygon(pts, fill=color + (255,))


def draw_x_marker(draw, center, size=18, color=(239, 68, 68), width=4):
    cx, cy = center
    s = size / 2
    draw.line([(cx - s, cy - s), (cx + s, cy + s)], fill=color + (255,), width=width)
    draw.line([(cx + s, cy - s), (cx - s, cy + s)], fill=color + (255,), width=width)


def danger_polygon(anchor_px, v_px, T=PRED_T, half_w_near=28,
                   half_w_far_min=70, half_w_far_per_speed=6, max_len=320):
    cx, cy = anchor_px
    vx, vy = v_px
    v_mag = math.hypot(vx, vy)
    if v_mag < 5:
        return None
    ux, uy = vx / v_mag, vy / v_mag
    L = min(v_mag * T, max_len)
    half_w_far = half_w_far_min + min(120, v_mag * half_w_far_per_speed * 0.05)
    px, py = -uy, ux
    near_l = (cx - px * half_w_near, cy - py * half_w_near)
    near_r = (cx + px * half_w_near, cy + py * half_w_near)
    far_c = (cx + ux * L, cy + uy * L)
    far_l = (far_c[0] - px * half_w_far, far_c[1] - py * half_w_far)
    far_r = (far_c[0] + px * half_w_far, far_c[1] + py * half_w_far)
    return [near_l, near_r, far_r, far_l]


def annotate_dashboard(
    frame_bgr: np.ndarray,
    per_track_state: dict,
    alarm_pairs: list[dict],
    track_pix_history: dict,
    track_status: dict,
    persistent_alarm: dict | None,
    frame_idx: int, fps: float, w: int, h: int,
    cam_label: str, scale_speed_kmh: float,
) -> np.ndarray:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil = Image.fromarray(rgb)
    draw = ImageDraw.Draw(pil, "RGBA")

    f_lbl_id = get_font(12, bold=True)
    f_lbl = get_font(11)
    f_zone = get_font(16, bold=True)
    f_legend_title = get_font(12, bold=True)
    f_legend = get_font(11)
    f_cam = get_font(14, bold=True)
    f_alarm_t = get_font(16, bold=True)
    f_alarm_b = get_font(12, bold=True)
    f_alarm_s = get_font(11)
    f_time = get_font(13, bold=True)
    header_h_offset = 0  # no top header bar anymore

    # ── 1. danger zones — drawn for EVERY moving forklift, persistently ──
    for tid, st in per_track_state.items():
        if st["role"] != "forklift":
            continue
        poly = danger_polygon(st["anchor_floor"], st["v_px"])
        if poly is None:
            continue
        draw.polygon(poly, fill=COLOR_DANGER_ZONE + (75,))
        for i in range(len(poly)):
            draw_dashed(draw, poly[i], poly[(i + 1) % len(poly)],
                        COLOR_DANGER_ZONE, width=2, dash=8, gap=5)
        cx_p = sum(p[0] for p in poly) / 4
        cy_p = sum(p[1] for p in poly) / 4
        txt = "위험 영역"
        bb = draw.textbbox((0, 0), txt, font=f_zone)
        tw = bb[2] - bb[0]; th = bb[3] - bb[1]
        draw.text((cx_p - tw / 2, cy_p - th / 2), txt,
                  font=f_zone, fill=COLOR_DANGER_ZONE + (255,))

    # ── 2. trajectory history (solid blue) + prediction (dashed blue) ──
    # Arrow is ALWAYS rendered for tracks that have a known direction
    # (EWMA cached). For currently-stopped forklifts the arrow uses the
    # last-known direction with a fixed display length so the user can
    # always tell which way the forklift is/was facing.
    for tid, st in per_track_state.items():
        history = list(track_pix_history.get(tid, []))
        if len(history) >= 2:
            pts = [(h2[1], h2[2]) for h2 in history[-30:]]
            for i in range(len(pts) - 1):
                draw.line([pts[i], pts[i + 1]],
                          fill=COLOR_TRAJ + (200,), width=2)
        v_px = st["v_px"]
        v_mag = math.hypot(*v_px)
        last_dir = st.get("direction_unit")
        if v_mag > 5:
            # currently moving — arrow length proportional to predicted distance
            cx, cy = st["anchor_floor"]
            ex = cx + v_px[0] * PRED_T
            ey = cy + v_px[1] * PRED_T
            draw_dashed(draw, (cx, cy), (ex, ey), COLOR_TRAJ,
                        width=2, dash=9, gap=5)
            draw_arrow_head(draw, (cx, cy), (ex, ey), COLOR_TRAJ, size=8)
        elif last_dir is not None:
            # stopped but we know which way it last faced — show short arrow
            cx, cy = st["anchor_floor"]
            ux, uy = last_dir
            ARROW_LEN = 50.0
            ex = cx + ux * ARROW_LEN
            ey = cy + uy * ARROW_LEN
            draw_dashed(draw, (cx, cy), (ex, ey), COLOR_TRAJ,
                        width=2, dash=6, gap=4)
            draw_arrow_head(draw, (cx, cy), (ex, ey), COLOR_TRAJ, size=7)

    # ── 2.5 distance score per alarm pair (label between the two anchors) ──
    drawn_dist = set()
    for ap in alarm_pairs:
        key = tuple(sorted((ap.get("a_id", ap["fk_id"]),
                            ap.get("b_id", ap["ps_id"]))))
        if key in drawn_dist:
            continue
        drawn_dist.add(key)
        ax, ay = ap["fk_pix"]; bx, by = ap["ps_pix"]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        # connecting line so the eye follows from one bbox to the other
        draw_dashed(draw, (ax, ay), (bx, by),
                    COLOR_TEXT_DIM, width=1, dash=6, gap=4)
        dist_txt = f"{ap['dist_m']:.1f} (proxy)"
        bb = draw.textbbox((0, 0), dist_txt, font=f_alarm_b)
        tw = bb[2] - bb[0]; th = bb[3] - bb[1]
        pad = 5
        draw.rounded_rectangle(
            [mx - tw / 2 - pad, my - th / 2 - pad,
             mx + tw / 2 + pad, my + th / 2 + pad],
            radius=4, fill=(15, 23, 42, 220),
            outline=COLOR_DANGER + (255,), width=1)
        draw.text((mx - tw / 2, my - th / 2 - 2), dist_txt,
                  font=f_alarm_b, fill=COLOR_TEXT + (255,))

    # ── 3. collision X markers ──
    drawn_x = set()
    for ap in alarm_pairs:
        key = (ap["fk_id"], ap["ps_id"])
        if key in drawn_x:
            continue
        drawn_x.add(key)
        cx, cy = ap["collision_x_pix"]
        draw_x_marker(draw, (cx, cy), size=18, color=COLOR_CROSS, width=4)

    # ── 4. bboxes + labels (traffic-light status) ──
    for tid, st in per_track_state.items():
        x1, y1, x2, y2 = [int(v) for v in st["bbox"]]
        status = track_status.get(tid, "safe")
        color = status_color(status)
        if st["role"] == "forklift":
            id_short = (tid - 10000) % 1000 if tid >= 10000 else tid % 1000
            seq = (tid - 10000) % 1000 if tid >= 10000 else tid
            line1 = f"FKL_{seq:03d}"
        else:
            color = color
            seq = tid
            id_short = tid
            line1 = f"P_{seq:04d}"
        line2 = f"ID: {id_short}"
        line3 = f"{st['speed_kmh']:.1f} km/h"

        for k in range(3):
            draw.rectangle([x1 - k, y1 - k, x2 + k, y2 + k],
                           outline=color + (max(60, 255 - k * 60),))

        # label panel: status-colored for both classes (matches bbox color)
        label_fill = color + (240,)

        lines = [line1, line2, line3]
        widths = [draw.textbbox((0, 0), s, font=(f_lbl_id if i == 0 else f_lbl))[2]
                  for i, s in enumerate(lines)]
        heights = [draw.textbbox((0, 0), s, font=(f_lbl_id if i == 0 else f_lbl))[3]
                   for i, s in enumerate(lines)]
        tw = max(widths) + 12
        th = sum(heights) + 8
        ly1 = max(header_h_offset, y1 - th - 4)
        draw.rounded_rectangle([x1, ly1, x1 + tw, ly1 + th],
                               radius=4, fill=label_fill)
        ty = ly1 + 3
        for i, s in enumerate(lines):
            f = f_lbl_id if i == 0 else f_lbl
            draw.text((x1 + 6, ty), s, font=f, fill=(255, 255, 255))
            ty += heights[i] + (1 if i == 0 else 0)

    # ── 5. (top header bar removed — UI side renders it) ──

    # ── 6. legend (top-left) ──
    legend_items = [
        ("실제 이동 경로", "solid", COLOR_TRAJ),
        ("예측 이동 경로 (2.5s)", "dashed", COLOR_TRAJ),
        ("위험 영역", "fill", COLOR_DANGER_ZONE),
        ("충돌 예측 지점", "x", COLOR_CROSS),
    ]
    leg_x = 10; leg_y = 10
    leg_w = 200; leg_h = 110
    draw.rounded_rectangle([leg_x, leg_y, leg_x + leg_w, leg_y + leg_h],
                           radius=8, fill=COLOR_PANEL + (220,),
                           outline=(71, 85, 105, 255), width=1)
    for i, (txt, kind, c) in enumerate(legend_items):
        ly = leg_y + 12 + i * 24
        ix = leg_x + 12
        if kind == "solid":
            draw.line([(ix, ly + 7), (ix + 30, ly + 7)],
                      fill=c + (255,), width=2)
        elif kind == "dashed":
            draw_dashed(draw, (ix, ly + 7), (ix + 30, ly + 7),
                        c, width=2, dash=5, gap=3)
        elif kind == "fill":
            draw.rectangle([ix + 2, ly + 2, ix + 22, ly + 14],
                           fill=c + (110,), outline=c + (255,))
        elif kind == "x":
            draw_x_marker(draw, (ix + 12, ly + 8), size=12, color=c, width=2)
        draw.text((leg_x + 50, ly), txt, font=f_legend, fill=COLOR_TEXT + (255,))

    # ── 7. bottom-LEFT alarm panel (persistent, anti-flicker) ──
    panel_data = None
    if alarm_pairs:
        panel_data = max(alarm_pairs, key=lambda a: a["risk_score"])
    elif persistent_alarm is not None:
        panel_data = persistent_alarm  # carry-over from recent frames
    if panel_data is not None:
        top = panel_data
        a_id = top["a_id"]; b_id = top["b_id"]
        a_seq = (a_id - 10000) % 1000 if a_id >= 10000 else a_id
        a_label = f"FKL_{a_seq:03d} (ID:{a_seq})"
        if top.get("kind") == "fk-fk":
            b_seq = (b_id - 10000) % 1000 if b_id >= 10000 else b_id
            b_label = f"FKL_{b_seq:03d} (ID:{b_seq})"
        else:
            b_label = f"P_{b_id:04d} (ID:{b_id})"
        title = "충돌 위험!"
        body = f"{a_label}  ↔  {b_label}"
        stats = f"TTC {top['ttc_s']:.1f} sec   |   Risk Score {int(top['risk_score'])}%"
        bb_t = draw.textbbox((0, 0), title, font=f_alarm_t)
        bb_b = draw.textbbox((0, 0), body, font=f_alarm_b)
        bb_s = draw.textbbox((0, 0), stats, font=f_alarm_s)
        tw = max(bb_t[2], bb_b[2], bb_s[2]) + 60
        th = (bb_t[3] - bb_t[1]) + (bb_b[3] - bb_b[1]) + (bb_s[3] - bb_s[1]) + 32

        bx1 = 16; by1 = h - th - 16
        bx2 = bx1 + tw; by2 = h - 16
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=10,
                               fill=(15, 23, 42, 235),
                               outline=COLOR_DANGER_ZONE + (255,), width=2)
        # red left accent bar
        draw.rounded_rectangle([bx1, by1, bx1 + 5, by2], radius=2,
                               fill=COLOR_DANGER_ZONE + (255,))
        # warning triangle
        tri_x = bx1 + 24; tri_y = by1 + 16
        s = 12
        draw.polygon([(tri_x, tri_y), (tri_x + s, tri_y + s * 1.6),
                      (tri_x - s, tri_y + s * 1.6)],
                     fill=COLOR_DANGER_ZONE + (255,))
        draw.text((tri_x - 3, tri_y + 6), "!", font=f_alarm_b,
                  fill=(255, 255, 255))
        draw.text((bx1 + 50, by1 + 8), title, font=f_alarm_t,
                  fill=COLOR_DANGER_ZONE + (255,))
        draw.text((bx1 + 50, by1 + 32), body, font=f_alarm_b,
                  fill=COLOR_TEXT + (255,))
        draw.text((bx1 + 50, by1 + 52), stats, font=f_alarm_s,
                  fill=COLOR_TEXT_DIM + (255,))

    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("./outputs/realvideo_alarm.mp4"))
    ap.add_argument("--tracks-out", type=Path, default=Path("./outputs/realvideo_tracks.csv"))
    ap.add_argument("--alarms-out", type=Path, default=Path("./outputs/realvideo_alarms.csv"))
    ap.add_argument("--person-weights", default="weights/best.pt")
    ap.add_argument("--forklift-weights", default=None)
    ap.add_argument("--max-seconds", type=float, default=None)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=None,
                    help="legacy single conf; if set, used for both classes")
    ap.add_argument("--person-conf", type=float, default=0.05)
    ap.add_argument("--forklift-conf", type=float, default=0.15)
    ap.add_argument("--inpaint-privacy", action="store_true",
                    help="Inpaint LiveLeak-style black privacy circles before "
                         "inference (helps when masks overlap forklift body).")
    ap.add_argument("--clahe", action="store_true",
                    help="enable CLAHE preprocessing (default: off; helps "
                         "low-light CCTV but can hurt detectors trained on "
                         "well-lit Roboflow data - verify before enabling)")
    ap.add_argument("--cam-label", default="CAM 01 - 창고")
    ap.add_argument("--scale-speed-kmh", type=float, default=0.06,
                    help="display-only multiplier from pixel-velocity to km/h")
    ap.add_argument("--vel-window", type=int, default=5,
                    help="velocity finite-difference window in frames")
    ap.add_argument("--ds-max-age", type=int, default=30,
                    help="Deep SORT max_age. Higher = ID continuity through "
                         "brief misses, but ghost tracks live longer.")
    ap.add_argument("--ds-cos-dist", type=float, default=0.40,
                    help="Deep SORT max_cosine_distance. Lower = stricter "
                         "appearance match (less ID switching) but more "
                         "fragmentation when detector emits noisy bboxes.")
    ap.add_argument("--ds-n-init-person", type=int, default=2)
    ap.add_argument("--ds-n-init-forklift", type=int, default=2)
    ap.add_argument("--alarm-confirm-window", type=int, default=10,
                    help="frames in the N-of-M alarm confirmation window")
    ap.add_argument("--alarm-confirm-min", type=int, default=5,
                    help="minimum alarm hits required inside the confirmation window")
    ap.add_argument("--no-h264-reencode", action="store_true",
                    help="skip ffmpeg H.264 re-encode of the output MP4")
    args = ap.parse_args()
    if args.conf is not None:
        args.person_conf = args.forklift_conf = args.conf
    if args.alarm_confirm_min > args.alarm_confirm_window:
        raise SystemExit("--alarm-confirm-min must be <= --alarm-confirm-window")

    from deep_sort_realtime.deepsort_tracker import DeepSort

    model_p = load_model(args.person_weights)
    model_f = load_model(args.forklift_weights) if args.forklift_weights and args.forklift_weights != args.person_weights else None
    combined = model_f is None and any(class_role(n) for n in model_p.names.values())
    # If neither model produces a native "forklift" class, fall back to COCO
    # "truck" mapped to forklift (LESSON 1.4).
    p_has_forklift = any(class_role(n) == "forklift" for n in model_p.names.values())
    f_has_forklift = any(class_role(n) == "forklift" for n in model_f.names.values()) if model_f else False
    use_truck_fallback = not (p_has_forklift or f_has_forklift)
    print(f"using {'combined' if combined else 'person+forklift'} model. classes: {model_p.names}"
          + (f"  forklift_model: {model_f.names}" if model_f else "")
          + (f"  truck->forklift fallback: ON" if use_truck_fallback else ""))

    # Two Deep SORT trackers (one per class) to keep IDs disjoint.
    # Tighter defaults: shorter max_age (fewer ghost tracks), higher n_init
    # (no flicker-confirmation), tighter cosine distance (no FP merging).
    tracker_p = DeepSort(max_age=args.ds_max_age,
                         n_init=args.ds_n_init_person,
                         max_cosine_distance=args.ds_cos_dist)
    tracker_f = DeepSort(max_age=args.ds_max_age,
                         n_init=args.ds_n_init_forklift,
                         max_cosine_distance=args.ds_cos_dist)

    cap = cv2.VideoCapture(str(args.video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open video: {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"video: {width}x{height}@{fps:.1f}fps  {n_total} frames")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(args.out), fourcc, fps, (width, height))

    track_history: dict[int, deque] = defaultdict(lambda: deque(maxlen=8))
    # 30fps videos need >= 60 frames here so is_static_track (1.5 s window)
    # actually fires; 10fps videos still get a generous 12 s of history.
    PIX_HIST_MAXLEN = max(int(fps * 4.0), 60)
    track_pix_history: dict[int, deque] = defaultdict(
        lambda: deque(maxlen=PIX_HIST_MAXLEN))
    STATUS_HOLD = max(int(fps * 1.5), 20)   # status held ~1.5 s
    PERSIST_FRAMES = max(int(fps * 1.5), 20)  # alarm panel persists ~1.5 s
    track_status_history: dict[int, deque] = defaultdict(lambda: deque(maxlen=STATUS_HOLD))
    direction_ewma: dict[int, tuple[float, float]] = {}
    pair_alarm_history: dict[tuple, deque] = defaultdict(
        lambda: deque(maxlen=args.alarm_confirm_window)
    )
    persistent_alarm = {"data": None, "last_frame": -1000}
    track_rows = []
    alarm_rows = []
    n_max = int(args.max_seconds * fps) if args.max_seconds else n_total

    frame_idx = -1
    while True:
        ok, frame = cap.read()
        if not ok or frame_idx + 1 >= n_max:
            break
        frame_idx += 1

        # ── preprocessing (CLAHE on L channel, only if explicitly enabled) ──
        infer_frame = frame
        if args.inpaint_privacy:
            infer_frame = remove_privacy_masks(infer_frame)
        if args.clahe:
            infer_frame = apply_clahe(infer_frame)

        # ── YOLO detection (no built-in tracker) ──
        p_dets, f_dets = [], []
        base_conf = min(args.person_conf, args.forklift_conf) if combined else args.person_conf
        models_used = [(model_p, "all" if combined else "person", base_conf)]
        if model_f is not None:
            models_used.append((model_f, "forklift", args.forklift_conf))
        for model, role_filter, conf_thresh in models_used:
            res = model.predict(infer_frame, imgsz=args.imgsz, conf=conf_thresh,
                                verbose=False)[0]
            if res.boxes is None or len(res.boxes) == 0:
                continue
            xyxy = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            cls = res.boxes.cls.int().cpu().tolist()
            names = res.names
            for box, c, cl in zip(xyxy, confs, cls):
                cname = class_role(names[cl])
                if cname is None and use_truck_fallback and names[cl].lower() == "truck":
                    cname = "forklift"
                if cname is None:
                    continue
                if role_filter != "all" and cname != role_filter:
                    continue
                class_conf = args.person_conf if cname == "person" else args.forklift_conf
                if c < class_conf:
                    continue
                x1, y1, x2, y2 = box
                # detection-time shape filter for forklift FPs
                if cname == "forklift" and not is_likely_forklift_box(
                        x1, y1, x2, y2, width, height):
                    continue
                bbox_xywh = [float(x1), float(y1), float(x2 - x1), float(y2 - y1)]
                if cname == "person":
                    p_dets.append((bbox_xywh, float(c), "person"))
                else:
                    f_dets.append((bbox_xywh, float(c), "forklift"))

        # ── Deep SORT tracking ──
        p_tracks = tracker_p.update_tracks(p_dets, frame=frame)
        f_tracks = tracker_f.update_tracks(f_dets, frame=frame)

        def sanitize(ltrb):
            x1, y1, x2, y2 = [float(v) for v in ltrb]
            if x2 < x1: x1, x2 = x2, x1
            if y2 < y1: y1, y2 = y2, y1
            x1 = max(0.0, min(width - 1, x1))
            x2 = max(0.0, min(width - 1, x2))
            y1 = max(0.0, min(height - 1, y1))
            y2 = max(0.0, min(height - 1, y2))
            return [x1, y1, x2, y2]

        tracks_now = []
        for t in p_tracks:
            if not t.is_confirmed():
                continue
            box = sanitize(t.to_ltrb())
            if box[2] - box[0] < 5 or box[3] - box[1] < 5:
                continue
            tracks_now.append((int(t.track_id), "person", box))
        for t in f_tracks:
            if not t.is_confirmed():
                continue
            box = sanitize(t.to_ltrb())
            if box[2] - box[0] < 5 or box[3] - box[1] < 5:
                continue
            tracks_now.append((int(t.track_id) + 10000, "forklift", box))

        per_track_state = {}
        for tid, role, (x1, y1, x2, y2) in tracks_now:
            cx_px = (x1 + x2) / 2.0
            cy_floor = y2  # bbox bottom-center
            scale = pseudo_meter_per_px(cy_floor, height)
            wx = cx_px * scale
            wy = (height - cy_floor) * scale
            track_history[tid].append((frame_idx, wx, wy))
            track_pix_history[tid].append((frame_idx, cx_px, cy_floor))
            # Velocities use a fixed-size sliding window so they don't go stale
            # on long-lived tracks or spike right after ID re-acquisition.
            vx, vy = windowed_velocity(track_history[tid], fps, args.vel_window)
            vpx, vpy = windowed_velocity(track_pix_history[tid], fps, args.vel_window)
            v_pix_mag = math.hypot(vpx, vpy)

            # Direction EWMA — keeps the forward direction stable when the
            # raw windowed velocity flickers in angle (bbox jitter). Only
            # update when current speed is high enough to be reliable.
            if v_pix_mag >= 8.0:
                new_ux, new_uy = vpx / v_pix_mag, vpy / v_pix_mag
                if tid in direction_ewma:
                    ox, oy = direction_ewma[tid]
                    ex = 0.7 * ox + 0.3 * new_ux
                    ey = 0.7 * oy + 0.3 * new_uy
                    n = math.hypot(ex, ey)
                    direction_ewma[tid] = ((ex / n, ey / n) if n > 1e-6
                                            else (new_ux, new_uy))
                else:
                    direction_ewma[tid] = (new_ux, new_uy)
            ux_d, uy_d = direction_ewma.get(tid, (vpx, vpy)) if v_pix_mag < 1e-6 \
                else (direction_ewma.get(tid, (vpx / v_pix_mag, vpy / v_pix_mag)))
            v_px_smoothed = (ux_d * v_pix_mag, uy_d * v_pix_mag)

            speed_kmh = v_pix_mag * args.scale_speed_kmh
            per_track_state[tid] = {
                "role": role, "wx": wx, "wy": wy,
                "vx": vx, "vy": vy,
                "v_px": v_px_smoothed,  # smoothed direction, raw magnitude
                "v_px_raw": (vpx, vpy),
                "direction_unit": direction_ewma.get(tid),
                "speed_kmh": speed_kmh,
                "bbox": (x1, y1, x2, y2),
                "anchor_floor": (cx_px, cy_floor),
            }

        # Drop forklift tracks that look like rack/pallet false positives:
        #   (a) currently have a tall/narrow / oversized bbox shape, or
        #   (b) have been static-anchored for >= 1.5 s with < 30 px wander
        #       (true rack/pallet column — real parked forklifts would still
        #       show some bbox jitter via the operator).
        # User now explicitly wants stationary forklifts visible (with the
        # arrow always rendered to clarify they are stopped vs moving).
        bad_fks = set()
        for tid, st in per_track_state.items():
            if st["role"] != "forklift":
                continue
            x1, y1, x2, y2 = st["bbox"]
            if not is_likely_forklift_box(x1, y1, x2, y2, width, height):
                bad_fks.add(tid)
            elif is_static_track(track_pix_history.get(tid, []), fps):
                bad_fks.add(tid)
        for tid in bad_fks:
            per_track_state.pop(tid, None)

        for tid, st in per_track_state.items():
            x1, y1, x2, y2 = st["bbox"]
            track_rows.append({
                "frame": frame_idx,
                "time_s": round(frame_idx / fps, 3),
                "track_id": tid,
                "role": st["role"],
                "world_x_proxy": round(st["wx"], 4),
                "world_y_proxy": round(st["wy"], 4),
                "vx_proxy": round(st["vx"], 4),
                "vy_proxy": round(st["vy"], 4),
                "speed_kmh_display": round(st["speed_kmh"], 3),
                "bbox_x1": round(x1, 2),
                "bbox_y1": round(y1, 2),
                "bbox_x2": round(x2, 2),
                "bbox_y2": round(y2, 2),
            })

        def evaluate_pair(a_id, b_id, kind):
            """Generic pair-collision evaluator. kind: 'fk-ps' or 'fk-fk'.
            Returns alarm dict or None. At least one side must be moving."""
            a = per_track_state[a_id]; b = per_track_state[b_id]
            va = math.hypot(a["vx"], a["vy"]); vb = math.hypot(b["vx"], b["vy"])
            v_max = max(va, vb)
            if v_max < 0.05:
                return None
            a_w = (a["wx"], a["wy"]); b_w = (b["wx"], b["wy"])
            d_now = math.hypot(a_w[0] - b_w[0], a_w[1] - b_w[1])
            r = adaptive_radius(v_max)
            d_min = d_now
            breach_T = None
            if d_now <= r:
                breach_T = 0.0
            else:
                for T in HORIZONS:
                    d_t = predict_distance(a_w, b_w,
                                           (a["vx"], a["vy"]), (b["vx"], b["vy"]), T)
                    d_min = min(d_min, d_t)
                    if d_t <= r:
                        breach_T = T
                        break
            if breach_T is None:
                return None
            rel_v = math.hypot(a["vx"] - b["vx"], a["vy"] - b["vy"])
            ttc = d_now / rel_v if rel_v > 1e-3 else 9.9
            distance_term = (1 - d_min / max(r, 1e-3)) * 100
            ttc_term = (1 - min(ttc, max(HORIZONS)) / max(HORIZONS)) * 100
            risk_score = max(20, min(99, max(distance_term, ttc_term)))
            a_pix = a["anchor_floor"]; b_pix = b["anchor_floor"]
            avx, avy = a["v_px"]; bvx, bvy = b["v_px"]
            cx_X = ((a_pix[0] + avx * ttc) + (b_pix[0] + bvx * ttc)) / 2
            cy_X = ((a_pix[1] + avy * ttc) + (b_pix[1] + bvy * ttc)) / 2
            return {
                "kind": kind,
                "a_id": a_id, "b_id": b_id,
                # back-compat names used by the renderer
                "fk_id": a_id, "ps_id": b_id,
                "fk_pix": a_pix, "ps_pix": b_pix,
                "fk_v_pix": a["v_px"],
                "dist_m": d_min,
                "ttc_s": min(ttc, 9.9),
                "rel_speed": rel_v,
                "red_radius": r,
                "risk_score": risk_score,
                "collision_x_pix": (cx_X, cy_X),
            }

        raw_alarm_pairs: list[dict] = []
        forklifts = [t for t, s in per_track_state.items() if s["role"] == "forklift"]
        persons = [t for t, s in per_track_state.items() if s["role"] == "person"]

        # 1) forklift × person
        for f_id in forklifts:
            for p_id in persons:
                ap = evaluate_pair(f_id, p_id, "fk-ps")
                if ap is None:
                    continue
                raw_alarm_pairs.append(ap)

        # 2) forklift × forklift (NEW — instructor video had fork-fork collision)
        for i, fa in enumerate(forklifts):
            for fb in forklifts[i + 1:]:
                ap = evaluate_pair(fa, fb, "fk-fk")
                if ap is None:
                    continue
                raw_alarm_pairs.append(ap)

        alarm_pairs: list[dict] = []
        for ap in raw_alarm_pairs:
            if not confirm_alarm(
                ap, pair_alarm_history, frame_idx,
                args.alarm_confirm_window, args.alarm_confirm_min,
            ):
                continue
            alarm_pairs.append(ap)
            alarm_rows.append({
                "frame": frame_idx,
                "time_s": round(frame_idx / fps, 3),
                "kind": ap["kind"],
                "a_id": ap["a_id"],
                "b_id": ap["b_id"],
                "distance_proxy": round(ap["dist_m"], 3),
                "red_radius_proxy": round(ap["red_radius"], 3),
                "ttc_s": round(ap["ttc_s"], 2),
                "risk_score": round(ap["risk_score"], 1),
                "confirm_hits": ap["confirm_hits"],
                "confirm_window": ap["confirm_window"],
            })

        # ── traffic-light status per track ──
        # danger: in any alarm pair this frame
        current_status = {tid: "safe" for tid in per_track_state}
        for ap in alarm_pairs:
            current_status[ap["a_id"]] = "danger"
            current_status[ap["b_id"]] = "danger"
        # caution: within 2× adaptive radius of any other moving track
        for tid_a, sa in per_track_state.items():
            if current_status[tid_a] == "danger":
                continue
            va = math.hypot(sa["vx"], sa["vy"])
            r_a = adaptive_radius(va) if sa["role"] == "forklift" else 1.5
            for tid_b, sb in per_track_state.items():
                if tid_a == tid_b:
                    continue
                vb = math.hypot(sb["vx"], sb["vy"])
                if max(va, vb) < 0.05:
                    continue
                d = math.hypot(sa["wx"] - sb["wx"], sa["wy"] - sb["wy"])
                if d < r_a * 2.0:
                    current_status[tid_a] = "caution"
                    break

        # smooth: take WORST (danger > caution > safe) over last 10 frames
        rank = {"safe": 0, "caution": 1, "danger": 2}
        smoothed_status = {}
        for tid in per_track_state:
            track_status_history[tid].append((frame_idx, current_status[tid]))
            recent = [s for _, s in track_status_history[tid]]
            best = max(recent, key=lambda s: rank[s])
            smoothed_status[tid] = best

        # alarm panel persistence
        if alarm_pairs:
            persistent_alarm["data"] = max(alarm_pairs, key=lambda a: a["risk_score"])
            persistent_alarm["last_frame"] = frame_idx
        carried = persistent_alarm["data"] if (frame_idx - persistent_alarm["last_frame"] < PERSIST_FRAMES) else None

        out = annotate_dashboard(frame, per_track_state, alarm_pairs,
                                 track_pix_history, smoothed_status, carried,
                                 frame_idx, fps,
                                 width, height, args.cam_label,
                                 args.scale_speed_kmh)
        writer.write(out)

        if frame_idx % 30 == 0:
            print(f"  frame {frame_idx}/{n_max}  pers={len(persons)} fk={len(forklifts)} "
                  f"raw_alarm={len(raw_alarm_pairs)} confirmed_alarm={len(alarm_pairs)}")

    cap.release(); writer.release()
    if not args.no_h264_reencode and h264_reencode_in_place(args.out):
        print("re-encoded output video to H.264/yuv420p for Windows playback")
    track_columns = [
        "frame", "time_s", "track_id", "role", "world_x_proxy",
        "world_y_proxy", "vx_proxy", "vy_proxy", "speed_kmh_display",
        "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2",
    ]
    alarm_columns = [
        "frame", "time_s", "kind", "a_id", "b_id", "distance_proxy",
        "red_radius_proxy", "ttc_s", "risk_score", "confirm_hits",
        "confirm_window",
    ]
    pd.DataFrame(track_rows, columns=track_columns).to_csv(args.tracks_out, index=False)
    pd.DataFrame(alarm_rows, columns=alarm_columns).to_csv(args.alarms_out, index=False)
    print(f"\nwrote {args.out}  ({args.out.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"wrote {args.tracks_out}  ({len(track_rows)} track-frame rows)")
    print(f"wrote {args.alarms_out}  ({len(alarm_rows)} confirmed alarm-frame rows)")


if __name__ == "__main__":
    main()
