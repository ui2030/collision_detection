"""step01_detect.py — 검출 학습.

함수 단위로 분리해서 단계별로 추가한다.
지금은 main() 에서 **1단계 (모델 초기화)** 만 호출.
이해 확인 후 다음 단계 (한 frame 추론 → 전체 영상 처리) 차례로 추가.

실행:
    cd notebooks/seungbo/learning
    python step01_detect.py
"""

from pathlib import Path

import cv2
from ultralytics import YOLO

# ─── 경로 (__file__ 기준 동적 계산) ─────────────────────
HERE = Path(__file__).resolve().parent  # learning/
SEUNGBO = HERE.parent  # notebooks/seungbo/
PROJECT_ROOT = SEUNGBO.parent.parent  # collision_detection/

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
OUTPUT_PATH = HERE / "main6.mp4"


# ═══════════════════════════════════════════════════════════════
# 1단계 — 모델 초기화
# ═══════════════════════════════════════════════════════════════
def load_model(model_path: Path):
    """YOLO 모델을 메모리에 로드한다.

    하는 일:
        1. 가중치 파일 존재 확인
        2. ultralytics YOLO 클래스에 파일 경로 전달
           → 내부에서 가중치 메모리 로드 + 추론 그래프 구성
        3. 모델이 알고 있는 클래스 목록 출력

    반환:
        YOLO 모델 객체.
        - model.predict(frame) → 검출만
        - model.track(frame)   → 검출 + 트래킹 ID 부여
        - model.names           → {class_id: class_name} dict
    """
    if not model_path.exists():
        raise FileNotFoundError(f"모델 파일 없음: {model_path}")

    print(f"  파일 : {model_path.name}")
    model = YOLO(str(model_path))

    # model.names 예시: {0: 'forklift', 1: 'person', ...}
    print(f"  클래스: {model.names}")

    return model


# ═══════════════════════════════════════════════════════════════
# 2단계 — 한 frame 추론
# ═══════════════════════════════════════════════════════════════
def load_first_frame(video_path: Path):
    """영상에서 첫 frame 한 장만 읽어온다.

    하는 일:
        1. cv2.VideoCapture 로 영상 파일 열기
        2. cap.read() → 첫 frame numpy 배열로 가져오기
        3. cap.release() 로 파일 닫기

    반환:
        numpy ndarray, shape = (height, width, 3)  BGR 컬러 이미지
    """
    if not video_path.exists():
        raise FileNotFoundError(f"영상 없음: {video_path}")

    cap = cv2.VideoCapture(str(video_path))
    ok, frame = cap.read()
    cap.release()

    if not ok:
        raise RuntimeError(f"frame 읽기 실패: {video_path}")
    return frame


def detect_one_frame(model, frame, conf_threshold: float = 0.5, iou_threshold: float = 0.45):
    """한 frame 에 대해 검출 추론.

    하는 일:
        1. model.predict(source=frame, conf=..., iou=...)
           - conf: 이 값 이상의 박스만 반환 (낮으면 약한 검출도 받음)
           - iou:  NMS 임계 (낮을수록 적극적으로 중복 박스 합침)
        2. results[0] = 이 한 frame 의 결과 (Results 객체)

    반환:
        ultralytics Results 객체. 안에 있는 것:
        - .boxes.xyxy  : (N, 4)  박스 좌표 (x1, y1, x2, y2)
        - .boxes.cls   : (N,)    클래스 id
        - .boxes.conf  : (N,)    검출 신뢰도
    """
    results = model.predict(source=frame, conf=conf_threshold, iou=iou_threshold, verbose=False)
    return results[0]


