"""viz.py — 학습 트랙 시각화·외삽 유틸 (운영 X).

운영(`inference.py`) 은 JSON 송출만 → 시각화 코드 안 들어감.
학습 (`step02`, `step04`) 만 이 파일의 함수 import.

포함:
- draw_lost_tracks       — Lost 트랙 박스 (YOLO plot 동일 스타일)
- draw_extrapolation     — CV 외삽 점선 화살표 (1초·2초)
- draw_extrapolation_ctrv — CTRV 곡선 외삽 (ω 추정 + sin/cos)
"""

import math
from collections import defaultdict, deque

import cv2
from ultralytics.utils.plotting import Annotator, colors


# ═══════════════════════════════════════════════════════════════
# 공용 유틸
# ═══════════════════════════════════════════════════════════════
def _draw_dotted_line(img, start, end, color, thickness=1, gap=6):
    """두 점 사이를 점선으로 연결 (cv2 기본에 없음)."""
    x0, y0 = start
    x1, y1 = end
    dx, dy = x1 - x0, y1 - y0
    length = (dx * dx + dy * dy) ** 0.5
    if length < 1:
        return
    n_segments = max(1, int(length / (gap * 2)))
    for i in range(n_segments):
        t1 = (i * 2) * gap / length
        t2 = min((i * 2 + 1) * gap / length, 1.0)
        p1 = (int(x0 + dx * t1), int(y0 + dy * t1))
        p2 = (int(x0 + dx * t2), int(y0 + dy * t2))
        cv2.line(img, p1, p2, color, thickness)


# ═══════════════════════════════════════════════════════════════
# 트랙 박스 그리기 — plot() 대체
#
# 왜 ultralytics 의 results[0].plot() 안 쓰나:
#   plot() 은 results[0].boxes 의 모든 박스를 그림 (활성화 안 된 임시 후보까지).
#   → 가짜 차단 게이트 (new_track_thresh, 활성화 등) 가 우회됨.
#   → 화면에 가짜 박스 그대로 노출.
#
# 우리가 직접 tracker.tracked_stracks + lost_stracks 만 그리면:
#   - 활성화 된 (ID 부여 된) 트랙만 보임
#   - 트래커가 거른 가짜는 자동 안 그려짐
#   - 운영 통합 시 JSON 송출도 같은 원리 (트랙 관리 ID 만 송출)
# ═══════════════════════════════════════════════════════════════
def draw_tracks(annotated, model, class_names: dict):
    """plot() 대체 — 트래커가 관리하는 strack (Tracked + Lost) 만 그림.

    Tracked: 일반 라벨 (`id:N class`)
    Lost   : 같은 스타일 + `[L]` 표시
    """
    annotator = Annotator(annotated)
    tracker = model.predictor.trackers[0]

    # Tracked (활성화된 트랙, 매칭 성공)
    for s in tracker.tracked_stracks:
        if s.mean is None or not getattr(s, "is_activated", True):
            continue
        cx, cy, w, h = s.mean[:4]
        bbox = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        cls_id = int(s.cls)
        label = f"id:{int(s.track_id)} {class_names.get(cls_id, '?')}"
        annotator.box_label(bbox, label, color=colors(cls_id, True))

    # Lost (검출 누락, 트래커 추정 위치)
    for s in tracker.lost_stracks:
        if s.mean is None:
            continue
        cx, cy, w, h = s.mean[:4]
        bbox = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        cls_id = int(s.cls)
        label = f"id:{int(s.track_id)} {class_names.get(cls_id, '?')} [L]"
        annotator.box_label(bbox, label, color=colors(cls_id, True))


# 하위 호환 — 기존 draw_lost_tracks 호출도 동작 (draw_tracks 가 대체)
def draw_lost_tracks(annotated, model, class_names: dict):
    """[deprecated] draw_tracks 사용 권장. Lost 만 그리는 옛 함수."""
    annotator = Annotator(annotated)
    for lost in model.predictor.trackers[0].lost_stracks:
        if lost.mean is None:
            continue
        cx, cy, w, h = lost.mean[:4]
        bbox = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        cls_id = int(lost.cls)
        label = f"id:{int(lost.track_id)} {class_names.get(cls_id, '?')} [L]"
        annotator.box_label(bbox, label, color=colors(cls_id, True))


