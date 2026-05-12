import cv2
from ultralytics import YOLO

# 1. 학습된 최신 모델 로드
# 학습 시 설정한 'name' 폴더 안의 weights/best.pt 경로를 확인하세요.
model_path = r"runs/detect/forklift_custom_v1/weights/best.pt"
model = YOLO(model_path)

# 2. 영상 소스 및 저장 설정
video_path = r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\data\raw\main2.mp4"
cap = cv2.VideoCapture(video_path)

w, h, fps = int(cap.get(3)), int(cap.get(4)), int(cap.get(5))
out_path = "output_trained_detection.mp4"
writer = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

print(f"커스텀 모델({model_path}) 탐지를 시작합니다...")

while cap.isOpened():
    success, frame = cap.read()
    if not success:
        break

    # 3. 탐지 수행
    # 학습 데이터와 동일한 해상도(imgsz=640)로 진행
    # 이제 지게차(0)와 사람(1)만 잡히게 됩니다.
    results = model.predict(
        source=frame,
        conf=0.5,  # 이제 성능이 좋아졌으므로 0.4 정도로 높여서 오탐을 줄입니다.
        iou=0.45,
        classes=[0, 1],
        device="cpu",
        verbose=False,
    )

    # 4. 시각화 및 저장
    annotated_frame = results[0].plot()
    writer.write(annotated_frame)

print(f"분석 완료! 결과 파일: {out_path}")
cap.release()
writer.release()
