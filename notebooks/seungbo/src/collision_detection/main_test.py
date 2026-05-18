"""YOLO + BoT-SORT 추적 + 충돌 위험 시각화 + 프론트 송출용 JSON 생성.

진입점:
  process_frame(frame, model, state, w, h, fps, render=True)
    → (rendered_frame | None, frame_data dict)

내부 단계 (각 단계는 작은 함수로 분리):
  - detect_and_track   : YOLO + BoT-SORT 호출
  - extract_tracked    : Tracked 트랙 → forklifts/persons 리스트 + drawn_ids
  - extract_lost       : Lost 트랙 → forklifts/persons (Kalman 예측만)
  - compute_all_collisions : 모든 페어 CPA + zone overlap
  - build_frame_data   : 프론트 송출용 JSON dict
  - render_overlay     : 시각화 (옵션, in-place)

backend 통합 (실시간 stream) 진입점은 inference_stream.py 사용.
이 파일 직접 실행 시 run_offline() 으로 mp4 저장.
"""

import json

import cv2
from extrapolation import (
    compute_cpa,
    compute_zone_overlap,
    draw_collision_alert,
    draw_person_arrow,
    draw_zones,
)
from ultralytics import YOLO

# ───────────────────────────────── 설정 ─────────────────────────────────
MODEL_PATH = r"runs/detect/forklift_custom_v1/weights/best.pt"
VIDEO_PATH = r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\data\raw\main3.mp4"
OUTPUT_PATH = "id2_visualized_tracking.mp4"

STRICT_CONF = 0.6  # 화이트리스트 등록 문턱
CLS_FORKLIFT = 0  # YOLO 학습 시 라벨 순서

COLOR_ACTIVE = (0, 255, 0)  # 초록 — 활성 트랙 실선
COLOR_PREDICT = (0, 0, 255)  # 빨강 — Lost/predict 트랙 점선


# ────────────────────────────── 시각화 헬퍼 ───────────────────────────────
def draw_dotted_rect(img, pt1, pt2, color, thickness=2, gap=10):
    x1, y1 = pt1
    x2, y2 = pt2
    for i in range(x1, x2, gap * 2):
        cv2.line(img, (i, y1), (min(i + gap, x2), y1), color, thickness)
        cv2.line(img, (i, y2), (min(i + gap, x2), y2), color, thickness)
    for i in range(y1, y2, gap * 2):
        cv2.line(img, (x1, i), (x1, min(i + gap, y2)), color, thickness)
        cv2.line(img, (x2, i), (x2, min(i + gap, y2)), color, thickness)


def put_label(frame, text, pos, color):
    cv2.putText(frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)


def _bbox_xyxy(t):
    """track dict (cx, cy, w, h) → (x1, y1, x2, y2)."""
    return (
        int(t["cx"] - t["w"] / 2),
        int(t["cy"] - t["h"] / 2),
        int(t["cx"] + t["w"] / 2),
        int(t["cy"] + t["h"] / 2),
    )


# ════════════════════════════════════════════════════════════════════════
#  STAGE 1: 검출·추적
# ════════════════════════════════════════════════════════════════════════
def detect_and_track(frame, model):
    """YOLO + BoT-SORT 호출 → (result, tracker).

    persist=True 로 frame 간 트랙 ID 유지.
    conf=0.1 로 입구 열어두고 후단에서 화이트리스트 게이트.
    """
    results = model.track(
        source=frame,
        persist=True,
        iou=0.45,
        conf=0.1,
        vid_stride=2,
        tracker="botsort.yaml",
        verbose=False,
    )
    return results[0], model.predictor.trackers[0]


# ════════════════════════════════════════════════════════════════════════
#  STAGE 2: 트랙 추출 (Tracked + Lost)
# ════════════════════════════════════════════════════════════════════════
def extract_tracked(result, tracker, confirmed_ids):
    """매칭 성공 트랙 → (forklifts, persons, drawn_ids).

    confirmed_ids: 화이트리스트 set (in-place 갱신 — STRICT_CONF 넘는 ID 추가).
    drawn_ids: 이 frame 에 이미 처리한 ID (Lost 단계 중복 방지용).
    """
    forklifts, persons = [], []
    drawn_ids = set()

    if result.boxes.id is None:
        return forklifts, persons, drawn_ids

    strack_by_id = {s.track_id: s for s in tracker.tracked_stracks}
    boxes = result.boxes.xyxy.cpu().numpy()
    ids = result.boxes.id.cpu().numpy().astype(int)
    clss = result.boxes.cls.cpu().numpy().astype(int)
    confs = result.boxes.conf.cpu().numpy()

    for box, obj_id, cls, conf in zip(boxes, ids, clss, confs, strict=False):
        x1, y1, x2, y2 = map(int, box)
        is_trusted = conf >= STRICT_CONF or obj_id in confirmed_ids
        if not is_trusted:
            continue  # 신규 약한 검출 — 오탐 차단

        strack = strack_by_id.get(obj_id)
        if strack is None or strack.mean is None:
            continue

        vx, vy = float(strack.mean[4]), float(strack.mean[5])
        track = {
            "id": int(obj_id),
            "cx": (x1 + x2) // 2,
            "cy": (y1 + y2) // 2,
            "vx": vx,
            "vy": vy,
            "w": x2 - x1,
            "h": y2 - y1,
            "conf": float(conf),
            "state": "active" if conf >= STRICT_CONF else "predict",
        }
        (forklifts if cls == CLS_FORKLIFT else persons).append(track)

        if conf >= STRICT_CONF:
            confirmed_ids.add(int(obj_id))
        drawn_ids.add(int(obj_id))

    return forklifts, persons, drawn_ids


