# 21. YOLO + Ultralytics 완전 가이드

> **목적**: YOLO 원리 이해 + Ultralytics 라이브러리 실전 사용법 + 면접 준비
> **대상 버전**: YOLOv8 / YOLO11 (Ultralytics 최신)

---

## 1. YOLO 기본 개념

### YOLO (You Only Look Once)란

기존 2단계(Region Proposal → Classification)와 달리 이미지 전체를 **단 1번**만 보고 검출.

```
2단계 방식 (Faster R-CNN 계열):
  이미지
    ↓
  Region Proposal Network — "사물이 있을 것 같은 영역 2000개 추출"
    ↓
  각 영역을 CNN으로 분류 — "이 영역은 사람인가?"
    ↓
  NMS로 중복 제거
  (느림: 구형 GPU에서 초당 5~7장)

YOLO (1단계):
  이미지
    ↓
  CNN 한 번에 — bbox + 클래스 + confidence 동시 예측
    ↓
  NMS로 중복 제거
  (빠름: 실시간 30fps 이상 가능)
```

### Anchor Box란?

```
사전 정의된 "예상 박스 크기 템플릿"

예: 다양한 객체 크기
  키 큰 사람:  w=50px, h=200px  (세로 긴 박스)
  가로 지게차: w=300px, h=150px (가로 넓은 박스)
  작은 볼트:   w=20px, h=20px   (작은 정사각형)

Anchor 방식 (YOLOv5 등):
  k-means 클러스터링으로 학습 데이터에서 대표 크기 9개 선정
  → 각 그리드 셀이 "이 anchor 대비 얼마나 크고 어떻게 이동했는가" 예측

Anchor-free (YOLOv8, YOLO11):
  박스 중심점 직접 예측
  → 데이터셋마다 anchor 클러스터링 불필요
  → 다양한 크기 객체에 더 일관된 성능
```

---

## 2. YOLO 버전 비교

| 버전 | 특징 | 실무 위치 |
|------|------|----------|
| YOLOv5 | PyTorch, 안정적, 튜토리얼 많음 | 레거시 프로젝트에 많이 남아있음 |
| YOLOv8 | Anchor-free, 분할·추적 통합 | 현재 실무 표준 |
| YOLO11 | 파라미터↓ 정확도↑, 더 효율적 | 신규 프로젝트 권장 |

---

## 3. 모델 크기 선택

| 모델 | 파라미터 | mAP50-95 | GPU속도(ms) | 권장 상황 |
|------|---------|----------|------------|----------|
| yolo11n | 2.6M | 39.5 | 1.5 | CPU 실시간, 엣지 디바이스 |
| yolo11s | 9.4M | 47.0 | 2.5 | 작은 GPU, 속도-정확도 균형 |
| yolo11m | 20.1M | 51.5 | 4.7 | 일반 서버 GPU |
| yolo11l | 25.3M | 53.4 | 6.2 | 높은 정확도 필요 |
| yolo11x | 56.9M | 54.7 | 11.3 | 정확도 최우선 |

**우리 프로젝트 선택 기준**:
- GPU 없음 → `yolo11n` 시작
- NVIDIA GPU (RTX 3060 이상) → `yolo11s` 또는 `yolo11m`
- 30fps 실시간 목표: `yolo11n`(CPU) / `yolo11m`(GPU)

---

## 4. YOLO() 생성자 파라미터

```python
from ultralytics import YOLO

model = YOLO(
    model="yolo11n.pt",
    # 모델 파일. 처음 실행 시 인터넷에서 자동 다운로드.
    # 사전학습 검출: "yolo11n/s/m/l/x.pt"
    # 세그멘테이션:  "yolo11n-seg.pt"  (객체 윤곽까지)
    # 포즈 추정:     "yolo11n-pose.pt" (사람 관절 17개)
    # 분류:          "yolo11n-cls.pt"
    # 커스텀 모델:   "runs/train/exp/weights/best.pt"

    task=None,
    # 자동 감지 (파일명에서 추론). 명시적으로:
    # "detect" / "segment" / "classify" / "pose"

    verbose=True,
    # 모델 로드 시 정보 출력 여부
)
```

---

## 5. 추론 파라미터 전체 (model() 호출)

