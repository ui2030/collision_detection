"""trained_v1 + ByteTrack + Red Zone — foot-point 기반, 조절 가능 config.

ByteTrack은 ultralytics 내장 — model.track()으로 검출+추적 한 번에.
DeepSORT보다 ID 일관성 ↑ (사람처럼 모양 변화 큰 객체 강함).
"""

import math
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

# ── 조절 가능 파라미터 ────────────────────────────────────────────
ZONE_CONFIG = {
    # 최소 footprint (수직 그림자 = 객체 지면 면적)
    "footprint_width_ratio": 1.0,  # bbox 가로의 100%
    "footprint_depth_ratio": 0.6,  # bbox 가로의 60% (앞뒤 길이)
    # 전방향 buffer
    "buffer_min_px": 0,  # 정지 시 추가 buffer 없음 (footprint = 최소 zone)
    "buffer_speed_factor": 0.3,  # 속도 px/frame × 0.3 추가
    # 진행 방향 가중 (속도 비례)
    "forward_extension_factor": 2.0,  # 속도 × 2 = 앞쪽 추가 길이
    # 시각화
    "fill_alpha": 0.25,
    "color_zone": (0, 0, 255),  # 빨강 (BGR)
    "color_alarm": (0, 255, 255),  # 노랑 (위험 감지 시)
}

DETECTOR_CONF = 0.25
NMS_IOU = 0.4  # 같은 프레임 다중 박스 적극 합침 (값 ↓ = 적극적)
DRIVER_CONTAINMENT_THRESHOLD = 0.8  # person이 forklift 안에 80%+ 포함 → 운전자로 판단해 제거

# ── 경로 ────────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[4]
WEIGHTS = ROOT / "notebooks" / "seungbo" / "runs" / "trained_v1" / "weights" / "best.pt"
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "notebooks" / "seungbo" / "data" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CLASS_COLORS = {
    "forklift": (0, 255, 0),
    "person": (0, 165, 255),
    "car": (255, 0, 0),
    "truck": (255, 0, 255),
}


