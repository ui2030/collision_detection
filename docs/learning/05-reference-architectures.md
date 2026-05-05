# Reference Architectures — 다른 곳의 충돌/CV AI 시스템

> 더 나은 아키텍처 만들기 위해 현업/오픈소스의 사례 분석.
> 각 시스템에서 **채용할 만한 패턴** 추출.

---

## 1. NVIDIA DeepStream — Video AI 의 산업 표준

### 정체
NVIDIA 의 **End-to-End Video AI 파이프라인 SDK**. CCTV/자율주행 업계 사실상 표준.

### 아키텍처

```
[Source]              [Decode]              [Inference]            [Tracker]            [Sink]
RTSP/File  → GStreamer pipeline → TensorRT → NvDsTracker → Output
                  │
                  ├─ Hardware decode (GPU)
                  ├─ Multi-stream (한 GPU 에 N대 카메라)
                  └─ Batched inference (여러 frame 한 번에)
```

### 채용할 만한 패턴

#### ① **Hardware decoding** — GPU 가 영상 디코딩까지
- 일반 OpenCV: CPU 디코드 → 메모리 → GPU 추론 (PCIe 왕복)
- DeepStream: GPU 디코드 → GPU 메모리 → 바로 추론 (PCIe 왕복 X)
- → 카메라 N대 처리량이 2~5배

우리 프로젝트 적용:
- Phase 5+ 검토. PyAV / OpenCV 로 시작 → 성능 한계 시 GStreamer + DeepStream

#### ② **Multi-stream batched inference**
- 카메라 4대 동시 처리 시 4 frame 을 하나의 batch 로 묶어서 추론
- GPU 활용도 ↑, fps 큰 폭 향상

```python
# 단순화된 batch 추론
frames = [cam1_frame, cam2_frame, cam3_frame, cam4_frame]
batch = torch.stack([preprocess(f) for f in frames])
detections_batch = model(batch)  # 4개 결과 한 번에
```

우리 프로젝트 적용:
- Phase 4 카메라 5대 갈 때 도입 검토

#### ③ **Pipeline orchestration via GStreamer**
- 영상 처리 단계 (decode → resize → infer → track → encode) 를 그래프로
- 각 노드는 별도 thread, 자동 backpressure

우리는 단순화된 Python pipeline 으로 충분 (Phase 1~3). DeepStream 은 Phase 5+ 에 학습 가치.

### 참고
- https://developer.nvidia.com/deepstream-sdk
- "DeepStream Python Apps" GitHub samples

---

## 2. Frigate — 셀프 호스팅 CCTV NVR + AI

### 정체
**홈 어시스턴트 (Home Assistant) 와 통합되는 오픈소스 NVR**. CCTV + Coral TPU / Jetson 으로 객체 감지. 인기 폭발 중.

### 아키텍처

```
[IP Cameras] ──RTSP──→ [Frigate Container]
                          │
                          ├─ FFmpeg (decode)
                          ├─ TensorFlow Lite / ONNX (inference)
                          ├─ MQTT (events)
                          ├─ SQLite (metadata)
                          └─ Web UI (built-in)
                          │
                       [Home Assistant] (선택)
                          │
                       [WebHooks / Notifications]
```

### 채용할 만한 패턴

#### ① **단일 컨테이너 + 내장 web UI**
- Frigate 컨테이너 하나에 모든 게 들어있음 (decode, infer, DB, UI)
- 사용자 셋업 부담 ↓
- 단점: 확장성 제한

우리는 micro-service 분리가 학습 가치 ↑이라 그대로 안 따라가지만, **MVP 단순화 영감** 받을 만함.

#### ② **MQTT 이벤트 발행**
- 모든 detection / motion / 알람을 MQTT topic 으로 publish
- 다른 시스템 (HA, Slack, 자체 backend) 가 구독해서 처리
- **Loose coupling** — Frigate 자체는 다른 시스템 모름

