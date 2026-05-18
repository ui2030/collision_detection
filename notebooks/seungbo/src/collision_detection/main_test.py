"""YOLO + BoT-SORT 추적 + reachable zone 시각화 (단순화 버전).

흐름:
  1. 영상 frame 입력
  2. YOLO 검출 + BoT-SORT 추적 (ID 매칭 + 1프레임 예측 자동)
  3. forklift이면 1초/2초 후 도달 영역(zone) 사다리꼴로 그리기
  4. 박스 + 라벨 합성해서 mp4 저장

핵심 분리:
  - BoT-SORT (라이브러리): 매 frame "다음 1프레임" 예측만
      ① ID 매칭용 (새 검출과 비교)
      ② 매칭 실패 시 Lost 트랙의 추정 위치 (track_buffer 동안 유지)
  - 우리 코드(draw_zones): 그 vx, vy 받아 ×30/×60 곱해 1초/2초 후 위치 계산

⚠ result.boxes 는 **매칭 성공한 트랙만** 포함. Lost 트랙(검출 누락) X.
   가려진 forklift 시각화하려면 trackers[0].lost_stracks 별도 순회 필요 → [2.5] 단계.
"""

import cv2
from extrapolation import draw_person_arrow, draw_zones
from ultralytics import YOLO

# ───────────────────────────────── 설정 ─────────────────────────────────
MODEL_PATH = r"runs/detect/forklift_custom_v1/weights/best.pt"
VIDEO_PATH = r"C:\Users\Administrat\Desktop\HAN\project\collision_detection\data\raw\main3.mp4"
OUTPUT_PATH = "id2_visualized_tracking.mp4"

# 검증 문턱 — 한 번이라도 이 conf 넘으면 화이트리스트 등록.
# 이후 conf 하락해도 점선으로 추적 유지 (Lost 트랙 표시).
STRICT_CONF = 0.6

# 클래스 ID (학습 시 라벨 순서: 0=forklift)
CLS_FORKLIFT = 0

# 시각화 색상 (BGR)
COLOR_ACTIVE = (0, 255, 0)  # 초록 — 검증된 활성 트랙 (실선)
COLOR_PREDICT = (0, 0, 255)  # 빨강 — Lost/예측 트랙 (점선)


# ────────────────────────────── 시각화 헬퍼 ───────────────────────────────
def draw_dotted_rect(img, pt1, pt2, color, thickness=2, gap=10):
    """점선 사각형 — Lost/예측 트랙용."""
    x1, y1 = pt1
    x2, y2 = pt2
    for i in range(x1, x2, gap * 2):
        cv2.line(img, (i, y1), (min(i + gap, x2), y1), color, thickness)
        cv2.line(img, (i, y2), (min(i + gap, x2), y2), color, thickness)
    for i in range(y1, y2, gap * 2):
        cv2.line(img, (x1, i), (x1, min(i + gap, y2)), color, thickness)
        cv2.line(img, (x2, i), (x2, min(i + gap, y2)), color, thickness)


def put_label(frame, text, pos, color):
    cv2.putText(frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)


def draw_forklift_zone(frame, cx, cy, vx, vy, bbox_w, bbox_h, fps):
    """forklift 진행방향 1초/2초 reachable zone (사다리꼴 빨강+노랑)."""
    draw_zones(
        frame,
        {"cx": cx, "cy": cy, "vx": vx, "vy": vy, "bbox_w": bbox_w, "bbox_h": bbox_h},
        time_levels=(1.0, 2.0),
        fps=fps,
    )