def extract_lost(tracker, confirmed_ids, drawn_ids):
    """Lost 트랙 (검출 누락, Kalman 예측만) → (forklifts, persons).

    track_buffer (botsort.yaml=60) 동안 유지된 트랙.
    화이트리스트 ID 만 + 이번 frame 에 Tracked 로 이미 처리된 ID 는 skip.
    """
    forklifts, persons = [], []

    for lost in tracker.lost_stracks:
        if lost.mean is None or lost.track_id not in confirmed_ids:
            continue
        if lost.track_id in drawn_ids:
            continue

        cx_l, cy_l, w_l, h_l = (float(lost.mean[i]) for i in range(4))
        track = {
            "id": int(lost.track_id),
            "cx": int(cx_l),
            "cy": int(cy_l),
            "vx": float(lost.mean[4]),
            "vy": float(lost.mean[5]),
            "w": int(w_l),
            "h": int(h_l),
            "conf": None,
            "state": "lost",
        }
        (forklifts if int(lost.cls) == CLS_FORKLIFT else persons).append(track)

    return forklifts, persons


# ════════════════════════════════════════════════════════════════════════
#  STAGE 3: 충돌 판정
# ════════════════════════════════════════════════════════════════════════
def compute_all_collisions(forklifts, persons, fps):
    """모든 forklift × person 페어 → 충돌 리스트.

    CPA 우선 (둘 다 움직이는 경우 정확). 못 잡으면 zone overlap (정지 person 케이스).
    """
    collisions = []
    for fk in forklifts:
        for ps in persons:
            cpa = compute_cpa(fk, ps, fps)
            if cpa is not None:
                cpa["detected_by"] = "cpa"
                collisions.append(cpa)
                continue
            zone = compute_zone_overlap(fk, ps, fps)
            if zone is not None:
                zone["detected_by"] = "zone"
                collisions.append(zone)
    return collisions


# ════════════════════════════════════════════════════════════════════════
#  STAGE 4: 시각화 (옵션 — backend 통합 시 frontend 가 그림)
# ════════════════════════════════════════════════════════════════════════
def _render_forklift(frame, fk, fps):
    draw_zones(
        frame,
        {
            "cx": fk["cx"],
            "cy": fk["cy"],
            "vx": fk["vx"],
            "vy": fk["vy"],
            "bbox_w": fk["w"],
            "bbox_h": fk["h"],
        },
        time_levels=(1.0, 2.0),
        fps=fps,
    )
    x1, y1, x2, y2 = _bbox_xyxy(fk)
    if fk["state"] == "active":
        cv2.rectangle(frame, (x1, y1), (x2, y2), COLOR_ACTIVE, 2)
        put_label(frame, f"Forklift #{fk['id']} {fk['conf']:.2f}", (x1, y1 - 10), COLOR_ACTIVE)
    else:
        draw_dotted_rect(frame, (x1, y1), (x2, y2), COLOR_PREDICT)
        tag = "P" if fk["state"] == "predict" else "L"
        put_label(frame, f"[{tag}] Forklift #{fk['id']}", (x1, y1 - 10), COLOR_PREDICT)


def _render_person(frame, ps, fps):
    draw_person_arrow(
        frame,
        {
            "cx": ps["cx"],
            "cy": ps["cy"],
            "vx": ps["vx"],
            "vy": ps["vy"],
            "bbox_w": ps["w"],
            "bbox_h": ps["h"],
        },
        fps=fps,
    )
    x1, y1, x2, y2 = _bbox_xyxy(ps)
    if ps["state"] == "active":
        cv2.rectangle(frame, (x1, y1), (x2, y2), COLOR_ACTIVE, 2)
        put_label(frame, f"Person #{ps['id']} {ps['conf']:.2f}", (x1, y1 - 10), COLOR_ACTIVE)
    else:
        draw_dotted_rect(frame, (x1, y1), (x2, y2), COLOR_PREDICT)
        tag = "P" if ps["state"] == "predict" else "L"
        put_label(frame, f"[{tag}] Person #{ps['id']}", (x1, y1 - 10), COLOR_PREDICT)