def foot_point(bbox: tuple[int, int, int, int]) -> tuple[int, int]:
    """bbox 하단 중심 = 지면 좌표."""
    x1, _, x2, y2 = bbox
    return ((x1 + x2) // 2, y2)


def compute_zone_axes(bbox: tuple[int, int, int, int], speed: float, cfg: dict) -> tuple[int, int]:
    """타원 축 길이 (forward, lateral)."""
    x1, _, x2, _ = bbox
    bbox_w = x2 - x1

    fp_w = bbox_w * cfg["footprint_width_ratio"]
    fp_d = bbox_w * cfg["footprint_depth_ratio"]

    buffer = cfg["buffer_min_px"] + speed * cfg["buffer_speed_factor"]
    forward_ext = speed * cfg["forward_extension_factor"]

    forward = int(fp_d / 2 + buffer + forward_ext)
    lateral = int(fp_w / 2 + buffer)
    return forward, lateral


def bbox_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    """두 박스 IoU."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    inter = iw * ih
    a_area = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    b_area = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = a_area + b_area - inter
    return inter / union if union > 0 else 0.0


def dedup_same_class(entries: list, iou_threshold: float = 0.4) -> list:
    """같은 클래스 트랙끼리 IoU 높으면 첫 번째만 남김 (phantom 제거)."""
    keep: list = []
    for e in entries:
        is_dup = False
        for k in keep:
            if k["label"] == e["label"] and bbox_iou(e["bbox"], k["bbox"]) > iou_threshold:
                is_dup = True
                break
        if not is_dup:
            keep.append(e)
    return keep


def is_driver(
    person_bbox: tuple[int, int, int, int],
    forklifts: list,
    threshold: float = DRIVER_CONTAINMENT_THRESHOLD,
) -> bool:
    """person bbox가 어떤 forklift bbox 안에 threshold 이상 포함되면 운전자로 판단."""
    px1, py1, px2, py2 = person_bbox
    person_area = max(0, px2 - px1) * max(0, py2 - py1)
    if person_area == 0:
        return False
    for f in forklifts:
        fx1, fy1, fx2, fy2 = f["bbox"]
        ix1, iy1 = max(px1, fx1), max(py1, fy1)
        ix2, iy2 = min(px2, fx2), min(py2, fy2)
        iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
        intersection = iw * ih
        if intersection / person_area >= threshold:
            return True
    return False


def in_ellipse(
    point: tuple[int, int],
    center: tuple[int, int],
    axes: tuple[int, int],
    angle_deg: float,
) -> bool:
    """점이 회전된 타원 안에 있는지."""
    px, py = point
    cx, cy = center
    a, b = axes
    if a == 0 or b == 0:
        return False
    rad = math.radians(-angle_deg)
    dx = (px - cx) * math.cos(rad) - (py - cy) * math.sin(rad)
    dy = (px - cx) * math.sin(rad) + (py - cy) * math.cos(rad)
    return (dx / a) ** 2 + (dy / b) ** 2 <= 1.0


def process(video_name: str) -> None:
    input_path = RAW_DIR / f"{video_name}.mp4"
    output_path = OUT_DIR / f"redzone_v1_{video_name}.mp4"

    model = YOLO(str(WEIGHTS))

    cap = cv2.VideoCapture(str(input_path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")  # type: ignore[attr-defined]
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (w, h))

    # 트랙별 history (속도·smoothing용)
    track_history: dict[int, list[tuple[int, int]]] = {}
    bbox_history: dict[int, list[tuple[int, int, int, int]]] = {}
    SMOOTH_N = 5  # 최근 5프레임 평균
    alarm_count = 0

    for idx in range(total):
        ret, frame = cap.read()
        if not ret:
            break

        # 1) 검출+추적 한 번에 (ultralytics 내장 ByteTrack)
        r = model.track(
            frame,
            conf=DETECTOR_CONF,
            iou=NMS_IOU,
            agnostic_nms=True,
            persist=True,
            tracker="bytetrack.yaml",
            verbose=False,
        )[0]

        # 2) 트랙 분리: forklift vs person
        forklifts = []
        people_feet = []
        if r.boxes is None or r.boxes.id is None:
            writer.write(frame)
            if idx % 30 == 0:
                print(f"frame {idx}/{total}")
            continue

        for i in range(len(r.boxes)):
            cls_id = int(r.boxes.cls[i].item())
            label = model.names[cls_id]
            tid = int(r.boxes.id[i].item())
            raw_bbox = tuple(int(v) for v in r.boxes.xyxy[i].tolist())

            # bbox smoothing (지터 완화: 최근 N 프레임 평균)
            bhist = bbox_history.setdefault(tid, [])
            bhist.append(raw_bbox)
            if len(bhist) > SMOOTH_N:
                bhist.pop(0)
            sx1 = sum(b[0] for b in bhist) // len(bhist)
            sy1 = sum(b[1] for b in bhist) // len(bhist)
            sx2 = sum(b[2] for b in bhist) // len(bhist)
            sy2 = sum(b[3] for b in bhist) // len(bhist)
            x1, y1, x2, y2 = sx1, sy1, sx2, sy2  # smoothed 좌표 사용
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            foot = foot_point((x1, y1, x2, y2))

            # 중심 history 누적 (속도용)
            hist = track_history.setdefault(tid, [])
            hist.append((cx, cy))
            if len(hist) > 8:
                hist.pop(0)

            # 속도 (5프레임 전 vs 현재) — smoothed 중심 기준
            if len(hist) >= 5:
                px, py = hist[-5]
                vx, vy = (cx - px) / 5, (cy - py) / 5
            else:
                vx, vy = 0.0, 0.0

            entry = {
                "id": tid,
                "label": label,
                "bbox": (x1, y1, x2, y2),
                "foot": foot,
                "vel": (vx, vy),
            }
            if label == "forklift":
                forklifts.append(entry)
            elif label == "person":
                people_feet.append(entry)

        # 3.4) 같은 클래스 phantom 트랙 제거 (IoU > 0.4면 중복으로 판단)
        forklifts = dedup_same_class(forklifts)
        people_feet = dedup_same_class(people_feet)

        # 3.5) 운전자 필터 — person이 forklift 안에 80%+ 포함되면 제거
        people_feet = [p for p in people_feet if not is_driver(p["bbox"], forklifts)]

        # 3.6) 박스 + ID 그리기 (필터 후)
        for entry in forklifts + people_feet:
            x1, y1, x2, y2 = entry["bbox"]
            label = entry["label"]
            color = CLASS_COLORS.get(label, (200, 200, 200))
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(
                frame,
                f"{label} #{entry['id']}",
                (x1, max(0, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
            )

        # 4) Red Zone 그리기 (forklift 마다)
        triggered_pairs = []
        for fk in forklifts:
            vx, vy = fk["vel"]
            speed = math.sqrt(vx * vx + vy * vy)
            direction_deg = math.degrees(math.atan2(vy, vx)) if speed > 0.5 else 0
            forward, lateral = compute_zone_axes(fk["bbox"], speed, ZONE_CONFIG)

            # 위험 판단: 어떤 person이라도 zone 안?
            danger = False
            for p in people_feet:
                if in_ellipse(p["foot"], fk["foot"], (forward, lateral), direction_deg):
                    danger = True
                    triggered_pairs.append((fk["id"], p["id"]))

            zone_color = ZONE_CONFIG["color_alarm"] if danger else ZONE_CONFIG["color_zone"]

            # 반투명 채우기
            overlay = frame.copy()
            cv2.ellipse(
                overlay,
                center=fk["foot"],
                axes=(forward, lateral),
                angle=direction_deg,
                startAngle=0,
                endAngle=360,
                color=zone_color,
                thickness=-1,
            )
            cv2.addWeighted(
                overlay, ZONE_CONFIG["fill_alpha"], frame, 1 - ZONE_CONFIG["fill_alpha"], 0, frame
            )

            # foot-point 점 + 방향 화살표
            fx, fy = fk["foot"]
            cv2.circle(frame, fk["foot"], 4, (255, 255, 255), -1)
            if speed > 0.5:
                tip = (int(fx + vx * 8), int(fy + vy * 8))
                cv2.arrowedLine(frame, fk["foot"], tip, (255, 255, 255), 2, tipLength=0.3)

        # 5) person foot-point 점
        for p in people_feet:
            cv2.circle(frame, p["foot"], 4, (255, 255, 255), -1)

        # 6) 알람 표시
        if triggered_pairs:
            alarm_count += 1
            text = f"ALARM: {len(triggered_pairs)} pair(s)"
            cv2.rectangle(frame, (10, 10), (350, 50), (0, 0, 200), -1)
            cv2.putText(frame, text, (20, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

        writer.write(frame)
        if idx % 30 == 0:
            print(f"frame {idx}/{total}")

    cap.release()
    writer.release()
    print(f"\nDONE -> {output_path}")
    print(f"알람 발생 프레임: {alarm_count}/{total}")


def main() -> None:
    videos = [sys.argv[1]] if len(sys.argv) > 1 else sorted(p.stem for p in RAW_DIR.glob("*.mp4"))

    for v in videos:
        print(f"\n===== {v} =====")
        process(v)


if __name__ == "__main__":
    main()
