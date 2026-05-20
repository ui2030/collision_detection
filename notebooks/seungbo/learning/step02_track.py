"""step02_track.py — 추적 학습 (BoT-SORT).

Step 1 의 검출(YOLO) 만으론 시간 축 연결이 없음. 트래커 도입으로:
- ID 유지 (frame 간 같은 객체 식별)
- 속도 자동 추정 (Kalman → vx, vy)
- jitter 감소 (검출+예측 가중평균)
- 검출 누락 frame 위치 예측 (Lost 상태)

지금은 main() 에서 **1단계 (트래커로 영상 처리)** 만 호출.
이해 확인 후 단계 추가.

실행:
    cd notebooks/seungbo/learning
    python step02_track.py
"""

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
VIDEO_PATH = PROJECT_ROOT / "data" / "raw" / "main3.mp4"
OUTPUT_PATH = HERE / "step02_main3.mp4"


# ═══════════════════════════════════════════════════════════════
# 2단계 — Lost 트랙 점선 그리기 (이슈 3 보완)
# ═══════════════════════════════════════════════════════════════
def draw_dotted_rect(img, pt1, pt2, color, thickness=2, gap=10):
    """직사각형을 점선으로 그림 (Lost 상태 시각화용).

    실선은 cv2.rectangle 한 줄이지만, 점선은 cv2 기본 함수 없어서
    짧은 선분 여러 개를 그려 점선 효과.
    """
    x1, y1 = pt1
    x2, y2 = pt2
    # 위·아래 변
    for i in range(x1, x2, gap * 2):
        cv2.line(img, (i, y1), (min(i + gap, x2), y1), color, thickness)
        cv2.line(img, (i, y2), (min(i + gap, x2), y2), color, thickness)
    # 좌·우 변
    for i in range(y1, y2, gap * 2):
        cv2.line(img, (x1, i), (x1, min(i + gap, y2)), color, thickness)
        cv2.line(img, (x2, i), (x2, min(i + gap, y2)), color, thickness)


def draw_lost_tracks(annotated, model, class_names: dict):
    """BoT-SORT 내부의 lost_stracks 를 가져와 빨강 점선 박스로 그림.

    하는 일:
        1. model.predictor.trackers[0].lost_stracks 접근
           → ultralytics 가 외부 API 로 노출 안 하는 Lost 상태 트랙들
        2. 각 lost 트랙의 mean[0:4] = (cx, cy, w, h) → bbox (x1,y1,x2,y2) 변환
        3. 점선 박스 + [L] 라벨 그리기

    why annotated 위에 그리나:
        annotated = results[0].plot() 이 이미 Tracked 박스를 그려둠.
        그 위에 Lost 박스 추가 → 한 frame 에 둘 다 표시.
    """
    tracker = model.predictor.trackers[0]
    color = (0, 0, 255)  # BGR 빨강

    for lost in tracker.lost_stracks:
        if lost.mean is None:
            continue
        cx, cy, w, h = lost.mean[:4]
        x1 = int(cx - w / 2)
        y1 = int(cy - h / 2)
        x2 = int(cx + w / 2)
        y2 = int(cy + h / 2)

        draw_dotted_rect(annotated, (x1, y1), (x2, y2), color, thickness=2, gap=10)

        cls_name = class_names.get(int(lost.cls), "?")
        label = f"[L] {cls_name} #{lost.track_id}"
        cv2.putText(
            annotated,
            label,
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2,
        )


# ═══════════════════════════════════════════════════════════════
# 1단계 — 트래커로 영상 전체 처리 (BoT-SORT)
# ═══════════════════════════════════════════════════════════════
def run_tracking_on_video(
    model_path: Path,
    video_path: Path,
    output_path: Path,
    tracker_yaml: str = "botsort.yaml",
    conf_threshold: float = 0.5,
    iou_threshold: float = 0.45,
):
    """영상 전체에 트래킹 적용 + 박스+ID 그려서 mp4 저장.

    하는 일:
        1. YOLO 모델 로드
        2. cv2.VideoCapture 로 영상 열기 + 메타(가로·세로·fps)
        3. cv2.VideoWriter 로 출력 mp4 준비
        4. 모든 frame loop:
           - model.track(source=frame, persist=True, tracker=...)
             → 검출 + 트래킹 한 번에 (persist=True 가 frame 간 ID 유지의 핵심)
           - result.plot() = ultralytics 가 박스 + ID 라벨 자동 그림
           - writer.write(annotated) 로 저장
        5. 1초마다 진행 상황 출력

    반환:
        (총 frame 수, 처리 시간 초)
    """
    if not model_path.exists():
        raise FileNotFoundError(f"모델 없음: {model_path}")
    if not video_path.exists():
        raise FileNotFoundError(f"영상 없음: {video_path}")

    import time

    print(f"  모델   : {model_path.name}")
    print(f"  트래커 : {tracker_yaml}")
    model = YOLO(str(model_path))

    cap = cv2.VideoCapture(str(video_path))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"  영상   : {w}×{h} @ {fps}fps, 총 {total} frame")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (w, h))

    frame_idx = 0
    start = time.time()
    try:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            frame_idx += 1

            # model.track() — 검출 + 트래킹 한 번에.
            # persist=True : 이전 frame 의 트랙 상태를 유지 (ID 매칭).
            results = model.track(
                source=frame,
                persist=True,
                tracker=tracker_yaml,
                conf=conf_threshold,
                iou=iou_threshold,
                verbose=False,
            )
            annotated = results[0].plot()

            # Lost 트랙도 그리기 (이슈 3 보완) — 검출 누락 frame 의 박스 유지
            draw_lost_tracks(annotated, model, model.names)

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
    print("=== Step 2 — 추적 (BoT-SORT) ===\n")

    print("[1단계] 트래커로 영상 전체 처리")
    n_frames, elapsed = run_tracking_on_video(
        MODEL_PATH,
        VIDEO_PATH,
        OUTPUT_PATH,
        tracker_yaml="botsort.yaml",
        conf_threshold=0.5,
        iou_threshold=0.45,
    )
    print(f"  완료: {n_frames} frame, {elapsed:.1f}초 ({n_frames / elapsed:.1f} fps)")
    print(f"  결과: {OUTPUT_PATH}")
    print("→ 완료\n")


if __name__ == "__main__":
    main()
