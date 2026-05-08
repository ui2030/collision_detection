"""trained_v1 모델로 영상 추론 + 박스 그리기."""

import sys
from collections import Counter
from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[4]
WEIGHTS = ROOT / "notebooks" / "seungbo" / "runs" / "trained_v1" / "weights" / "best.pt"
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "notebooks" / "seungbo" / "data" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)

COLORS = {
    "forklift": (0, 255, 0),
    "person": (0, 165, 255),
    "car": (255, 0, 0),
    "truck": (255, 0, 255),
}


def infer_video(model: YOLO, video_name: str) -> None:
    input_path = RAW_DIR / f"{video_name}.mp4"
    output_path = OUT_DIR / f"v1_{video_name}.mp4"

    cap = cv2.VideoCapture(str(input_path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")  # type: ignore[attr-defined]
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (w, h))

    class_count: Counter[str] = Counter()
    detected = 0

    for _ in range(total):
        ret, frame = cap.read()
        if not ret:
            break

        r = model.predict(frame, conf=0.25, verbose=False)[0]
        if r.boxes is not None and len(r.boxes) > 0:
            detected += 1
            for box in r.boxes:
                cls_id = int(box.cls[0].item())
                label = model.names[cls_id]
                conf = float(box.conf[0].item())
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                class_count[label] += 1
                color = COLORS.get(label, (200, 200, 200))
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(
                    frame,
                    f"{label} {conf:.2f}",
                    (x1, max(0, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2,
                )
        writer.write(frame)

    cap.release()
    writer.release()
    rate = (detected / total) * 100 if total else 0
    counts = " ".join(f"{c}:{n}" for c, n in class_count.most_common())
    print(f"  {video_name}: {detected}/{total} ({rate:.1f}%) | {counts}")


def main() -> None:
    model = YOLO(str(WEIGHTS))
    videos = [sys.argv[1]] if len(sys.argv) > 1 else sorted(p.stem for p in RAW_DIR.glob("*.mp4"))

    print(f"trained_v1 추론 시작 (영상 {len(videos)}개)")
    for v in videos:
        infer_video(model, v)


if __name__ == "__main__":
    main()
