"""step04_extrapolation.py — 외삽 학습 (CV + CTRV 비교).

트래커가 추정한 (vx, vy) 를 시간으로 늘려서 1~2초 후 위치 예측.

두 외삽 모델 한 영상에 동시 표시:
- **CV (Constant Velocity)** — 직선, 노랑 → 빨강 점선 화살표
- **CTRV (Constant Turn Rate + Velocity)** — 곡선, 파랑 → 보라 선

수식:
    CV   : 미래 위치 = (cx + vx·t, cy + vy·t)
    CTRV : ω 추정 후 sin/cos 곡선 (ω≈0 이면 CV 와 같음)

CTRV 의 각속도 ω 는 BoT-SORT 메모리에 없어서 우리가 외부 history 누적:
    direction_history[track_id] = deque[theta_1, theta_2, …]
    ω ≈ 평균(theta_{i+1} - theta_i)

실행:
    cd notebooks/seungbo/learning
    python step04_extrapolation.py
"""

import math
from collections import defaultdict, deque
from pathlib import Path

import cv2
from step02_track import draw_lost_tracks  # Step 2-2 의 Lost 점선 박스 재사용
from ultralytics import YOLO

# ─── 경로 ────────────────────────────────────────────────
HERE = Path(__file__).resolve().parent
SEUNGBO = HERE.parent
PROJECT_ROOT = SEUNGBO.parent.parent

MODEL_PATH = (
    SEUNGBO
    / "src"
    / "collision_detection"
    / "runs"
    / "detect"
    / "forklift_custom_v1"
    / "weights"
    / "best.pt"
)
VIDEO_PATH = PROJECT_ROOT / "data" / "raw" / "main2.mp4"
OUTPUT_PATH = HERE / "step04_main2.mp4"


# ═══════════════════════════════════════════════════════════════
# 1단계 — 외삽 시각화 (시각화 최소)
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


def draw_extrapolation(annotated, model, fps: int):
    """매 트랙의 1초·2초 후 위치를 **점선 화살표** 로 표시 (CV 기반).

    화살표 구간 (시작 = 현재 객체 중심):
        시작 → 1초 위치 : 🟡 노랑 점선
        1초 → 2초 위치 : 🔴 빨강 점선 + 끝 화살촉

    Tracked + Lost 둘 다 외삽.
    Lost 는 마지막 vx,vy 사용 → 시간 지날수록 부정확.
    """
    tracker = model.predictor.trackers[0]
    all_stracks = list(tracker.tracked_stracks) + list(tracker.lost_stracks)

    YELLOW = (0, 255, 255)
    RED = (0, 0, 255)

    for strack in all_stracks:
        if strack.mean is None:
            continue
        cx, cy = float(strack.mean[0]), float(strack.mean[1])
        vx, vy = float(strack.mean[4]), float(strack.mean[5])

        # 속도 0 가까우면 그릴 의미 없음 (정지 객체)
        if abs(vx) < 0.1 and abs(vy) < 0.1:
            continue

        start = (int(cx), int(cy))
        p1s = (int(cx + vx * fps), int(cy + vy * fps))  # 1초 후
        p2s = (int(cx + vx * fps * 2), int(cy + vy * fps * 2))  # 2초 후

        # 시작 → 1초 (노랑 점선)
        _draw_dotted_line(annotated, start, p1s, YELLOW, thickness=1, gap=6)

        # 1초 → 2초 (빨강 점선) + 끝 화살촉 (실선 짧게)
        _draw_dotted_line(annotated, p1s, p2s, RED, thickness=1, gap=6)
        cv2.arrowedLine(annotated, p1s, p2s, RED, 1, tipLength=0.25)


# ═══════════════════════════════════════════════════════════════
# 1.5단계 — CTRV 외삽 (곡선)
# ═══════════════════════════════════════════════════════════════

# 트랙별 방향 (theta = atan2(vy, vx)) history.
# BoT-SORT mean 에 ω 가 없어서 우리가 외부 누적 책임.
_DIRECTION_HISTORY: dict[int, deque[float]] = defaultdict(lambda: deque(maxlen=10))


def _estimate_omega(track_id: int, theta_now: float) -> float:
    """방향 history 에 현재 추가 + 평균 각속도 ω (rad/frame) 추정.

    한 frame 차이만 보면 노이즈 큼 → 최근 N (=10) 차이의 평균.
    history 부족하면 0 반환 (직선으로 간주).

    wrap-around 처리 — theta 가 +π ~ -π 경계 넘어갈 때 차이가 비정상적으로
    크지 않게 normalize.
    """
    history = _DIRECTION_HISTORY[track_id]
    history.append(theta_now)

    if len(history) < 2:
        return 0.0

    diffs = []
    for i in range(1, len(history)):
        d = history[i] - history[i - 1]
        # -π ~ π 안으로 wrap
        while d > math.pi:
            d -= 2 * math.pi
        while d < -math.pi:
            d += 2 * math.pi
        diffs.append(d)

    return sum(diffs) / len(diffs)


