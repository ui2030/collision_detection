"""step04_extrapolation.py — 외삽 학습.

트래커가 추정한 (vx, vy) 를 시간으로 늘려서 1~2초 후 위치 예측.

시각화 (Step 1~2 + 외삽):
- 박스 + ID 라벨 (ultralytics 자동)
- Lost 점선 박스 (Step 2-2 의 draw_lost_tracks 재사용)
- 외삽 점 2개 (1초 노랑, 2초 빨강)  ← 이번 단계 추가

수식:
    1초 후 cx = 현재 cx + vx × fps
    2초 후 cx = 현재 cx + vx × fps × 2

실행:
    cd notebooks/seungbo/learning
    python step04_extrapolation.py
"""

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
VIDEO_PATH = PROJECT_ROOT / "data" / "raw" / "main3.mp4"
OUTPUT_PATH = HERE / "step04_main3.mp4"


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

            # 외삽 점 추가 (1초 노랑, 2초 빨강)
            draw_extrapolation(annotated, model, fps)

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
