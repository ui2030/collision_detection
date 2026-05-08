"""yolov11n.pt + conclusion_v1 데이터셋 학습 (3 클래스: car, forklift, person).

데이터셋 원본 data.yaml은 4 클래스(car, forklift, person, truck)이나
train 라벨에 truck(class 3) 박스가 0개 → 사실상 3 클래스만 학습 가능.
yaml을 3 클래스로 재정의해 valid의 잔여 truck 라벨은 ultralytics가 무시.
"""

from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[4]
DATASET_ROOT = ROOT / "data" / "raw" / "conclusion_v1.yolov11"

# 절대 경로 + 3 클래스로 data.yaml 재정의
fixed_yaml = DATASET_ROOT / "data_fixed.yaml"
fixed_yaml.write_text(
    f"""path: {DATASET_ROOT.as_posix()}
train: train/images
val: valid/images

nc: 3
names: ['car', 'forklift', 'person']
""",
    encoding="utf-8",
)

# 출력 폴더
runs_dir = ROOT / "notebooks" / "seungbo" / "runs"
runs_dir.mkdir(parents=True, exist_ok=True)

# 학습
model = YOLO("yolo11n.pt")  # COCO 사전학습 가중치 시작점
results = model.train(
    data=str(fixed_yaml),
    epochs=10,  # 빠른 검증용 (이후 늘림)
    imgsz=640,
    lr0=0.001,  # 음의 전이 방지
    patience=5,  # early stop
    project=str(runs_dir),
    name="trained_v1",
    exist_ok=True,
    verbose=True,
)

print("\n학습 완료. 결과 가중치 위치:")
print(f"  {runs_dir / 'trained_v1' / 'weights' / 'best.pt'}")
