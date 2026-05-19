"""step01_detect.py — 검출 학습.

함수 단위로 분리해서 단계별로 추가한다.
지금은 main() 에서 **1단계 (모델 초기화)** 만 호출.
이해 확인 후 다음 단계 (한 frame 추론 → 전체 영상 처리) 차례로 추가.

실행:
    cd notebooks/seungbo/learning
    python step01_detect.py
"""

from pathlib import Path

from ultralytics import YOLO

# ─── 경로 (__file__ 기준 동적 계산) ─────────────────────
HERE = Path(__file__).resolve().parent  # learning/
SEUNGBO = HERE.parent  # notebooks/seungbo/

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

    # [2단계] 한 frame 추론 — 사용자 확인 후 추가
    # [3단계] 영상 전체 처리 + 결과 저장 — 사용자 확인 후 추가


if __name__ == "__main__":
    main()