```python
results = model(
    source,
    # ───────────── 입력 소스 ─────────────────────────────────
    # numpy array (BGR)  : cv2.imread() 결과 — 우리 프로젝트 방식
    # 파일 경로 str      : "image.jpg", "video.mp4"
    # URL str            : "http://example.com/image.jpg"
    # RTSP str           : "rtsp://camera:8554/stream"
    # 웹캠 int           : 0 (기본 카메라)
    # List[np.ndarray]   : 배치 추론 (여러 이미지 동시)
    # PIL Image          : from PIL import Image; Image.open(...)

    conf=0.25,
    # 신뢰도(Confidence) 임계값.
    # 이 값 미만의 detection은 버림.
    #
    # conf=0.1: 더 많이 검출, 오검출 많음 (Recall↑, Precision↓)
    # conf=0.7: 확실한 것만, 놓칠 수 있음 (Precision↑, Recall↓)
    # 안전 시스템: 놓치면 안 됨 → conf 낮게 (0.2~0.3)
    # 일반 용도: 0.25~0.5 시작

    iou=0.7,
    # NMS(Non-Maximum Suppression) IoU 임계값.
    # 같은 객체에 여러 박스 겹칠 때 정리하는 기준.
    # iou=0.5: 50% 이상 겹치면 낮은 박스 제거 (엄격)
    # iou=0.9: 90% 이상 겹쳐야 제거 (느슨 → 박스 많이 남음)
    # 붙어있는 객체 많은 환경: iou 높이기

    imgsz=640,
    # 추론 전 이미지를 이 크기로 리사이즈.
    # 크면: 작은 객체 잘 검출, 느림 (320→640→1280 순)
    # 작으면: 빠름, 작은 객체 놓칠 수 있음
    # 32의 배수여야 함 (내부 stride 때문에)

    half=False,
    # FP16 반정밀도. GPU에서 ~2배 빠름.
    # CPU에서는 효과 없음 (오히려 느릴 수도 있음).

    device=None,
    # "cpu"       : CPU 강제
    # "cuda"      : NVIDIA GPU (자동으로 cuda:0)
    # "cuda:0"    : 첫 번째 GPU
    # "mps"       : Apple Silicon GPU (Mac M1/M2/M3)
    # None        : 자동 선택 (cuda → mps → cpu 순)

    max_det=300,
    # 이미지당 최대 검출 수. 제한하면 후처리 빠름.
    # 공장 환경: 보통 10개 미만 → max_det=50으로 낮춰도 됨

    vid_stride=1,
    # 영상 처리 시 N프레임마다 1번 추론.
    # vid_stride=1: 모든 프레임 (기본)
    # vid_stride=3: 3프레임당 1번 → 10fps처럼 동작 (빠름)

    stream=False,
    # False: 결과 리스트 전체 반환 (소규모 이미지)
    # True:  generator 반환 → 한 장씩 처리 (대용량 영상, 스트림)

    verbose=True,
    # 추론 속도/결과 콘솔 출력.
    # 실시간 파이프라인에서는 False 권장 (출력이 느리게 만듦)

    classes=None,
    # 특정 클래스만 검출. 나머지 제거.
    # 예: [0, 2] = COCO에서 person(0)과 car(2)만
    # None = 전체 클래스

    agnostic_nms=False,
    # True: 클래스 구분 없이 NMS 적용
    #   → 사람과 지게차가 겹쳐도 낮은 confidence 제거
    # False: 같은 클래스끼리만 NMS
    #   → 사람과 지게차는 겹쳐도 둘 다 유지 (다른 클래스니까)

    augment=False,
    # TTA(Test Time Augmentation): 이미지를 여러 방식으로 변환해서 추론 후 합산
    # 정확도 소폭 향상, 속도 3~5배 감소 → 실시간에선 사용 불가

    save=False,    # 결과 이미지 파일로 저장
    save_txt=False,# 결과 라벨 txt 저장 (YOLO 형식)
)
```

---

## 6. Results 객체 — 결과 접근 방법

