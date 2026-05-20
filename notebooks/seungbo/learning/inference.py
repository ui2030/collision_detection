"""inference.py — 통합본 인퍼런스 (프론트 송출 JSON).

학습 트랙(Step 1~4) 의 결과물을 합쳐 **매 frame JSON 한 개** 생성.
시각화 X. 필요한 코드만.

사용 예 (백엔드 안에서):
    from inference import init_model, init_state, process_frame
    model = init_model(MODEL_PATH)
    state = init_state()
    while True:
        frame = ...  # RTSP/카메라 frame
        data = process_frame(frame, model, state, fps=30)
        await websocket.send_json(data)

데모:
    python inference.py   # 영상 처리해서 매 frame stdout 에 ndjson
"""

import json
from pathlib import Path

import cv2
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


# ═══════════════════════════════════════════════════════════════
# 초기화
# ═══════════════════════════════════════════════════════════════
def init_model(model_path: Path = MODEL_PATH):
    """모델 1회 로드. backend 시작 시 호출."""
    return YOLO(str(model_path))


def init_state():
    """stream 시작 시 호출 — frame 카운터 등."""
    return {"frame_idx": 0}


# ═══════════════════════════════════════════════════════════════
# 핵심 — 매 frame 처리해서 JSON dict 반환
# ═══════════════════════════════════════════════════════════════
def process_frame(frame, model, state, fps: int) -> dict:
    """한 frame → 프론트 송출용 dict.

    하는 일:
        1. model.track(persist=True, tracker="botsort.yaml")
           → 검출 + 트래킹 + Kalman update (mean 갱신)
        2. tracked_stracks + lost_stracks 순회 → 객체 정보 모음
        3. 외삽 결과 (1·2초 후 위치) 계산
        4. JSON dict 빌드

    반환:
        {
          frame_idx, timestamp_sec, objects: [...]
        }
    """
    state["frame_idx"] += 1

    results = model.track(
        source=frame,
        persist=True,
        tracker="botsort.yaml",
        conf=0.5,
        iou=0.45,
        verbose=False,
    )

    objects = _extract_objects(model, fps)

    return {
        "frame_idx": state["frame_idx"],
        "timestamp_sec": round(state["frame_idx"] / fps, 3),
        "frame_size": {
            "w": int(results[0].orig_shape[1]),
            "h": int(results[0].orig_shape[0]),
        },
        "objects": objects,
    }


def _extract_objects(model, fps: int) -> list[dict]:
    """tracked + lost 트랙 모두 → JSON dict 리스트.

    각 객체:
        {
          id, class, state,
          bbox: [x1, y1, x2, y2],
          velocity: { vx, vy },
          predicted: { t1s: [x,y], t2s: [x,y] }   # 1초·2초 후
        }
    """
    tracker = model.predictor.trackers[0]
    objects: list[dict] = []

    for strack, state_label in _iter_stracks(tracker):
        if strack.mean is None:
            continue

        cx, cy, w, h = strack.mean[:4]
        vx, vy = strack.mean[4], strack.mean[5]

        x1 = int(cx - w / 2)
        y1 = int(cy - h / 2)
        x2 = int(cx + w / 2)
        y2 = int(cy + h / 2)

        objects.append(
            {
                "id": int(strack.track_id),
                "class": model.names.get(int(strack.cls), "?"),
                "state": state_label,
                "bbox": [x1, y1, x2, y2],
                "velocity": {
                    "vx": round(float(vx), 2),
                    "vy": round(float(vy), 2),
                },
                "predicted": {
                    "t1s": [int(cx + vx * fps), int(cy + vy * fps)],
                    "t2s": [int(cx + vx * fps * 2), int(cy + vy * fps * 2)],
                },
            }
        )

    return objects


def _iter_stracks(tracker):
    """tracked + lost 트랙 순회 (state 라벨과 함께)."""
    for s in tracker.tracked_stracks:
        yield s, "tracked"
    for s in tracker.lost_stracks:
        yield s, "lost"


# ═══════════════════════════════════════════════════════════════
# 데모 — mp4 → stdout ndjson
# ═══════════════════════════════════════════════════════════════
def run_demo(model_path: Path = MODEL_PATH, video_path: Path = VIDEO_PATH):
    """영상 처리하며 매 frame JSON 한 줄씩 stdout 에 출력."""
    model = init_model(model_path)
    state = init_state()
    cap = cv2.VideoCapture(str(video_path))
    fps = int(cap.get(cv2.CAP_PROP_FPS))

    try:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            data = process_frame(frame, model, state, fps)
            print(json.dumps(data, ensure_ascii=False))
    finally:
        cap.release()


if __name__ == "__main__":
    run_demo()
