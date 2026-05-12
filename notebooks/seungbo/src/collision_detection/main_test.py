import cv2
from ultralytics import YOLO

# 1. 커스텀 모델 로드
model = YOLO(r"runs/detect/forklift_custom_v1/weights/best.pt")

# 2. 영상 설정
video_path = r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\data\raw\main2.mp4"
cap = cv2.VideoCapture(video_path)
w, h, fps = int(cap.get(3)), int(cap.get(4)), int(cap.get(5))
writer = cv2.VideoWriter("output_tracking.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

while cap.isOpened():
    success, frame = cap.read()
    if not success:
        break

    # [변경점] 3. 추적 수행 (Predict 대신 Track)
    # persist=True: 이전 프레임의 추적 정보를 유지함
    # tracker: 기본값은 "botsort.yaml"이며, "bytetrack.yaml"로 변경 가능합니다.
    results = model.track(
        source=frame,
        persist=True,
        conf=0.5,
        iou=0.45,
        classes=[0, 1],
        device="cpu",
        verbose=False,
        tracker="botsort.yaml",
    )

    # 4. 추적 데이터 추출 (이 부분이 핵심입니다)
    if results[0].boxes.id is not None:
        # 화면에 그릴 정보를 변수로 받음
        boxes = results[0].boxes.xyxy.cpu().numpy()
        ids = results[0].boxes.id.cpu().numpy().astype(int)
        clss = results[0].boxes.cls.cpu().numpy().astype(int)

        for box, obj_id, cls in zip(boxes, ids, clss, strict=False):
            # 나중에 여기서 'obj_id'를 키값으로 속도/거리 계산 로직을 짤 겁니다.
            label = f"{'Forklift' if cls==0 else 'Person'} #{obj_id}"
            print(f"Tracking: {label} at {box[:2]}")

    # 시각화 및 저장 (plot 함수가 이제 ID 번호까지 그려줍니다)
    annotated_frame = results[0].plot()
    writer.write(annotated_frame)

print("추적 분석 완료!")
cap.release()
writer.release()
