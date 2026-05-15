import cv2
from extrapolation import TrackHistory, draw_zones
from ultralytics import YOLO


# 1. 점선 사각형 헬퍼 함수
def draw_dotted_rect(img, pt1, pt2, color, thickness=2, gap=10):
    x1, y1 = pt1
    x2, y2 = pt2
    for i in range(x1, x2, gap * 2):
        cv2.line(img, (i, y1), (min(i + gap, x2), y1), color, thickness)
        cv2.line(img, (i, y2), (min(i + gap, x2), y2), color, thickness)
    for i in range(y1, y2, gap * 2):
        cv2.line(img, (x1, i), (x1, min(i + gap, y2)), color, thickness)
        cv2.line(img, (x2, i), (x2, min(i + gap, y2)), color, thickness)


# 2. 모델 및 영상 설정
model = YOLO(r"runs/detect/forklift_custom_v1/weights/best.pt")
video_path = r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\data\raw\main3.mp4"
cap = cv2.VideoCapture(video_path)

w, h, fps = int(cap.get(3)), int(cap.get(4)), int(cap.get(5))
writer = cv2.VideoWriter(
    "id2_visualized_tracking.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h)
)

# [설정]
STRICT_CONF = 0.6  # 실선 표시 기준 (검증 문턱)
confirmed_ids = set()  # 검증된 지게차/작업자 ID 화이트리스트

# [외삽 zone] CV 베이스라인 — forklift 진행방향 1초/2초 reachable zone 표시
# window=10: bbox jitter로 인한 vx 노이즈 흡수 (정지 forklift도 안정)
track_history = TrackHistory(window=10)
frame_idx = 0

while cap.isOpened():
    success, frame = cap.read()
    if not success:
        break

    frame_idx += 1

    # 3. 추적 수행 (vid_stride를 통해 AI 연산 부하 조절 가능)
    results = model.track(
        source=frame,
        persist=True,
        iou=0.45,
        conf=0.1,  # 트래커의 예측 데이터를 받기 위해 입구는 열어둠
        vid_stride=2,  # 2프레임당 1번 추론 (나머지는 트래커 버퍼 기반 예측)
        tracker="botsort.yaml",
        verbose=False,
    )

    result = results[0]

    if result.boxes.id is not None:
        boxes = result.boxes.xyxy.cpu().numpy()
        ids = result.boxes.id.cpu().numpy().astype(int)
        clss = result.boxes.cls.cpu().numpy().astype(int)
        confs = result.boxes.conf.cpu().numpy()

        print("\n--- Frame Diagnostic ---")
        for box, obj_id, cls, conf in zip(boxes, ids, clss, confs, strict=False):
            x1, y1, x2, y2 = map(int, box)
            name = "Forklift" if cls == 0 else "Person"

            # 위치 history 갱신 (속도 계산용 — 모든 객체)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            track_history.update(obj_id, cx, cy, frame_idx)

            # forklift이고 검증된 검출이면 진행방향 zone 그리기 (박스 그리기 전에)
            if cls == 0 and conf >= STRICT_CONF:
                vx, vy = track_history.get_velocity(obj_id)
                draw_zones(
                    frame,
                    {
                        "cx": cx,
                        "cy": cy,
                        "vx": vx,
                        "vy": vy,
                        "bbox_w": x2 - x1,
                        "bbox_h": y2 - y1,
                    },
                    time_levels=(1.0, 2.0),
                    fps=fps,
                )

            # [진단 로직] 상태 판별
            is_confirmed = obj_id in confirmed_ids

            # A. 실선 구간 (Active 상태)
            if conf >= STRICT_CONF:
                if obj_id not in confirmed_ids:
                    print(
                        f"[NEW REGISTRATION] ID #{obj_id} registered to whitelist. Conf: {conf:.2f}"
                    )
                else:
                    print(f"[ACTIVE] ID #{obj_id} is tracked normally. Conf: {conf:.2f}")

                confirmed_ids.add(obj_id)
                color = (0, 255, 0)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                label = f"{name} #{obj_id} {conf:.2f}"
                cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

            # B. 점선 구간 (Lost/Predicting 상태)
            elif is_confirmed:
                # 이 로그가 찍혀야 점선이 보입니다.
                print(
                    f"[LOST/PREDICT] ID #{obj_id} missing! Predicting position... Conf: {conf:.2f}"
                )

                color = (0, 0, 255)
                draw_dotted_rect(frame, (x1, y1), (x2, y2), color, thickness=2)
                label = f"[P] {name} #{obj_id}"
                cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

            else:
                # 검증되지 않은 새로운 ID가 낮은 확률로 나타날 때 (오탐 혹은 ID 스위칭)
                print(
                    f"[IGNORED] ID #{obj_id} detected with low conf ({conf:.2f}) but not in whitelist."
                )

    else:
        # 이 로그가 찍힌다면 트래커가 모든 ID를 삭제(Removed)한 것입니다.
        if len(confirmed_ids) > 0:
            print("[CRITICAL] Trackers lost all confirmed objects. State: REMOVED")

    writer.write(frame)

print("ID 시각화 완료! 모든 객체에 고유 번호가 부여되었습니다.")
cap.release()
writer.release()