우리 프로젝트 적용:
- Phase 5+ 다중 사이트 갈 때 IoT Core (MQTT) + 이 패턴 ✅

#### ③ **Motion detection 으로 inference 트리거**
- 매 frame 추론 X — motion 감지 시에만 추론
- GPU 사용량 90% 절감

```python
# Motion detection
prev_gray = None
def has_motion(frame):
    global prev_gray
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if prev_gray is None:
        prev_gray = gray
        return False
    diff = cv2.absdiff(prev_gray, gray)
    prev_gray = gray
    return diff.sum() > THRESHOLD

# pipeline
if has_motion(frame):
    detections = yolo(frame)
```

우리 프로젝트 적용:
- ⚠️ 충돌 감지엔 부적합. 객체가 이미 움직이고 있어야 motion 감지됨 → 정지 객체 무시
- 일반 보안 (침입 감지) 에는 적합하지만 우리 case 엔 X

### 참고
- https://github.com/blakeblackshear/frigate

---

## 3. Tesla Autopilot Stack — 엣지의 끝

### 정체
8 카메라 동시 처리 + neural network → steering / brake 명령. 100% 엣지.

### 아키텍처 (공개 정보 기준)

```
[8 Cameras 360°]
   │
   ▼
[FSD Computer (HW3/HW4) — 차량 내부]
   │
   ├─ Image signal processor (ISP) — 카메라 raw → 처리된 이미지
   ├─ Multi-camera fusion — 8 stream 합쳐서 360° 인식
   ├─ Multi-task neural network
   │     - Object detection
   │     - Lane detection
   │     - Depth estimation
   │     - Path planning
   ├─ Redundancy — 칩 2개로 같은 추론 → 결과 비교 → 불일치 시 안전 모드
   └─ Output → Vehicle control unit
   │
   ▼
[Cellular (가끔)]
   - 데이터 수집 (training)
   - OTA 모델 업데이트
   - Telemetry
```

### 채용할 만한 패턴

#### ① **Multi-camera fusion**
- 카메라 N 대 입력 → 하나의 통합 인식
- 각 카메라 따로 처리하면 객체가 카메라 경계 넘어갈 때 ID 끊김
- 통합 처리 시 같은 객체 ID 유지

우리 프로젝트 적용:
- Phase 4+ 카메라 5대 가면 영상 겹침 영역 발생 → fusion 필요
- ReID (Re-Identification) 모델로 카메라 간 같은 객체 매칭

#### ② **Redundancy (이중화)**
- 안전 critical 시스템은 단일 장애점 X
- 같은 추론을 두 칩에서 → 결과 비교

우리 프로젝트:
- 산업안전 도 비슷한 원칙. 추론 컨테이너 죽으면 알람 끊김 → restart policy + healthcheck 필수 (이미 계획됨)

#### ③ **OTA (Over-The-Air) 모델 업데이트**
- 차량 멈출 필요 X. 파킹 중 백그라운드로 새 모델 다운로드 → 다음 시동 시 적용
- 우리 = Edge PC 에 새 모델 hot-swap (서비스 재시작 X 또는 짧은 재시작)

#### ④ **Shadow mode**
- 새 모델을 **운영에 배포하되 의사결정엔 사용 X** — 결과만 로깅
- 일정 기간 운영 모델 vs 새 모델 비교 → 새 모델이 더 좋으면 전환

우리 프로젝트:
- Phase 5+ A/B / canary 배포 시 동일 패턴

### 참고
- Andrej Karpathy 의 Tesla AI Day 발표 (YouTube)

---

## 4. Verkada — Cloud-Managed CCTV

### 정체
**카메라 자체에 NPU 박혀있는 SaaS CCTV**. Edge AI + Cloud management 의 모범 사례.

### 아키텍처

```
[Smart Camera (NPU 내장)]
   ├─ Edge inference (motion, person, vehicle)
   ├─ 짧은 클립 로컬 저장
   └─ Encrypted upload
       │
       ▼
   [Verkada Cloud]
       ├─ Long-term storage
       ├─ Cross-camera search
       ├─ Web dashboard
       └─ Mobile app
```