# ═══════════════════════════════════════════════════════════════
# CV 외삽 — 점선 화살표 (1초 노랑, 2초 빨강)
# ═══════════════════════════════════════════════════════════════
def draw_extrapolation(annotated, model, fps: int):
    """매 트랙의 1초·2초 후 위치를 점선 화살표로 표시 (CV 기반).

    시작 → 1초: 🟡 노랑 점선
    1초 → 2초: 🔴 빨강 점선 + 끝 화살촉
    Tracked + Lost 둘 다 외삽.
    """
    tracker = model.predictor.trackers[0]
    YELLOW = (0, 255, 255)
    RED = (0, 0, 255)

    for strack in list(tracker.tracked_stracks) + list(tracker.lost_stracks):
        if strack.mean is None:
            continue
        cx, cy = float(strack.mean[0]), float(strack.mean[1])
        vx, vy = float(strack.mean[4]), float(strack.mean[5])

        if abs(vx) < 0.1 and abs(vy) < 0.1:
            continue  # 정지 객체

        start = (int(cx), int(cy))
        p1s = (int(cx + vx * fps), int(cy + vy * fps))
        p2s = (int(cx + vx * fps * 2), int(cy + vy * fps * 2))

        _draw_dotted_line(annotated, start, p1s, YELLOW, thickness=1, gap=6)
        _draw_dotted_line(annotated, p1s, p2s, RED, thickness=1, gap=6)
        cv2.arrowedLine(annotated, p1s, p2s, RED, 1, tipLength=0.25)


# ═══════════════════════════════════════════════════════════════
# CTRV 외삽 — 곡선 (ω 추정 + sin/cos)
# ═══════════════════════════════════════════════════════════════

# 트랙별 방향(theta) history. BoT-SORT mean 에 ω 없어서 외부 누적.
_DIRECTION_HISTORY: dict[int, deque[float]] = defaultdict(lambda: deque(maxlen=10))


def _estimate_omega(track_id: int, theta_now: float) -> float:
    """방향 history 에 누적 + 평균 각속도 ω (rad/frame). wrap-around 처리."""
    history = _DIRECTION_HISTORY[track_id]
    history.append(theta_now)
    if len(history) < 2:
        return 0.0

    diffs = []
    for i in range(1, len(history)):
        d = history[i] - history[i - 1]
        while d > math.pi:
            d -= 2 * math.pi
        while d < -math.pi:
            d += 2 * math.pi
        diffs.append(d)
    return sum(diffs) / len(diffs)


def _ctrv_predict(cx, cy, vx, vy, omega, t_frames):
    """CTRV 외삽 — t_frames 후 위치. ω 작으면 CV 직선으로 fallback."""
    v = math.hypot(vx, vy)
    if v < 1.0:
        return int(cx), int(cy)

    theta = math.atan2(vy, vx)

    # 작은 ω 노이즈는 직선 처리 (0.02 rad/frame ≈ 1초 34°)
    if abs(omega) < 0.02:
        return int(cx + vx * t_frames), int(cy + vy * t_frames)

    new_x = cx + (v / omega) * (math.sin(theta + omega * t_frames) - math.sin(theta))
    new_y = cy + (v / omega) * (-math.cos(theta + omega * t_frames) + math.cos(theta))
    return int(new_x), int(new_y)


def draw_extrapolation_ctrv(annotated, model, fps: int):
    """CTRV 외삽 — 곡선 (CV 와 비교용, 파랑 → 보라)."""
    tracker = model.predictor.trackers[0]
    BLUE = (255, 100, 0)
    PURPLE = (200, 0, 200)
    n_segments = 10

    for strack in list(tracker.tracked_stracks) + list(tracker.lost_stracks):
        if strack.mean is None:
            continue
        cx = float(strack.mean[0])
        cy = float(strack.mean[1])
        vx = float(strack.mean[4])
        vy = float(strack.mean[5])

        if math.hypot(vx, vy) < 1.0:
            continue

        theta_now = math.atan2(vy, vx)
        omega = _estimate_omega(int(strack.track_id), theta_now)

        # 0초 ~ 1초 곡선
        points_1s = [(int(cx), int(cy))]
        for k in range(1, n_segments + 1):
            t = k * fps / n_segments
            points_1s.append(_ctrv_predict(cx, cy, vx, vy, omega, t))

        # 1초 ~ 2초 곡선
        points_2s = []
        for k in range(1, n_segments + 1):
            t = (n_segments + k) * fps / n_segments
            points_2s.append(_ctrv_predict(cx, cy, vx, vy, omega, t))

        # 그리기 (짧은 선분 → 곡선)
        for i in range(len(points_1s) - 1):
            cv2.line(annotated, points_1s[i], points_1s[i + 1], BLUE, 1)
        prev = points_1s[-1]
        for p in points_2s:
            cv2.line(annotated, prev, p, PURPLE, 1)
            prev = p
        if len(points_2s) >= 2:
            cv2.arrowedLine(annotated, points_2s[-2], points_2s[-1], PURPLE, 1, tipLength=0.5)