def render_overlay(frame, forklifts, persons, most_urgent_collision, fps):
    """frame 에 zone/화살표/박스/알람 시각화 (in-place)."""
    for fk in forklifts:
        _render_forklift(frame, fk, fps)
    for ps in persons:
        _render_person(frame, ps, fps)
    if most_urgent_collision is not None:
        draw_collision_alert(frame, most_urgent_collision)


# ════════════════════════════════════════════════════════════════════════
#  STAGE 5: frame_data 빌드 (프론트 송출용 JSON)
# ════════════════════════════════════════════════════════════════════════
def _to_object(t, cls_name):
    return {
        "id": t["id"],
        "class": cls_name,
        "bbox": list(_bbox_xyxy(t)),
        "conf": round(t["conf"], 3) if t["conf"] is not None else None,
        "state": t["state"],
        "velocity": {"vx": round(t["vx"], 2), "vy": round(t["vy"], 2)},
    }


def _to_collision(c):
    return {
        "fk_id": c["fk_id"],
        "ps_id": c["ps_id"],
        "ttc_sec": round(c["ttc_sec"], 2),
        "collision_point": [c["collision_x"], c["collision_y"]],
        "distance_px": round(c["distance"], 1),
        "detected_by": c["detected_by"],
    }


def build_frame_data(frame_idx, fps, w, h, forklifts, persons, collisions):
    """매 frame 프론트 송출용 JSON dict."""
    return {
        "frame_idx": frame_idx,
        "timestamp_sec": round(frame_idx / fps, 3),
        "frame_size": {"w": w, "h": h},
        "objects": (
            [_to_object(fk, "forklift") for fk in forklifts]
            + [_to_object(ps, "person") for ps in persons]
        ),
        "collisions": [_to_collision(c) for c in collisions],
    }


# ════════════════════════════════════════════════════════════════════════
#  통합 진입점 — process_frame
# ════════════════════════════════════════════════════════════════════════
def process_frame(frame, model, state, w, h, fps, render=True):
    """한 frame 처리 — STAGE 1~5 조합.

    Args:
        frame: BGR ndarray (H, W, 3)
        model: 초기화된 ultralytics YOLO
        state: {'confirmed_ids': set, 'frame_idx': int} — 호출자가 관리
        w, h, fps: 영상 메타
        render: True 면 frame 위에 시각화 (in-place).

    Returns:
        (frame | None, frame_data dict)
    """
    state["frame_idx"] += 1

    result, tracker = detect_and_track(frame, model)
    forklifts, persons, drawn_ids = extract_tracked(result, tracker, state["confirmed_ids"])
    fk_lost, ps_lost = extract_lost(tracker, state["confirmed_ids"], drawn_ids)
    forklifts.extend(fk_lost)
    persons.extend(ps_lost)

    collisions = compute_all_collisions(forklifts, persons, fps)
    most_urgent = min(collisions, key=lambda c: c["ttc_sec"]) if collisions else None

    if render:
        render_overlay(frame, forklifts, persons, most_urgent, fps)

    frame_data = build_frame_data(state["frame_idx"], fps, w, h, forklifts, persons, collisions)
    return (frame if render else None), frame_data


# ════════════════════════════════════════════════════════════════════════
#  오프라인 CLI 진입점
# ════════════════════════════════════════════════════════════════════════
def run_offline(model_path, video_path, output_path, json_path=None, print_ndjson=True):
    """오프라인 mp4 처리 — mp4 저장 + (옵션) ndjson 파일/print."""
    model = YOLO(model_path)
    cap = cv2.VideoCapture(video_path)
    w, h, fps = int(cap.get(3)), int(cap.get(4)), int(cap.get(5))
    writer = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    state = {"confirmed_ids": set(), "frame_idx": 0}
    json_file = open(json_path, "w", encoding="utf-8") if json_path else None  # noqa: SIM115

    try:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            rendered, data = process_frame(frame, model, state, w, h, fps, render=True)
            writer.write(rendered)
            line = json.dumps(data, ensure_ascii=False)
            if print_ndjson:
                print(line)
            if json_file:
                json_file.write(line + "\n")
    finally:
        cap.release()
        writer.release()
        if json_file:
            json_file.close()


if __name__ == "__main__":
    run_offline(MODEL_PATH, VIDEO_PATH, OUTPUT_PATH)
