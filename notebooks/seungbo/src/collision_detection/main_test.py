import cv2
from extrapolation import draw_zones
from ultralytics import YOLO


def draw_dotted_rect(img, pt1, pt2, color, thickness=2, gap=10):
    x1, y1 = pt1
    x2, y2 = pt2
    for i in range(x1, x2, gap * 2):
        cv2.line(img, (i, y1), (min(i + gap, x2), y1), color, thickness)
        cv2.line(img, (i, y2), (min(i + gap, x2), y2), color, thickness)
    for i in range(y1, y2, gap * 2):
        cv2.line(img, (x1, i), (x1, min(i + gap, y2)), color, thickness)
        cv2.line(img, (x2, i), (x2, min(i + gap, y2)), color, thickness)


model = YOLO(r"runs/detect/forklift_custom_v1/weights/best.pt")
video_path = r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\data\raw\main3.mp4"
cap = cv2.VideoCapture(video_path)

w, h, fps = int(cap.get(3)), int(cap.get(4)), int(cap.get(5))
writer = cv2.VideoWriter(
    "id2_visualized_tracking.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h)
)

STRICT_CONF = 0.6
confirmed_ids = set()

while cap.isOpened():
    success, frame = cap.read()
    if not success:
        break

    results = model.track(
        source=frame,
        persist=True,
        iou=0.45,
        conf=0.1,
        vid_stride=2,
        tracker="botsort.yaml",
        verbose=False,
    )
    result = results[0]

    # BoT-SORT 내부 STrack에서 vx, vy 직접 추출
    # BOTrack.mean = [cx, cy, w, h, vx, vy, vw, vh] (xywh 기반 Kalman state)
    strack_by_id = {s.track_id: s for s in model.predictor.trackers[0].tracked_stracks}

    if result.boxes.id is not None:
        boxes = result.boxes.xyxy.cpu().numpy()
        ids = result.boxes.id.cpu().numpy().astype(int)
        clss = result.boxes.cls.cpu().numpy().astype(int)
        confs = result.boxes.conf.cpu().numpy()

        for box, obj_id, cls, conf in zip(boxes, ids, clss, confs, strict=False):
            x1, y1, x2, y2 = map(int, box)
            name = "Forklift" if cls == 0 else "Person"
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

            # forklift + 검증된 검출 → 진행방향 zone
            if cls == 0 and conf >= STRICT_CONF:
                strack = strack_by_id.get(obj_id)
                if strack is not None and strack.mean is not None:
                    vx, vy = float(strack.mean[4]), float(strack.mean[5])
                    draw_zones(
                        frame,
                        {
                            "cx": cx,
                            "cy": cy,
                            "vx": vx,
                            "vy": vy,
                            "bbox_w": x2 - x1,
                            "bbox_h": y2 - y1,
                        },
                        time_levels=(1.0, 2.0),
                        fps=fps,
                    )

            if conf >= STRICT_CONF:
                confirmed_ids.add(obj_id)
                color = (0, 255, 0)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                label = f"{name} #{obj_id} {conf:.2f}"
                cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            elif obj_id in confirmed_ids:
                color = (0, 0, 255)
                draw_dotted_rect(frame, (x1, y1), (x2, y2), color, thickness=2)
                label = f"[P] {name} #{obj_id}"
                cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

    writer.write(frame)

cap.release()
writer.release()
print("done")