```python
results = model(frame, verbose=False)[0]   # 이미지 1장 → [0]으로 첫 결과

# ── bbox 정보 (Boxes 객체) ─────────────────────────────────────────
results.boxes                  # Boxes 객체
results.boxes.xyxy             # tensor (N, 4): [x1, y1, x2, y2] 절대 픽셀
results.boxes.xywh             # tensor (N, 4): [cx, cy, w, h] 절대 픽셀
results.boxes.xyxyn            # tensor (N, 4): [x1, y1, x2, y2] 정규화(0~1)
results.boxes.xywhn            # tensor (N, 4): [cx, cy, w, h] 정규화
results.boxes.conf             # tensor (N,):   confidence
results.boxes.cls              # tensor (N,):   class ID (float)
results.boxes.data             # tensor (N, 6): [x1,y1,x2,y2,conf,cls] 통합

# ── 반복 처리 (가장 자주 쓰는 패턴) ──────────────────────────────────
for box in results.boxes:
    x1, y1, x2, y2 = box.xyxy[0].tolist()    # .tolist()로 Python float 변환
    conf = float(box.conf[0])                  # 신뢰도
    cls  = int(box.cls[0])                     # 클래스 ID
    name = results.names[cls]                  # 클래스 이름 (예: "person")

    # DeepSORT에 전달할 형식으로 변환
    if conf > 0.5:
        detection = ([x1, y1, x2, y2], conf, cls)

# ── 메타 정보 ──────────────────────────────────────────────────────
results.orig_shape   # (H, W): 원본 이미지 크기 (리사이즈 전)
results.orig_img     # numpy array: 원본 이미지 (annotated 아닌 원본)
results.names        # dict: {0: "person", 1: "bicycle", 2: "car", ...}
results.speed        # dict: {"preprocess": 1.2, "inference": 15.3, "postprocess": 0.8} ms

# ── 시각화 ─────────────────────────────────────────────────────────
annotated = results.plot()     # bbox + 라벨 그린 이미지 반환 (numpy BGR)
cv2.imshow("Result", annotated)
```

---

## 7. 배치 추론 (여러 이미지 동시 처리)

```python
import cv2
from ultralytics import YOLO

model = YOLO("yolo11n.pt")

# 이미지 4장 동시 추론 (GPU에서 병렬 처리 → 1장씩 4번보다 빠름)
frames = [cv2.imread(f"frame_{i}.jpg") for i in range(4)]
results_batch = model(frames, verbose=False)

for i, result in enumerate(results_batch):
    n = len(result.boxes)
    print(f"Frame {i}: {n}개 검출")
```

---

## 8. 실시간 스트림 처리 (우리 프로젝트 방식)

```python
import cv2
from ultralytics import YOLO

model = YOLO("yolo11n.pt")
cap = cv2.VideoCapture("rtsp://camera:8554/stream")  # 또는 0 (웹캠)

frame_count = 0
while True:
    ret, frame = cap.read()
    if not ret:
        break

    frame_count += 1

    # vid_stride 대체: 매 N프레임마다만 추론
    if frame_count % 6 != 0:   # 30fps → 5fps 추론
        continue

    results = model(
        frame,
        verbose=False,    # 로그 출력 끄기 (성능)
        conf=0.3,
        classes=[0, 1],   # person, forklift만 (커스텀 모델 기준)
    )[0]

    # 결과 처리
    detections = []
    for box in results.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        conf = float(box.conf[0])
        cls  = int(box.cls[0])
        detections.append(([x1, y1, x2, y2], conf, cls))

    # DeepSORT로 전달...
```

---

## 9. 커스텀 모델 학습 (지게차 검출)

### 데이터 구조

```
forklift_dataset/
  images/
    train/  (70~80% 이미지)
    val/    (20~30% 이미지)
    test/   (선택)
  labels/   (이미지와 파일명 동일, 확장자만 .txt)
    train/
    val/
  data.yaml
```

### YOLO 라벨 형식 (.txt)

```
# 한 줄 = 객체 1개: class_id cx cy w h (모두 0~1 정규화)
# cx, cy = 중심 좌표 / 이미지 가로,세로
# w, h   = bbox 가로,세로 / 이미지 가로,세로

0 0.512 0.423 0.283 0.601   ← person, 중심(51%, 42%), 크기(28%, 60%)
1 0.231 0.712 0.156 0.389   ← forklift
```

### data.yaml

