# Inference Performance — 추론 성능과 최적화

## 1. TensorRT — 현업이 YOLO 안 쓴다는 게 아님

YOLO 자체는 학습/연구용 raw PyTorch 모델 형식.
**현업은 거의 항상 추론 최적화 라이브러리로 변환해서 사용**한다.

| 라이브러리 | 만든 곳 | 타겟 하드웨어 |
|---|---|---|
| **TensorRT** | NVIDIA | NVIDIA GPU (서버/엣지) |
| **ONNX Runtime** | Microsoft | 멀티 (CPU/GPU/NPU) |
| **OpenVINO** | Intel | Intel CPU/iGPU/NPU |
| **CoreML** | Apple | Apple Silicon |
| **TFLite** | Google | 모바일/엣지 |

### 작동 방식

1. **학습**: PyTorch 로 YOLO 학습 (raw 형식, .pt 파일)
2. **변환** (1회): PyTorch → ONNX → TensorRT engine (.engine 파일)
   - 수 분 ~ 수 시간 (모델 크기에 따라)
   - GPU 종류마다 별도 변환 필요 (T4 용, A100 용 따로)
3. **추론**: TensorRT engine 으로 GPU 에서 실행 — PyTorch 보다 2~5배 빠름

### TensorRT 가 빠른 이유

- **연산 fusion**: 여러 연산을 하나로 합쳐서 실행 (Conv + BatchNorm + ReLU → 한 번)
- **정밀도 변환**: FP32 (32bit) → FP16 (16bit) → INT8 (8bit). 메모리/연산 절반 또는 1/4
- **메모리 배치 최적화**: GPU 의 메모리 계층에 맞게 데이터 정렬
- **커널 자동 선택**: 모델/하드웨어 조합에 가장 빠른 CUDA 커널 자동 채택

### 실제 비교 (T4 GPU, YOLOv8s, 1080p 입력)

| 형식 | 추론 시간 | 정확도 손실 | 비고 |
|---|---|---|---|
| PyTorch FP32 | ~30 ms | baseline | raw 학습 모델 |
| ONNX | ~25 ms | 0% | 중간 단계, 큰 효과 없음 |
| TensorRT FP16 | ~12 ms | <1% | 권장 시작점 |
| TensorRT INT8 | ~6 ms | 1~3% | calibration 데이터 필요 |

INT8 만 적용해도 fps 30 → 150 가능.

### 현업 추론 형식 사용 통계 (대략)

- **NVIDIA GPU 서버**: TensorRT (90%+)
- **NVIDIA Jetson 엣지**: TensorRT (80%+, 일부 ONNX)
- **CPU 추론**: OpenVINO (Intel) / ONNX Runtime (범용)
- **PyTorch raw 운영**: 거의 없음 (디버깅/PoC 용으로만)

### 우리 프로젝트 적용 시점

- **Phase 1~2** (MVP): PyTorch raw — 디버깅 용이
- **Phase 3~4** (운영 진입): TensorRT FP16 변환
- **Phase 5+** (성능 한계 도달 시): INT8 calibration

처음부터 TensorRT 쓰면 변환 디버깅에 시간 낭비. **돌아가는 거 먼저 → 나중에 최적화**.

---

## 2. 모델 크기 매트릭스 (T4 GPU 기준, PyTorch FP32)

| 모델 | 추론 시간 | mAP@50 | 파라미터 | 권장 시나리오 |
|---|---|---|---|---|
| YOLOv8n | 10 ms | 37.3 | 3.2M | 다중 카메라 / 30fps / 작은 엣지 (Jetson Nano) |
| **YOLOv8s** | **30 ms** | **44.9** | **11.2M** | **10~15fps 권장 — 균형** ✅ |
| YOLOv8m | 60 ms | 50.2 | 25.9M | 5fps, 정확도 우선 |
| YOLOv8l | 100 ms | 52.9 | 43.7M | 1~3fps, 사후 분석 |
| YOLOv8x | 130 ms | 53.9 | 68.2M | 학습 데이터 라벨 보조용 |

> TensorRT FP16 변환 시 위 시간이 **2~3배 빨라짐** → YOLOv8m 도 실시간 가능.

---

## 3. 추론 fps 예산 표 — 10 / 15 / 20 fps

