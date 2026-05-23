# 31 — Inference 성능 튜닝 노하우

작성: 2026-05-23
배경: 카메라 2대 + 실추론 시연 안정성 확보 작업 (feat/per-camera-config) 중 측정·튜닝한 결과를 한 곳에 정리.

다음에 동일/유사 상황 (시연 직전 CPU 부족 / 화면 깨짐 / frame drop) 만나면 이 문서를 가이드 삼아 진단/튜닝.

---

## 1. 측정 — 추측 말고 데이터로

튜닝 전 반드시 측정. "그냥 느낌상 무겁다" 로 노브 돌리면 잘못된 곳 만짐.

### 1-1. 가장 빠른 진단 — docker stats

```bash
docker stats --no-stream
```

실시간으로 보고 싶으면 (Ctrl+C 로 종료):

```bash
docker stats
```

컬럼이 곧 부하 매핑:

| 컨테이너 | 그 안에서 일어나는 일 | 보통 정상값 |
|---------|---------------------|-----------|
| `mock-camera` | mediamtx + ffmpeg (mp4 → RTSP 패킷화) | ~1-3% |
| `inference` | RTSP 디코딩 + **YOLO 추론** + BoT-SORT + JPEG 인코딩 + MJPEG 송출 + WS push | 카메라 1대 추론 ~315% (Mac M-series) |
| `backend` | WS 받기 + DB 저장 | 0.5-2% |
| `frontend` | nginx static 서빙 | 0% |
| `postgres` | INSERT/SELECT | 0.05-1% (alert 폭주 아니면) |

> CPU 200% = 멀티코어 합산 2 코어. Mac 4코어면 400% 가 max.

### 1-2. YOLO 가 진짜 병목인지 — A/B 테스트

```bash
# inference 환경변수 잠깐 바꿔서 (docker-compose.yml 직접 또는 일회성)
USE_REAL_INFERENCE=false docker compose up -d --force-recreate inference
sleep 5
docker stats --no-stream
```

inference CPU 가 **~315% → ~26%** 로 떨어지면 **YOLO 가 ~92% 책임** 확정 (실측).

→ 카메라 1대 추론치 ~315% 중 약 290% pt 가 YOLO, 나머지 26% 가 디코딩 + JPEG 인코딩 + MJPEG + WS push baseline.

### 1-3. 더 깊은 진단 — py-spy

함수별 CPU 점유 보고 싶으면:

```bash
docker compose exec inference bash
pip install py-spy
py-spy top --pid 1
```

`run_tracking` (YOLO) 이 80%+ 차지하는 게 정상.

---

## 2. 부하 분포 실측 (Mac M-series 4코어, 2026-05-23)

| 시나리오 | inference CPU | 비고 |
|----------|--------------|------|
| 카메라 1대 + YOLO 실추론 | **315%** | YOLO 가 책임 |
| 카메라 1대 + dummy (YOLO off) | **26%** | 디코딩 + MJPEG + ring buffer baseline |
| 카메라 2대 + YOLO 한 쪽만 (active) | **~325%** | active 한 카메라치 + 다른 카메라 디코딩 |
| 카메라 2대 + YOLO 두 쪽 동시 | **~600% 예상** | Mac 4코어 한도 (400%) 초과 → frame drop |

→ **카메라 2대를 다 추론하는 건 Mac 시연 환경에서 불가**. ACTIVE_CAM_ID 로 active 1대만 추론.

---

## 3. 튜닝 노브 매트릭스

### 3-1. 가장 효과 큰 노브 (CPU 절감 위주)

| 노브 | 변경 | CPU 절감 | 부작용 | 시연 적합도 |
|------|------|---------|--------|------------|
| `ACTIVE_CAM_ID=cam-XX` (env / yaml / endpoint) | 한 번에 한 카메라만 추론 | -50% per 카메라 | 비활성 카메라는 alert/bbox 갱신 안 됨 | ⭐⭐⭐⭐⭐ (필수) |
| `PUSH_EVERY_N_FRAMES=4` (env, 기본 2) | YOLO 호출 빈도 절반 | -50% | bbox 갱신 15Hz → 7.5Hz | ⭐⭐⭐⭐⭐ |
| `PUSH_EVERY_N_FRAMES=6` | -67% | bbox 갱신 5Hz (눈에 띄게 끊김) | ⭐⭐⭐ |
| GPU 가속 (NVIDIA, `docker-compose.gpu.yml`) | YOLO 추론 GPU 로 | **-80~90%** | 없음 (NVIDIA 머신 필요) | ⭐⭐⭐⭐⭐ (있을 때만) |
| `imgsz=480` (tracker.py 코드 변경 필요, 기본 640) | YOLO 입력 해상도 ↓ | -30~40% | 작은 객체 검출률 ↓ | ⭐⭐⭐⭐ |