def print_detections(result, class_names: dict):
    """검출 결과를 사람이 읽기 좋게 출력."""
    if result.boxes is None or len(result.boxes) == 0:
        print("  검출된 박스 없음")
        return

    n = len(result.boxes)
    print(f"  검출된 박스 수: {n}")

    boxes = result.boxes.xyxy.cpu().numpy().astype(int)
    clss = result.boxes.cls.cpu().numpy().astype(int)
    confs = result.boxes.conf.cpu().numpy()

    print(f"  {'#':>2}  {'클래스':<10} {'conf':>6}  {'bbox (x1,y1,x2,y2)'}")
    for i, (box, cls_id, cf) in enumerate(zip(boxes, clss, confs, strict=False), 1):
        cls_name = class_names.get(int(cls_id), "?")
        x1, y1, x2, y2 = box.tolist()  # numpy.int64 → python int
        print(f"  {i:>2}  {cls_name:<10} {cf:>6.2f}  ({x1}, {y1}, {x2}, {y2})")


# ═══════════════════════════════════════════════════════════════
# 3단계 — 영상 전체 처리 + 결과 영상 저장
# ═══════════════════════════════════════════════════════════════
def run_on_video(
    model,
    video_path: Path,
    output_path: Path,
    conf_threshold: float = 0.5,
    iou_threshold: float = 0.45,
):
    """영상의 모든 frame 에 추론을 돌려서 박스 그려진 mp4 로 저장.

    하는 일:
        1. cv2.VideoCapture 로 영상 열고 메타 정보(가로·세로·fps) 읽기
        2. cv2.VideoWriter 로 출력 영상 파일 준비 (같은 해상도·fps)
        3. 모든 frame loop:
           - frame 추론 → Results
           - result.plot() = ultralytics 가 자동으로 박스+라벨 그린 frame 반환
           - writer.write(annotated) 로 저장
        4. 30 frame 마다 진행 상황 출력 (1초 단위)
        5. 끝나면 cap·writer 모두 release

    반환:
        (총 frame 수, 처리 시간 초)
    """
    if not video_path.exists():
        raise FileNotFoundError(f"영상 없음: {video_path}")

    import time

    cap = cv2.VideoCapture(str(video_path))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"  영상 정보: {w}×{h} @ {fps}fps, 총 {total} frame")

    # mp4 저장 준비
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

            # 추론 + 박스 자동 그리기 (ultralytics 가 OpenCV 사용)
            result = detect_one_frame(model, frame, conf_threshold, iou_threshold)
            annotated = result.plot()
            writer.write(annotated)

            # 1초 (= fps frame) 마다 진행 상황 출력
            if frame_idx % fps == 0:
                elapsed = time.time() - start
                pct = frame_idx / total * 100
                print(f"  진행: {frame_idx}/{total} ({pct:.0f}%) — {elapsed:.1f}s 경과")
    finally:
        cap.release()
        writer.release()

    elapsed = time.time() - start
    return frame_idx, elapsed


# ═══════════════════════════════════════════════════════════════
# main
# ═══════════════════════════════════════════════════════════════
def main():
    print("=== Step 1 — 검출 학습 ===\n")

    # [1단계] 모델 초기화
    print("[1단계] 모델 초기화")
    model = load_model(MODEL_PATH)
    print(f"  타입 : {type(model).__name__}")
    print(f"  task : {model.task}")  # 'detect' (검출 모델)
    print("→ 완료\n")

    # [2단계] 한 frame 추론
    print("[2단계] 한 frame 추론 (영상의 첫 frame)")
    frame = load_first_frame(VIDEO_PATH)
    print(f"  frame shape: {frame.shape}  (높이, 너비, 채널)")

    result = detect_one_frame(model, frame, conf_threshold=0.1)
    print_detections(result, model.names)
    print("→ 완료\n")

    # [3단계] 영상 전체 처리 + 결과 저장
    print("[3단계] 영상 전체 처리 + mp4 저장")
    n_frames, elapsed = run_on_video(model, VIDEO_PATH, OUTPUT_PATH, conf_threshold=0.5)
    print(f"  완료: {n_frames} frame, {elapsed:.1f}초 ({n_frames / elapsed:.1f} fps 처리)")
    print(f"  결과: {OUTPUT_PATH}")
    print("→ 완료\n")


if __name__ == "__main__":
    main()