추론 fps = 1초당 몇 번 추론하느냐. **카메라 fps 와 별개**.
프레임당 사용 가능한 시간 = 1000ms / fps.

### 10 fps — 100 ms 예산 (균형)

| 단계 | 시간 (T4 GPU, FP32) | 비고 |
|---|---|---|
| RTSP frame decode | 5 ms | H.264 → numpy array |
| YOLOv8s detect | 30 ms | 권장 모델 |
| DeepSORT tracking | 5~10 ms | feature extraction |
| 충돌 판정 (TTC, distance) | 1 ms | 단순 수학 |
| WebSocket emit | 5 ms | |
| **합계** | **~50 ms** | **50 ms 여유 — 안정적** |

→ YOLOv8m (60ms) 도 가능. YOLOv8l (100ms) 도 빠듯하지만 가능.

### 15 fps — 67 ms 예산 (충돌 detection 권장)

| 단계 | 시간 | 비고 |
|---|---|---|
| RTSP frame decode | 5 ms | |
| YOLOv8s detect | 30 ms | |
| DeepSORT tracking | 8 ms | |
| 충돌 판정 | 1 ms | |
| WebSocket emit | 5 ms | |
| **합계** | **~49 ms** | **18 ms 여유 — OK** |

→ YOLOv8s 까지만 가능. YOLOv8m (60ms) 는 빠듯 (예산 67ms 의 90% 사용).
→ TensorRT FP16 적용 시 YOLOv8m 도 여유 있음 (60 → 25ms).

### 20 fps — 50 ms 예산 (빠른 충돌 감지)

| 단계 | 시간 | 비고 |
|---|---|---|
| RTSP frame decode | 5 ms | |
| YOLOv8s detect | 30 ms | **빠듯** |
| DeepSORT tracking | 8 ms | |
| 충돌 판정 | 1 ms | |
| WebSocket emit | 5 ms | |
| **합계** | **~49 ms** | **1 ms 여유 — 위험** |

→ YOLOv8s raw 는 사실상 한계. 권장:
- **YOLOv8n** (10ms) → 합계 ~29ms, 여유 21ms
- 또는 **YOLOv8s + TensorRT FP16** (12ms) → 합계 ~31ms, 여유 19ms

### 결론 — fps 별 추천

| 목표 fps | PyTorch raw | TensorRT FP16 |
|---|---|---|
| 10 fps | YOLOv8s ~ m | YOLOv8m ~ l |
| 15 fps | YOLOv8s | YOLOv8m |
| 20 fps | YOLOv8n | YOLOv8s ~ m |
| 30 fps | YOLOv8n + 빠듯 | YOLOv8s ~ m |

### 충돌 감지에 fps 가 미치는 영향

지게차 5 m/s 주행 시:
- 10 fps: 100ms 마다 → **50cm 이동**
- 15 fps: 67ms 마다 → **33cm 이동**
- 20 fps: 50ms 마다 → **25cm 이동**
- 30 fps: 33ms 마다 → **17cm 이동**

→ 15~20 fps 가 충돌 감지에 의미 있는 sweet spot. **30fps 는 diminishing returns**.

---

## 4. Frame skipping 전략

→ Fixed skip / Adaptive / Queue+Worker 3가지 코드 예제, backpressure 처리, detection-density·event-driven 고급 트리거까지 모두:
**[07-inference-trigger-strategies.md](07-inference-trigger-strategies.md)** 에 정리됨.

---

## 5. 추가 최적화 (Phase 5+ 참고용)

| 기법 | 효과 | 적용 난이도 |
|---|---|---|
| TensorRT FP16/INT8 | 추론 2~5x ↑ | 중 |
| Batch inference | 여러 카메라 묶어서 한 번에 추론 | 중 |
| Multi-stream GPU | 1 GPU 에 여러 stream 동시 | 중 |
| ROI (관심영역) crop | 전체 프레임 대신 일부만 추론 | 낮음 |
| Tracker prediction | 매 프레임 detection 안 하고 tracker 가 예측 | 중~높음 |
| Distillation | 큰 모델 → 작은 모델 학습 | 높음 |

---

## 참고 자료

- Ultralytics YOLO 공식: https://docs.ultralytics.com/
- TensorRT: https://docs.nvidia.com/deeplearning/tensorrt/
- DeepSORT: https://github.com/levan92/deep_sort_realtime