### 3-2. 화면 깨짐 완화 노브 (CPU 효과 작음)

| 노브 | 변경 | 효과 | 부작용 |
|------|------|------|--------|
| `STREAM_POLL_HZ=15` (env, 기본 30) | MJPEG 송출 절반 | 브라우저 부담 ↓ → 화면 깨짐 완화 | 영상 부드러움 약간 ↓, CPU 효과 작음 |

### 3-3. 안정성 노브 (CPU 와 무관)

| 노브 | 변경 | 효과 |
|------|------|------|
| `inference_cameras.yaml` 의 `source: /video/test.mp4` | RTSP → mp4 파일 직접 읽기 (mock-camera 우회) | 패킷 손실 0, 재현성 ↑ |
| `RECONNECT_DELAY=N` (env, 기본 3) | RTSP 연결 끊김 재시도 간격 | 안정적 환경이면 5~10 (재시도 폭주 방지), 불안정하면 1~2 |

### 3-4. 비추 (한계 도달 / 시연 직전 부담)

| 노브 | 왜 비추 |
|------|--------|
| 모델 가중치 더 작게 (yolov8n 이하) | 이미 nano 기반 — 더 작은 ultralytics 모델 없음. 재학습 부담 |
| ONNX export | 1.5~2배 빠름이지만 빌드 컨테이너 dep 변경 + 1~2 시간 작업. 시연 직전 부담 |
| `asyncio.to_thread` 로 YOLO 분리 | CPU 총합 그대로지만 mjpeg/ws 응답성 ↑. 시연용으로는 효과 작음 |

---

## 4. 시연 권장 조합

### 4-1. Mac 시연 (대부분 케이스)

```yaml
# docker-compose.yml inference environment
- USE_REAL_INFERENCE=true
- ACTIVE_CAM_ID=cam-01           # 또는 yaml 의 active_cam_id
- PUSH_EVERY_N_FRAMES=2          # 또는 4 (CPU 부족 시)
- STREAM_POLL_HZ=30              # 또는 15 (화면 깨짐 발생 시)
```

기대 inference CPU: **~315%** (1대 active + 다른 카메라 디코딩만).

### 4-2. NVIDIA GPU 환경

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

GPU 가속만으로 위 튜닝 거의 다 불필요. **모든 카메라 동시 추론도 가능**.

### 4-3. CPU 시연 + 카메라 N대 동시 추론 강제 시

옵션:
- `ACTIVE_CAM_ID=` (비움) + `PUSH_EVERY_N_FRAMES=6` (모든 카메라 5Hz 추론)
- 또는 카메라당 `push_every_n` 분리 (코드 변경 필요 — 미래 작업)

---

## 5. 함정 (꼭 피해야 할 실수)

### 5-1. 하드코딩 변수는 env 가 안 먹음

**증상**: `PUSH_EVERY_N_FRAMES=4 docker compose up -d --force-recreate inference` 후에도 CPU 변화 없음.

**원인**: server.py 안에 `PUSH_EVERY_N_FRAMES = 2` 같이 하드코딩 돼있으면 env 가 무시됨.

**확인**:
```bash
grep -n "PUSH_EVERY_N_FRAMES\|STREAM_POLL_HZ" services/inference/server.py | grep "="
```

→ `= int(os.getenv(...))` 형태여야 env 로딩 정상. `= 2` 같으면 하드코딩.

→ feat/per-camera-config (PR) 에서 3개 노브 모두 `int(os.getenv(...))` 로 패치 완료.

### 5-2. force-recreate 직후 일시적 CPU ↓ 는 placebo

**증상**: `docker compose up -d --force-recreate inference` 직후 첫 5초 CPU 가 매우 낮음 (90% 등). "내 튜닝이 먹었다!" 착각.

**원인**: 컨테이너 시작 직후 RTSP 연결 + YOLO 모델 로드 + mediamtx 스트림 페치 안정화 중. 추론이 아직 진짜로 안 도는 상태.

**확인**: 재시작 후 **30초 대기** 후 측정. 그 시점 CPU 가 진짜 정상값. 두 번 측정해서 같은 값 나와야 확정.

### 5-3. "해상도 낮아짐" 은 사실 갱신 빈도 낮아짐

**증상**: PUSH_EVERY_N_FRAMES=4 로 바꾼 뒤 "영상 해상도가 낮아진 것 같다".

**원인**: PUSH_EVERY_N_FRAMES 는 YOLO + WS 송출 빈도만 영향. **MJPEG 영상 송출은 STREAM_POLL_HZ 가 결정** (기본 30Hz 유지). 영상 해상도는 변화 0.

→ 실제로 변한 건 **bbox 갱신 빈도 (15Hz → 7.5Hz)**. 객체가 빠르게 움직이면 bbox 가 한 박자 늦게 따라옴 → "흐릿한 인상" → "해상도 낮아진 것 같다" 로 인지됨.

