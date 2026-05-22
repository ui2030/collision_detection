"""step05_pretrained_baseline.py — COCO 사전학습 모델로 test1 baseline.

목적: 자체 학습 (forklift_custom) 한계 확인 + test1 fine-tune 전 베이스라인.
COCO 80 클래스 사전학습 모델 (yolo11n.pt) → person·truck 만 표시,
truck 라벨은 'forklift' 로 표시 (지게차 클래스 fine-tune 전 임시 매핑).

표시:
  - Tracked: plot() — ultralytics 자체 시각화 (라벨/conf/ID 자동)
  - Lost   : 직접 Annotator 로 추가 그리기 ([L] 표시)

실행:
    cd notebooks/seungbo/learning
    python step05_pretrained_baseline.py
"""

import time
from pathlib import Path

import cv2
from ultralytics import YOLO
from ultralytics.utils.plotting import Annotator, colors

# ─── 경로 ────────────────────────────────────────────────
HERE = Path(__file__).resolve().parent
SEUNGBO = HERE.parent
PROJECT_ROOT = SEUNGBO.parent.parent

# COCO 사전학습 (없으면 ultralytics 가 자동 다운로드)
MODEL_PATH = HERE / "yolo11n.pt"
VIDEO_PATH = PROJECT_ROOT / "data" / "raw" / "test1.mp4"
OUTPUT_PATH = HERE / "real_inference.mp4"

# COCO 클래스 ID — 표시할 것만
#   0: person, 7: truck (→ 'forklift' 로 라벨만 갈아치움)
ALLOWED_CLASSES = [0, 7]
LABEL_REMAP = {7: "forklift"}
CONF_THRESHOLD = 0.72
IOU_THRESHOLD = 0.4


def draw_lost(annotated, model, allowed):
    """plot() 후 Lost 트랙 박스 추가 그리기 — `[L]` 표시."""
    tracker = model.predictor.trackers[0]
    annotator = Annotator(annotated)
    for s in tracker.lost_stracks:
        if s.mean is None:
            continue
        cls_id = int(s.cls)
        if cls_id not in allowed:
            continue
        cx, cy, w, h = s.mean[:4]
        bbox = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        name = model.model.names.get(cls_id, "?")
        label = f"id:{int(s.track_id)} {name} {float(s.score):.2f} [L]"
        annotator.box_label(bbox, label, color=colors(cls_id, True))


def run_baseline(model_path: Path, video_path: Path, output_path: Path):
    """COCO 사전학습 모델 + 트래커 + plot 으로 mp4 저장."""
    if not video_path.exists():
        raise FileNotFoundError(f"영상 없음: {video_path}")

    model = YOLO(str(model_path))

    # truck → forklift 로 라벨 표시만 갈아치움.
    # ★ model.names 는 property 라 직접 할당 안 먹음 → 내부 model.model.names dict 수정.
    for cls_id, new_name in LABEL_REMAP.items():
        model.model.names[cls_id] = new_name

    print(f"  모델       : {model_path.name}")
    print(f"  표시 클래스 : {[model.names[c] for c in ALLOWED_CLASSES]}")

    cap = cv2.VideoCapture(str(video_path))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"  영상       : {w}×{h} @ {fps}fps, 총 {total} frame")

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
                conf=CONF_THRESHOLD,
                iou=IOU_THRESHOLD,
                classes=ALLOWED_CLASSES,  # person, truck 만 검출
                verbose=False,
            )

            # Tracked: plot() — ultralytics 자체 시각화
            annotated = results[0].plot()
            # Lost: 직접 Annotator 로 [L] 표시 추가
            draw_lost(annotated, model, ALLOWED_CLASSES)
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
    print("=== Step 5 — COCO 사전학습 baseline (test1) ===\n")
    n_frames, elapsed = run_baseline(MODEL_PATH, VIDEO_PATH, OUTPUT_PATH)
    print(f"\n  완료: {n_frames} frame, {elapsed:.1f}초 ({n_frames / elapsed:.1f} fps)")
    print(f"  결과: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
