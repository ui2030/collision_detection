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
from viz import draw_tracks  # 시각화 유틸 분리 (plot 대체)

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
VIDEO_PATH = PROJECT_ROOT / "data" / "raw" / "main6.mp4"
OUTPUT_PATH = HERE / "step02_main6.mp4"


# ═══════════════════════════════════════════════════════════════
# 1단계 — 트래커로 영상 전체 처리 (BoT-SORT)
#  → Lost 박스 그리기는 viz.draw_lost_tracks 로 분리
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
            model.track(
                source=frame,
                persist=True,
                tracker=tracker_yaml,
                conf=conf_threshold,
                iou=iou_threshold,
                verbose=False,
            )

            # plot() 안 씀 — 트래커가 관리하는 strack (Tracked + Lost) 만 직접 그림
            # → 활성화·게이트 통과한 트랙만 보임, 가짜 자동 차단
            annotated = frame.copy()
            draw_tracks(annotated, model, model.names)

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