확인 방법:
```bash
docker compose logs inference | grep "frame size:"
```

`[cam cam-XX] frame size: 1920x1080` 같이 원본 해상도 그대로 찍히면 영상 자체 해상도는 변화 X.

### 5-4. MJPEG 자체는 CPU 부담 작지만 화면 깨짐의 시각적 원인

**측정**: USE_REAL_INFERENCE=false 일 때 inference CPU 26%. 그 안에 MJPEG 송출 + 인코딩 합쳐 5~10% 정도.

→ MJPEG 가 CPU 잡아먹는 건 아닌데 **30Hz 송출이 브라우저 부담 → 화면 깨짐 시각적 원인** 가능. `STREAM_POLL_HZ=15` 가 화면 깨짐만 별도로 잡는 노브.

### 5-5. 컨테이너 거치는 비용은 거의 0

mock-camera → inference → backend → frontend → postgres 모두 측정값:

```
mock-camera : 1.16%
backend     : 0.51%
frontend    : 0.00%
postgres    : 0.05%
inference   : 315%   ← 압도적
```

→ "컨테이너 여러 개 거쳐서 느린 것" 이라는 직관은 **틀림**. inference 안의 YOLO 가 95% 책임.

→ mp4 직접 읽기로 바꿔도 mock-camera 1% 만 줄어듦. CPU 절감 목적이면 의미 없음 (안정성 / 재현성 측면 가치는 별개).

---

## 6. 단계별 튜닝 순서 (시연 직전 권장)

1. **측정 먼저** — `docker stats --no-stream` 으로 inference CPU 확인
2. **ACTIVE_CAM_ID 설정** — `inference_cameras.yaml` 의 `active_cam_id: cam-01` (이미 default)
3. **그래도 부족하면** — `PUSH_EVERY_N_FRAMES=4` env 추가, 재시작, 30초 대기 후 재측정
4. **화면 깨짐 있으면** — `STREAM_POLL_HZ=15` env 추가
5. **그래도 부족하면** — `PUSH_EVERY_N_FRAMES=6` 또는 NVIDIA 머신 확보

각 단계마다 `docker stats` 로 효과 확인. 한 번에 다 바꾸지 말 것 (어떤 노브가 무슨 효과인지 알 수 없게 됨).

---

## 7. 측정 시각화 도구

| 도구 | 명령 | 용도 |
|------|------|------|
| docker stats (실시간) | `docker stats` | 컨테이너별 CPU/MEM 1초 갱신 |
| docker stats (한 번) | `docker stats --no-stream` | 스크립트 친화적, 한 번 찍고 끝 |
| watch | `watch -n 1 docker stats --no-stream` | 1초마다 갱신 (no-stream + watch 조합) |
| py-spy | `py-spy top --pid 1` (컨테이너 안) | 함수별 CPU 점유 (htop 스타일) |
| Docker Desktop GUI | Containers tab | 시각 차트, Mac/Windows GUI |

---

## 8. 미래 작업 (시연 후 검토)

| 작업 | 효과 | 노력 | 메모 |
|------|------|------|------|
| GPU 디코딩 (NVDEC/VAAPI) | 디코딩 CPU 0 | OpenCV CUDA 빌드 필요 (큰 작업) | 디코딩 5% 만 절감 — YOLO GPU 와 같이 가야 의미 |
| ONNX export | YOLO CPU 1.5~2배 | 1~2 시간 | inference Dockerfile dep 변경 |
| asyncio.to_thread 로 YOLO 분리 | mjpeg/ws 응답성 ↑ | 30분 | CPU 총합 변화 0 |
| 카메라당 PUSH_EVERY_N_FRAMES 분리 | per-cam 튜닝 | CameraConfig 필드 추가 | 모든 카메라 동시 추론 시 유용 |
| 추론 빈도 자동 적응 (queue 깊이 보고) | 부하 자동 분산 | 1일 | 정교한 백프레셔 — 시연엔 과함 |

---

## 9. 관련 파일

- [services/inference/server.py](../../services/inference/server.py) — 튜닝 노브 정의 (env 로딩)
- [services/inference/inference_cameras.yaml](../../services/inference/inference_cameras.yaml) — 카메라별 설정 + ACTIVE_CAM_ID default
- [docker-compose.yml](../../docker-compose.yml) — env 주입
- [docker-compose.gpu.yml](../../docker-compose.gpu.yml) — GPU 변형
- [HANDOFF.md](../../HANDOFF.md) — 환경변수 표 + 카메라 설정 워크플로우
- [docs/learning/26-rtsp-packet-loss-detection-accuracy.md](26-rtsp-packet-loss-detection-accuracy.md) — RTSP 패킷 손실 사례 (관련)
