"""step04_extrapolation.py — 외삽 학습 (CV + CTRV 비교).

트래커 + 외삽 시각화 mp4 저장.
시각화·CTRV 수식 함수들은 `viz.py` 로 분리 (학습 전용).
운영(`inference.py`) 은 viz 안 씀 — JSON 송출만.

실행:
    cd notebooks/seungbo/learning
    python step04_extrapolation.py
"""

import time
from pathlib import Path

import cv2
from ultralytics import YOLO
from viz import draw_extrapolation, draw_tracks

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
VIDEO_PATH = PROJECT_ROOT / "data" / "raw" / "main1.mp4"
OUTPUT_PATH = HERE / "step04_main1.mp4"


# ═══════════════════════════════════════════════════════════════
# 영상 전체 처리 — 트래킹 + 외삽 시각화 + mp4 저장
# ═══════════════════════════════════════════════════════════════
def run_with_extrapolation(
    model_path: Path,
    video_path: Path,
    output_path: Path,
    conf_threshold: float = 0.45,
    iou_threshold: float = 0.45,
):
    """트래킹 + Lost 박스 + CV/CTRV 외삽 화살표 그려서 mp4 저장."""
    if not model_path.exists():
        raise FileNotFoundError(f"모델 없음: {model_path}")
    if not video_path.exists():
        raise FileNotFoundError(f"영상 없음: {video_path}")

    print(f"  모델: {model_path.name}")
    model = YOLO(str(model_path))

    cap = cv2.VideoCapture(str(video_path))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"  영상: {w}×{h} @ {fps}fps, 총 {total} frame")

    # 출력 fps 를 3/4 로 → 재생 속도 0.75배 (슬로우). 외삽 계산은 원본 fps 그대로.
    output_fps = max(1, int(fps * 3 / 4))
    writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), output_fps, (w, h))

    frame_idx = 0
    start = time.time()
    try:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            frame_idx += 1

            model.track(
                source=frame,
                persist=True,
                tracker="botsort.yaml",
                conf=conf_threshold,
                iou=iou_threshold,
                verbose=False,
            )

            # plot() 안 씀 — 트래커가 관리하는 strack (Tracked + Lost) 만 직접 그림
            annotated = frame.copy()
            draw_tracks(annotated, model, model.names)
            draw_extrapolation(annotated, model, fps)  # CV 화살표
            # draw_extrapolation_ctrv(annotated, model, fps)  # CTRV 곡선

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


def main():
    print("=== Step 4 — 외삽 (CV + CTRV 비교) ===\n")
    n_frames, elapsed = run_with_extrapolation(
        MODEL_PATH,
        VIDEO_PATH,
        OUTPUT_PATH,
        conf_threshold=0.3,
        iou_threshold=0.03,
    )
    print(f"  완료: {n_frames} frame, {elapsed:.1f}초 ({n_frames / elapsed:.1f} fps)")
    print(f"  결과: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