```yaml
path: /abs/path/to/forklift_dataset   # 절대 경로
train: images/train
val: images/val

nc: 2   # 클래스 수
names:
  0: person
  1: forklift
```

### 학습 코드

```python
from ultralytics import YOLO

model = YOLO("yolo11n.pt")   # 사전학습 가중치로 시작 (Transfer Learning)

results = model.train(
    data="data.yaml",

    epochs=100,           # 전체 반복 횟수. 조기종료(patience)로 일찍 끝날 수 있음
    imgsz=640,            # 학습 이미지 크기
    batch=16,             # 한 번에 학습하는 이미지 수 (GPU 메모리에 맞게)
    lr0=0.01,             # 초기 학습률

    device="cuda",        # GPU 사용 ("mps" for Mac, "cpu" for no GPU)
    workers=4,            # 데이터 로딩 CPU 워커 수

    project="runs/train",
    name="forklift_v1",   # 저장 경로: runs/train/forklift_v1/

    # 데이터 증강 (학습 데이터가 적을 때 효과적)
    flipud=0.5,           # 수직 뒤집기 50% 확률 (천장 카메라라면 0으로)
    fliplr=0.5,           # 수평 뒤집기
    hsv_h=0.015,          # 색조 변형 (조명 변화 대응)
    hsv_s=0.7,            # 채도 변형
    hsv_v=0.4,            # 밝기 변형 (야간 대응)
    degrees=15.0,         # 회전 (지게차 회전 케이스 대응)
    scale=0.5,            # 스케일 변화
    mosaic=1.0,           # 4개 이미지 합쳐서 1개 만들기 (소규모 데이터에 효과적)

    patience=50,          # 50 epoch 동안 val mAP 개선 없으면 조기 종료
    pretrained=True,      # 사전학습 가중치 사용 (False이면 랜덤 초기화)
    freeze=10,            # 처음 10개 레이어 동결 (소규모 데이터 파인튜닝)
)

# 최적 가중치 위치: runs/train/forklift_v1/weights/best.pt
# 마지막 가중치:   runs/train/forklift_v1/weights/last.pt
```

---

## 10. 모델 평가

```python
model = YOLO("runs/train/forklift_v1/weights/best.pt")
metrics = model.val(data="data.yaml")

print(f"mAP50:    {metrics.box.map50:.4f}")    # IoU 0.5 기준
print(f"mAP50-95: {metrics.box.map:.4f}")      # COCO 기준 (엄격)
print(f"Precision: {metrics.box.mp:.4f}")
print(f"Recall:    {metrics.box.mr:.4f}")

# 클래스별 AP
for i, name in metrics.names.items():
    print(f"  {name}: AP50={metrics.box.ap50[i]:.4f}")
```

---

## 11. 모델 내보내기 (배포 최적화)

```python
model = YOLO("best.pt")

# ONNX: 범용 (CPU 서버, OpenCV DNN, 모바일)
model.export(format="onnx", imgsz=640, simplify=True)

# TensorRT: NVIDIA GPU 전용, 추론 3~5배 빠름
model.export(format="engine", imgsz=640, half=True)

# CoreML: Apple Silicon (Mac, iPhone, iPad)
model.export(format="coreml")

# 추론 시 내보낸 모델 사용:
model_trt = YOLO("best.engine")   # TensorRT 버전 로드
```

---

## 12. 평가 지표 정리

### 핵심 지표 수식

```
TP: 실제 객체이고 올바르게 검출 (IoU ≥ 임계값)
FP: 없는 객체인데 검출 (오검출)
FN: 있는 객체인데 검출 못함 (미검출)

Precision = TP / (TP + FP)   ← 검출한 것 중 맞은 비율
Recall    = TP / (TP + FN)   ← 실제 중 검출한 비율

F1 = 2 × (Precision × Recall) / (Precision + Recall)
   ← Precision과 Recall의 조화 평균

AP = Precision-Recall 곡선 아래 넓이 (클래스 1개)
mAP = 모든 클래스 AP의 평균

mAP50    = IoU 0.5 기준 mAP (느슨한 기준)
mAP50-95 = IoU 0.5~0.95, 0.05 간격 평균 (엄격, COCO 공식)
```

### conf 임계값과 P-R 관계