### 채용할 만한 패턴

#### ① **카메라 = 컴퓨팅 노드**
- 각 카메라가 자체 추론 → 영상 전체를 클라우드 안 보냄
- 알람 + 짧은 클립만 업로드 → 대역폭 99% 절감

우리는 **엣지 PC 1대가 N 카메라** 처리 (카메라가 dumb) 하지만, 영감은 동일.

#### ② **Cross-camera search**
- "지난주에 빨간 모자 쓴 사람 어디 갔지?" → 모든 카메라 통합 검색
- 객체 ReID 모델 + 통합 인덱스

우리 프로젝트:
- Phase 6+ 검색 기능. "최근 위험 이벤트 검색", "특정 작업자 동선" 등.

#### ③ **Cloud dashboard, edge processing**
- 형이 말한 "기능별 다른 머신" 의 정확한 사례
- 추론은 엣지, 사용자 UI / 검색 / 분석은 클라우드

우리 적용:
- Phase 5+ 다이어그램에서 정확히 이 패턴

---

## 5. Industrial Safety AI 스타트업 — 한국 / 글로벌

### 알체라 (Korea, 안면/행동 인식)
- 패턴: 엣지 AI 박스 + 클라우드 관제
- 자체 학습 모델 → 엣지 박스 OTA 배포
- 우리가 따라가는 길과 동일

### Drishti (Google, 제조업)
- 패턴: 엣지 GPU (Jetson) + GCP Vertex AI
- **작업자 동작 분석** (조립 시간, 표준 동작 위반)
- 데이터 수집 → MLOps 루프 → 모델 fine-tune → 자동 배포
- 우리가 Phase 5+ 갈 길

### Voxel51 (제조업/물류)
- 패턴: 엣지 + AWS
- **여러 카메라 통합 동선 분석**
- 객체 ReID 강조

### Wobble (Korea, 건설)
- 패턴: 엣지 + AWS 하이브리드
- 안전모/안전대 미착용 검출 + 충돌 위험
- 우리 프로젝트와 가장 유사

### 공통 패턴
1. **엣지 GPU 필수** — Jetson Xavier/Orin 또는 x86 + T4
2. **TensorRT 로 최적화**
3. **5~15 fps 추론**
4. **클라우드 = 학습 + MLOps + 통합 관제**
5. **카메라 5~30 대로 시작**
6. **고객 LAN 안에 설치, VPN 으로 클라우드 통신**

---

## 6. NVIDIA Metropolis — 산업 AI 플랫폼

### 정체
NVIDIA 가 통째로 만든 **Smart City / Industrial AI 통합 플랫폼**. 엣지부터 클라우드까지.

### 구성
- **DeepStream**: 비디오 파이프라인
- **TAO Toolkit**: 모델 학습 (전이학습 + fine-tune 자동화)
- **Triton Inference Server**: 모델 서빙 (멀티 모델, 멀티 프레임워크)
- **Fleet Command**: 엣지 디바이스 관리
- **Isaac**: 로보틱스 통합

### 채용할 만한 패턴

#### ① **Triton Inference Server**
- 한 서버에 **여러 모델** 동시 서빙 (YOLO + tracker + classifier)
- gRPC / HTTP 양방향
- 동적 batching, 모델 버저닝, 카나리 배포 모두 내장

```
[Inference Container]
    └─ Triton Server
         ├─ yolov8s/1/         (model_version 1)
         ├─ yolov8s/2/         (model_version 2 — canary)
         ├─ deepsort/1/
         └─ collision_judge/1/
```

우리 프로젝트:
- Phase 5+ 모델 여러 개 운영 / 버전 관리 시 도입 검토. **이력서 키워드** 가치 ↑

