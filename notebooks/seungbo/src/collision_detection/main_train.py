from ultralytics import YOLO

# 1. 모델 로드 (가장 가벼운 11n 선택)
# 가벼운 모델을 '특화 교육' 시키는 것이 CPU 환경에서 가장 효율적입니다.
model = YOLO("yolo11n.pt")

# 2. 학습 실행 (Fine-tuning)
# 설정값 설명:
# data: 수정된 data.yaml의 전체 경로
# epochs: 30~50회 정도면 지게차를 충분히 배웁니다.
# imgsz: 학습 이미지 크기 (기본 640)
# batch: CPU 환경이므로 4~8 정도로 낮게 설정 (메모리 부족 방지)
# device: 'cpu' (GPU가 없다면 cpu)
# workers: 0 (윈도우 환경에서 멀티프로세싱 에러 방지)

results = model.train(
    data=r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\notebooks\seungbo\data\conclusion_train_data\data.yaml",
    epochs=20,
    imgsz=640,
    batch=8,
    device="cpu",
    workers=0,
    name="forklift_custom_v1",
)

print("학습이 완료되었습니다!")
print("최고 성능 모델 경로: runs/detect/forklift_custom_v1/weights/best.pt")
