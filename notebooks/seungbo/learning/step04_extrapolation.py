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
def draw_extrapolation(annotated, model, fps: int):
    """매 트랙의 1초·2초 후 위치를 작은 점으로 표시.

    하는 일:
        1. tracker.tracked_stracks + tracker.lost_stracks 모두 순회
           → Lost 트랙도 외삽 (검출 실패 frame 에도 미래 위치 보여야 함)
        2. mean 에서 cx, cy, vx, vy 추출
        3. 미래 위치 = (cx + vx·N, cy + vy·N)
           - N = fps    → 1초 후 (노랑 점)
           - N = fps×2  → 2초 후 (빨강 점)

    Lost 외삽 주의:
        - 마지막 매칭 시점의 vx, vy 사용 → 시간 지날수록 부정확
        - 그래도 안 그리는 것보다 나음 (사용자 인지 측면)
    """
    tracker = model.predictor.trackers[0]
    all_stracks = list(tracker.tracked_stracks) + list(tracker.lost_stracks)

    for strack in all_stracks:
        if strack.mean is None:
            continue
        cx, cy = float(strack.mean[0]), float(strack.mean[1])
        vx, vy = float(strack.mean[4]), float(strack.mean[5])

        # 1초 후 위치 — 노랑
        x1 = int(cx + vx * fps)
        y1 = int(cy + vy * fps)
        cv2.circle(annotated, (x1, y1), 6, (0, 255, 255), -1)

        # 2초 후 위치 — 빨강
        x2 = int(cx + vx * fps * 2)
        y2 = int(cy + vy * fps * 2)
        cv2.circle(annotated, (x2, y2), 6, (0, 0, 255), -1)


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