```
conf 낮춤: 더 많이 검출 → Recall↑, Precision↓
conf 높임: 확실한 것만 → Precision↑, Recall↓

안전 시스템:
  미검출(FN)이 오검출(FP)보다 훨씬 위험 → Recall 우선
  → conf 낮게 설정 (0.2~0.3)

F1-Score Curve:
  model.val() 결과에서 F1 곡선 확인
  → F1 최대인 conf 값이 Precision-Recall 균형점
```

---

## 13. 면접 Q&A

**Q1. YOLO와 Faster R-CNN의 차이는?**

> Faster R-CNN: Region Proposal → 각 영역 분류 (2단계 느림).
> YOLO: 이미지 전체를 단 1번 CNN 통과해서 bbox+클래스 동시 예측 (빠름).
> 정확도: 최신 YOLO(v8, 11)는 Faster R-CNN과 거의 비슷.
> 실시간(30fps): YOLO만 가능.

**Q2. NMS가 필요한 이유?**

> 같은 객체에 여러 bbox가 겹쳐 예측됨.
> 가장 높은 confidence 선택 → 나머지와 IoU > 임계값이면 제거 반복.

**Q3. mAP50과 mAP50-95의 차이?**

> mAP50: IoU 0.5 이상이면 TP. "대략 맞으면 정답" (느슨).
> mAP50-95: IoU 0.5~0.95 여러 임계값 평균. 위치 정확도도 중요. COCO 공식.
> 자율주행/안전: mAP50-95 중시 (위치 정확해야 함).

**Q4. conf 임계값을 어떻게 결정하나?**

> F1 curve에서 F1 최대인 지점 (균형).
> 안전 시스템: Recall 중시 → F1 최대 이하로 설정.
> 실제로: val set에서 FN 샘플(놓친 것)과 FP 샘플(오검출)을 직접 확인.

**Q5. Anchor-free의 장점?**

> Anchor 방식: 데이터마다 anchor 클러스터링 필요, 비정형 크기에 약함.
> Anchor-free: 중심점 직접 예측 → 데이터 무관하게 동작, 코드 단순.
> YOLOv8, YOLO11이 채택.

**Q6. 작은 객체가 잘 안 검출되는 이유?**

> CNN 깊어질수록 feature map 크기가 작아지면서 공간 정보 손실.
> 해결: FPN(Feature Pyramid Network) — 얕은 레이어의 세밀한 정보 활용.
> 또는: imgsz 640→1280으로 올리기 (속도 트레이드오프).

---

## 14. 암기 요약

```
YOLO = You Only Look Once
  단 1번 forward pass → bbox + class 동시 예측
  vs. R-CNN: 2단계 느림

모델 크기: n(빠름) < s < m < l < x(정확)
  CPU 실시간: yolo11n
  GPU 권장: yolo11s~m

핵심 파라미터:
  conf  : detection 임계값 (기본 0.25, 안전=낮게)
  iou   : NMS 임계값 (기본 0.7)
  imgsz : 추론 크기 (기본 640, 32 배수)
  half  : FP16 (GPU에서만 효과)
  classes: 특정 클래스만 (예: [0,1])

결과 접근:
  results.boxes.xyxy  → [x1, y1, x2, y2]
  results.boxes.conf  → confidence
  results.boxes.cls   → class ID
  results.names[cls]  → 클래스 이름

평가:
  Precision = TP/(TP+FP), Recall = TP/(TP+FN)
  mAP50: 느슨한 기준, mAP50-95: COCO 엄격 기준
  안전시스템: Recall 우선 (FN이 더 위험)
```

---

## 15. 셀프 테스트

- [ ] YOLO와 R-CNN 속도 차이 이유 30초 설명
- [ ] NMS 알고리즘 단계 설명
- [ ] IoU 공식 말하기
- [ ] mAP50과 mAP50-95 차이
- [ ] conf=0.1로 낮추면 어떤 일이?
- [ ] Anchor-free의 장점
- [ ] results.boxes.xyxy와 xywh의 차이
- [ ] 커스텀 학습 데이터 폴더 구조 그리기
- [ ] 안전 시스템에서 conf를 낮게 설정하는 이유
- [ ] GPU 없을 때 속도를 높이는 방법 3가지