# ─────────────────────────── 초기화 (모델 + 영상) ────────────────────────────
model = YOLO(MODEL_PATH)
cap = cv2.VideoCapture(VIDEO_PATH)
w, h, fps = int(cap.get(3)), int(cap.get(4)), int(cap.get(5))
writer = cv2.VideoWriter(OUTPUT_PATH, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

confirmed_ids = set()  # 한 번이라도 STRICT_CONF 넘은 ID = 화이트리스트


# ──────────────────────────────── 메인 루프 ─────────────────────────────────
while cap.isOpened():
    success, frame = cap.read()
    if not success:
        break

    # [1] YOLO 검출 + BoT-SORT 추적
    #   conf=0.1: 입구는 열어두고 화이트리스트로 게이트 → 약한 검출까지 흡수
    #   vid_stride=2: 2프레임마다 1회 추론 (사이 프레임은 트래커 예측만)
    results = model.track(
        source=frame,
        persist=True,
        iou=0.45,
        conf=0.1,
        vid_stride=2,
        tracker="botsort.yaml",
        verbose=False,
    )
    result = results[0]

    # BoT-SORT 내부 트래커 (Tracked + Lost 둘 다 접근)
    tracker = model.predictor.trackers[0]
    drawn_ids = set()  # 이 frame에서 이미 그린 ID (Tracked 처리 후 Lost 중복 방지)

    # [2] result.boxes — 매칭 성공한 트랙 (시나리오 A: 검출 OK)
    if result.boxes.id is not None:
        # BoT-SORT 내부 STrack 매핑
        #   BOTrack.mean = [cx, cy, w, h, vx, vy, vw, vh]  (Kalman state, px/frame)
        strack_by_id = {s.track_id: s for s in tracker.tracked_stracks}

        boxes = result.boxes.xyxy.cpu().numpy()
        ids = result.boxes.id.cpu().numpy().astype(int)
        clss = result.boxes.cls.cpu().numpy().astype(int)
        confs = result.boxes.conf.cpu().numpy()

        for box, obj_id, cls, conf in zip(boxes, ids, clss, confs, strict=False):
            x1, y1, x2, y2 = map(int, box)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            name = "Forklift" if cls == CLS_FORKLIFT else "Person"

            # [3] 진행방향 시각화
            #   forklift → 화살표 + 마커 + GPS pulse (draw_forklift_zone)
            #   person   → 점선 화살표만 (draw_person_arrow)
            #   화이트리스트(confirmed_ids) 에 있으면 conf 떨어져도 유지.
            #   신규 약한 검출(화이트리스트 X)은 skip → 오탐 차단.
            is_trusted = conf >= STRICT_CONF or obj_id in confirmed_ids
            if is_trusted:
                strack = strack_by_id.get(obj_id)
                if strack is not None and strack.mean is not None:
                    vx, vy = float(strack.mean[4]), float(strack.mean[5])
                    if cls == CLS_FORKLIFT:
                        draw_forklift_zone(frame, cx, cy, vx, vy, x2 - x1, y2 - y1, fps)
                    else:
                        draw_person_arrow(
                            frame,
                            {
                                "cx": cx,
                                "cy": cy,
                                "vx": vx,
                                "vy": vy,
                                "bbox_w": x2 - x1,
                                "bbox_h": y2 - y1,
                            },
                            fps=fps,
                        )

            # [4] 박스 + 라벨 (활성=실선 / 약한 검출=점선 P)
            if conf >= STRICT_CONF:
                confirmed_ids.add(obj_id)
                cv2.rectangle(frame, (x1, y1), (x2, y2), COLOR_ACTIVE, 2)
                put_label(frame, f"{name} #{obj_id} {conf:.2f}", (x1, y1 - 10), COLOR_ACTIVE)
                drawn_ids.add(obj_id)
            elif obj_id in confirmed_ids:
                draw_dotted_rect(frame, (x1, y1), (x2, y2), COLOR_PREDICT)
                put_label(frame, f"[P] {name} #{obj_id}", (x1, y1 - 10), COLOR_PREDICT)
                drawn_ids.add(obj_id)
            # else: 화이트리스트 안 든 저신뢰 신규 검출 → 무시 (오탐 차단)

    # [2.5] lost_stracks — 검출 누락된 트랙 (시나리오 B: Kalman 예측만)
    #   track_buffer (botsort.yaml=60) 동안 유지. 가려진 forklift 잊지 않기 위해 표시.
    #   forklift이면 마지막 vx, vy로 zone도 계속 그림 → 안전 시스템 관점에서 중요.
    for lost in tracker.lost_stracks:
        if lost.mean is None or lost.track_id not in confirmed_ids:
            continue
        if lost.track_id in drawn_ids:  # 같은 frame에 Tracked로 이미 그렸으면 skip
            continue

        cx_l, cy_l, w_l, h_l = (float(lost.mean[i]) for i in range(4))
        x1, y1 = int(cx_l - w_l / 2), int(cy_l - h_l / 2)
        x2, y2 = int(cx_l + w_l / 2), int(cy_l + h_l / 2)
        cls_l = int(lost.cls)
        name = "Forklift" if cls_l == CLS_FORKLIFT else "Person"

        # forklift이면 마지막 vx, vy로 zone 유지
        if cls_l == CLS_FORKLIFT:
            vx, vy = float(lost.mean[4]), float(lost.mean[5])
            draw_forklift_zone(frame, int(cx_l), int(cy_l), vx, vy, int(w_l), int(h_l), fps)

        draw_dotted_rect(frame, (x1, y1), (x2, y2), COLOR_PREDICT)
        put_label(frame, f"[L] {name} #{lost.track_id}", (x1, y1 - 10), COLOR_PREDICT)

    writer.write(frame)


# ───────────────────────────────── 정리 ──────────────────────────────────
cap.release()
writer.release()
print("done")