#### ② **TAO Toolkit — Pretrained 강화**
- NVIDIA 가 학습한 산업용 pretrained 모델 (PeopleNet, TrafficCamNet 등)
- 우리 데이터로 fine-tune 만 하면 됨
- COCO 보다 산업 맥락에 맞는 모델

우리 프로젝트:
- Phase 4+ fine-tune 시 PeopleNet 출발점 검토

### 참고
- https://developer.nvidia.com/metropolis

---

## 7. 채용할 패턴 종합 — 우리 아키텍처 강화

### Phase 1~3 (MVP)
지금 계획 그대로. 단순함이 미덕.

### Phase 4 추가
- ✅ **Frigate 의 motion-triggered inference** (안 함 — 우리 case 부적합)
- ✅ **Tesla 의 OTA 모델 업데이트** — Jenkins 가 모델 hot-swap
- ✅ **DeepStream 의 batched inference** — 카메라 5대 시
- ✅ **Verkada 의 edge processing + cloud dashboard 분리**

### Phase 5+ 차별화
- 🌟 **Triton Inference Server** — 단일 추론 컨테이너 → Triton 으로 (이력서 키워드)
- 🌟 **Cross-camera ReID** — 카메라 경계 넘는 객체 동일 ID 유지
- 🌟 **Shadow mode 배포** — 새 모델 운영 X, 로깅만 → 비교 후 전환
- 🌟 **MQTT 이벤트 버스** (Frigate 패턴) — IoT Core 와 연계
- 🌟 **GStreamer + DeepStream** (NVIDIA 표준) — 진짜 산업급 영상 처리

### Phase 6+ MLOps
- 🌟 **TAO Toolkit fine-tune** — NVIDIA pretrained 출발
- 🌟 **Drishti 같은 동작 분석 추가** — 단순 충돌 → 행동 패턴 분석

---

## 8. 우리 아키텍처 vs 현업 — 매칭표

| 영역 | 우리 (현재 계획) | 산업 표준 | Gap |
|---|---|---|---|
| 엣지 추론 | ✅ | ✅ | 없음 |
| TensorRT 최적화 | Phase 4 | ✅ | 단계별 적용 OK |
| 실시간 알람 | ✅ WebSocket | ✅ WS / MQTT | 없음 |
| 다중 카메라 | Phase 4 | ✅ | 점진 |
| Cross-camera ReID | ❌ | △ (Verkada/Voxel51) | Phase 5+ 차별화 |
| Triton inference | ❌ | △ (NVIDIA, Voxel51) | Phase 5+ |
| MLOps 루프 | Phase 5+ | ✅ | 단계별 |
| Cloud + Edge 분리 | ✅ | ✅ | 없음 |
| OTA 업데이트 | Phase 4 | ✅ (Tesla, Verkada) | 단계별 |
| Multi-stream batching | Phase 4 | ✅ (DeepStream) | 단계별 |

→ **현재 계획만으로도 산업 표준의 80%**. 차별화는 Phase 5+ 에 ReID + Triton + DeepStream.

---

## 결론

**채용할 핵심 패턴 5가지** (우리 프로젝트 강화):

1. **Tesla 의 OTA 모델 hot-swap** — 서비스 재시작 X
2. **Frigate 의 MQTT 이벤트 버스** — loose coupling, 다중 사이트 대비
3. **DeepStream 의 batched inference** — 카메라 N대 시 GPU 효율
4. **Verkada 의 edge/cloud 분리** — 우리가 이미 가는 길
5. **NVIDIA Triton** (Phase 5+) — 모델 여러 개 / 버전 / 카나리 모두 매니지드

**채용 안 할 것**:
- Frigate 의 motion-triggered inference (우리 case 부적합)
- AWS Panorama (락인 + 비용)
- 단일 컨테이너 all-in-one (우리는 micro-service 학습 목적)

**Phase 5+ 차별화 포인트** (이력서/포트폴리오):
- Cross-camera ReID
- Triton Inference Server
- Shadow mode A/B 배포
- DeepStream pipeline