def _ctrv_predict(cx, cy, vx, vy, omega, t_frames):
    """CTRV 외삽 — t_frames frame 후 위치.

    ω 임계 조정:
      - ω 가 작아도 (v/ω) 가 분모라 큰 곡선이 됨 → "동그라미" 효과
      - vx, vy 의 Kalman 노이즈로 ω 가 0.005~0.02 rad/frame 자주 진동
      - → 임계 0.02 (≈ 1초 34°) 미만은 노이즈로 보고 CV 직선 처리
    """
    v = math.hypot(vx, vy)

    # 속도 낮은 (느린·정지) 객체는 외삽 안 함 — 노이즈 영향 큼
    if v < 1.0:
        return int(cx), int(cy)

    theta = math.atan2(vy, vx)

    # 작은 ω 는 노이즈로 간주 → CV 직선 (0.02 rad/frame ≈ 1초당 34°)
    if abs(omega) < 0.02:
        return int(cx + vx * t_frames), int(cy + vy * t_frames)

    # CTRV 곡선 수식
    new_x = cx + (v / omega) * (math.sin(theta + omega * t_frames) - math.sin(theta))
    new_y = cy + (v / omega) * (-math.cos(theta + omega * t_frames) + math.cos(theta))
    return int(new_x), int(new_y)


def draw_extrapolation_ctrv(annotated, model, fps: int):
    """CTRV 외삽 — 곡선 형태로 표시 (CV 와 비교용).

    색:
        시작 → 1초 위치 : 🔵 파랑 선
        1초 → 2초 위치 : 🟣 보라 선 + 끝 화살촉

    곡선 표현 — 중간점 N=10 개 찍어서 짧은 선분들로 연결.
    """
    tracker = model.predictor.trackers[0]
    all_stracks = list(tracker.tracked_stracks) + list(tracker.lost_stracks)

    BLUE = (255, 100, 0)
    PURPLE = (200, 0, 200)
    n_segments = 10

    for strack in all_stracks:
        if strack.mean is None:
            continue
        cx = float(strack.mean[0])
        cy = float(strack.mean[1])
        vx = float(strack.mean[4])
        vy = float(strack.mean[5])

        # 속도 낮으면 외삽 안 함 (노이즈 영향 큼)
        if math.hypot(vx, vy) < 1.0:
            continue

        theta_now = math.atan2(vy, vx)
        omega = _estimate_omega(int(strack.track_id), theta_now)

        # 0초 ~ 1초 곡선 (중간점 N+1 개)
        points_1s = [(int(cx), int(cy))]
        for k in range(1, n_segments + 1):
            t = k * fps / n_segments  # 0 ~ fps (=1초)
            points_1s.append(_ctrv_predict(cx, cy, vx, vy, omega, t))

        # 1초 ~ 2초 곡선
        points_2s = []
        for k in range(1, n_segments + 1):
            t = (n_segments + k) * fps / n_segments  # fps ~ 2*fps (1~2초)
            points_2s.append(_ctrv_predict(cx, cy, vx, vy, omega, t))

        # 그리기 — 짧은 선분으로 곡선
        for i in range(len(points_1s) - 1):
            cv2.line(annotated, points_1s[i], points_1s[i + 1], BLUE, 1)

        prev = points_1s[-1]
        for p in points_2s:
            cv2.line(annotated, prev, p, PURPLE, 1)
            prev = p

        # 마지막 화살촉
        if len(points_2s) >= 2:
            cv2.arrowedLine(annotated, points_2s[-2], points_2s[-1], PURPLE, 1, tipLength=0.5)


# ═══════════════════════════════════════════════════════════════
# 2단계 — 영상 전체 처리
# ═══════════════════════════════════════════════════════════════
def run_with_extrapolation(
    model_path: Path,
    video_path: Path,
    output_path: Path,
    conf_threshold: float = 0.5,
    iou_threshold: float = 0.45,
):
    """트래킹 + 외삽 점 그려서 mp4 저장."""
    if not model_path.exists():
        raise FileNotFoundError(f"모델 없음: {model_path}")
    if not video_path.exists():
        raise FileNotFoundError(f"영상 없음: {video_path}")

    import time

    print(f"  모델: {model_path.name}")
    model = YOLO(str(model_path))

    cap = cv2.VideoCapture(str(video_path))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"  영상: {w}×{h} @ {fps}fps, 총 {total} frame")

    writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    frame_idx = 0
    start = time.time()
    try:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            frame_idx += 1

            results = model.track(
                source=frame,
                persist=True,
                tracker="botsort.yaml",
                conf=conf_threshold,
                iou=iou_threshold,
                verbose=False,
            )
            annotated = results[0].plot()

            # Lost 트랙 점선 박스 (Step 2-2 재사용) — 검출 누락 frame 유지
            draw_lost_tracks(annotated, model, model.names)

            # CV 외삽 (노랑 → 빨강 점선 직선 화살표)
            draw_extrapolation(annotated, model, fps)

            # CTRV 외삽 (파랑 → 보라 곡선) — CV 와 비교용
            draw_extrapolation_ctrv(annotated, model, fps)

            writer.write(annotated)

            if frame_idx % fps == 0:
                elapsed = time.time() - start
                pct = frame_idx / total * 100
                print(f"  진행: {frame_idx}/{total} ({pct:.0f}%) — {elapsed:.1f}s")
    finally:
        cap.release()
        writer.release()

    elapsed = time.time() - start
    return frame_idx, elapsed


# ═══════════════════════════════════════════════════════════════
# main
# ═══════════════════════════════════════════════════════════════
def main():
    print("=== Step 4 — 외삽 (1초·2초 후 위치 예측) ===\n")

    print("[1단계] 트래킹 + 외삽 점 그리기")
    n_frames, elapsed = run_with_extrapolation(
        MODEL_PATH,
        VIDEO_PATH,
        OUTPUT_PATH,
        conf_threshold=0.5,
        iou_threshold=0.45,
    )
    print(f"  완료: {n_frames} frame, {elapsed:.1f}초 ({n_frames / elapsed:.1f} fps)")
    print(f"  결과: {OUTPUT_PATH}")
    print("→ 완료\n")


if __name__ == "__main__":
    main()
