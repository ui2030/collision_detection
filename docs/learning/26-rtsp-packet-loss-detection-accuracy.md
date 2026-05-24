# 26. RTSP 패킷 손실이 YOLO 검출 정확도에 미치는 영향

> Phase 3 통합 후 실 영상 검증 시 부딪힌 문제 사례.
> "학습 코드 standalone 으로 mp4 돌리면 잘 되는데 우리 서비스에선 forklift 검출 X" 원인 분석.
> 향후 비슷한 증상 마주쳤을 때 진단 흐름 + 해결 옵션 정리.

---

## 1. 증상

- inference 가 RTSP 스트림에서 frame 읽어 YOLO11n + BoT-SORT 추론
- frontend 에 forklift 박스 **거의 안 그려짐**
- 같은 모델, 같은 영상 (mp4) 을 학습 코드 standalone (`main_test.py`) 로 돌리면 **잘 잡힘**

→ 모델 자체는 OK. inference 서비스 환경에서만 검출 실패.

## 2. 진단 흐름

### Step 1: 모델 / pipeline 살아있는지 확인

```bash
docker compose exec inference env | grep -E "USE_REAL|MODEL_PATH"
docker compose logs backend --tail 100 | grep -E "ingest|WebSocket"
```

기대:
- `USE_REAL_INFERENCE=true`
- `MODEL_PATH=/app/models/forklift_v1.pt`
- backend 에 `WebSocket /internal/ingest [accepted]` 보임

→ pipeline 자체는 정상 (inference push, backend fan-out).

### Step 2: 모델이 frame 에서 뭔가 잡긴 하는지 raw inference 테스트

```bash
docker compose exec inference python -c "
import cv2
from ultralytics import YOLO
m = YOLO('/app/models/forklift_v1.pt')
cap = cv2.VideoCapture('rtsp://mock-camera:8554/test-cam')
ok, frame = cap.read()
cap.release()
results = m(frame, conf=0.01, verbose=False)
print(f'검출 후보 {len(results[0].boxes)} 개')
for box in results[0].boxes:
    print(f'  cls={int(box.cls)} conf={float(box.conf):.3f}')
"
```

우리 케이스 결과:
```
검출 후보 18 개
  cls=0 conf=0.678   ← STRICT_CONF=0.6 통과 가능!
  cls=0 conf=0.149
  ...
```

→ 모델은 conf 0.6+ 짜리 forklift 검출 **가능**. 단지 안정적이지 않을 뿐.

### Step 3: RTSP 품질 확인 (결정적)

```bash
docker compose logs mock-camera --tail 30 | grep -i "lost\|error"
```

우리 케이스:
```
WAR [RTSP] [session 7d029c25] 37 RTP packets lost
WAR [RTSP] [session 7d029c25] 37 RTP packets lost
WAR [RTSP] [session b66a58e0] 12 RTP packets lost
...
```

→ **30초~1분마다 패킷 손실 반복**. 이게 원인일 가능성 매우 높음.

## 3. 왜 RTSP 패킷 손실이 검출에 큰 영향?

```
mp4 파일 (학습 코드)            RTSP 스트림 (우리)
─────────────                    ──────────────
mp4 컨테이너                      mediamtx → ffmpeg → RTP over UDP
   │                                 │
   │                                 │ (간헐적 패킷 손실)
   ▼                                 ▼
cv2 가 무손실 디코딩                cv2 가 H264 디코딩 시도
   │                                 │
   │                                 │ ← reference picture 손실로
   │                                 │   macroblock 깨짐 / 흐림
   ▼                                 ▼
깨끗한 BGR frame                    열화된 BGR frame
   │                                 │
   ▼                                 ▼
YOLO 견고하게 검출 (conf 0.7+)      YOLO 들쭉날쭉 (conf 0.3 ~ 0.7)
   │                                 │
   ▼                                 ▼
BoT-SORT new_track_thresh=0.4 통과  통과/실패 반복 → ID 끊김
   │                                 │
   ▼                                 ▼
화면에 박스 안정                     박스 깜빡 / 없음
```

H264 의 P-frame 은 이전 reference picture 에 의존 — 한 패킷 손실이 **이후 다수 frame 의 디코딩 품질** 을 망친다. 우리 로그의 `Missing reference picture` 메시지가 그 증거.

## 4. 우리 코드의 어디서 막히나

`services/inference/tracker.py`:

```python
STRICT_CONF = 0.6       # 화이트리스트 등록 임계값
DETECT_CONF = 0.1       # YOLO 검출 최소 conf
```

`services/inference/botsort.yaml`:

```yaml
new_track_thresh: 0.4   # ID 부여 문턱
track_buffer: 30        # 가림 복원 (Phase 3 perf tuning 으로 60→30)
```

흐름:
1. YOLO 가 conf 0.1 이상 박스 다 출력 (열화 frame 에선 conf 들쭉날쭉)
2. BoT-SORT 가 conf 0.4 이상만 신규 track ID 부여
3. 우리 코드가 conf 0.6 이상 통과 시에만 화이트리스트 등록
4. 화이트리스트 미등록 + conf 낮은 박스는 즉시 폐기

→ **2~3 단계에서 자주 떨어짐** → 안정 추적 X.

## 5. 해결 옵션 (단기 ~ 장기)

### 즉시 (5분, 검증용 튜닝)

`botsort.yaml`:
```yaml
new_track_thresh: 0.25    # 0.4 → 0.25, 신규 track 더 쉽게 시작
```

`tracker.py`:
```python
STRICT_CONF = 0.4         # 0.6 → 0.4, 화이트리스트 등록 완화
```

장점: 손쉬움. 단점: 오탐 가능성 ↑.

### 단기 (RTSP 품질 개선)

`infra/mediamtx/mediamtx.yml` 또는 ffmpeg 명령에서:

```
ffmpeg -re -stream_loop -1 -i /video/test.mp4 \
  -c:v libx264 -preset ultrafast -tune zerolatency \
  -f rtsp -rtsp_transport tcp rtsp://localhost:8554/test-cam
```

- `-c copy` → `-c:v libx264` 재인코딩 (CPU ↑, 안정성 ↑)
- `-rtsp_transport tcp` UDP 대신 TCP 사용 — **패킷 손실 0** (대신 latency ↑)

> ⚠ 실제 IP 카메라는 보통 UDP RTSP 라 dev 환경과 prod 환경이 다를 수 있음.

inference 측 cv2 옵션:
```python
cap = cv2.VideoCapture(
    url,
    cv2.CAP_FFMPEG,
)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
```

### 중기 (모델 측 개선)

- **학습 데이터 확장** — RTSP 손실 영상 / 다양한 카메라 / 다양한 조명 추가
- **yolo11n → yolo11s/m** — 작은 모델은 열화 frame 에 더 약함
- **Test-time augmentation (TTA)** — 추론 시 여러 변형 합쳐 안정성 ↑

### 장기 (production 환경)

- 실 카메라는 보통 H.264 + RTP/RTSP. mediamtx 의 패킷 손실은 mock 환경 특유
- 실 운영에선 카메라 NVR 이 처리, inference 는 NVR 의 mp4/HLS 로 받기도 함
- jitter buffer, FEC, retransmission 같은 RTP 안정화 기법 검토

## 6. 검증 명령 모음

### RTSP 손실 모니터링

```bash
docker compose logs mock-camera -f | grep -i "lost"
```

### 연속 frame 추적 시뮬 (튜닝 효과 확인용)

```bash
docker compose exec inference python -c "
import cv2
from ultralytics import YOLO
m = YOLO('/app/models/forklift_v1.pt')
cap = cv2.VideoCapture('rtsp://mock-camera:8554/test-cam')
for i in range(20):
    ok, frame = cap.read()
    if not ok: continue
    r = m.track(source=frame, persist=True, iou=0.45, conf=0.1,
                tracker='/app/svc/botsort.yaml', verbose=False)[0]
    has_id = r.boxes.id is not None
    confs = r.boxes.conf.cpu().tolist() if len(r.boxes) else []
    print(f'frame {i}: {len(r.boxes)} boxes, tracked={has_id}, max_conf={max(confs) if confs else 0:.3f}')
cap.release()
"
```

기대: 튜닝 후 `tracked=True` 빈도 증가 + max_conf > 0.6 안정.

### 학습 원본 영상으로 회귀 검증

mock-camera 의 mp4 를 학습 코드 원본 영상 (e.g. `main3.mp4`) 로 교체 후 같은 테스트 → 모델 한계인지 RTSP 문제인지 분리.

## 7. 우리 케이스 결론 (2026-05-19)

- ✅ 모델 OK: raw inference 에서 conf 0.678 짜리 forklift 검출 확인
- ✅ Pipeline OK: backend `/internal/ingest` accepted, `/ws/detect` broadcast 정상
- ⚠ RTSP 손실: mock-camera 로그에 RTP packet lost 빈번 — 열화 frame 이 모델에 들어감
- 다음 단계: 위 5번의 "즉시 튜닝" 으로 회복 시도 → 안 되면 "단기 RTSP 품질 개선"

## 8. 자가 점검

- [ ] RTSP H264 P-frame 의존성을 설명할 수 있다
- [ ] `cv2.VideoCapture` 가 RTSP 와 mp4 를 다르게 처리하는 이유를 안다
- [ ] BoT-SORT 의 `new_track_thresh` 와 우리 `STRICT_CONF` 의 차이를 설명할 수 있다
- [ ] `Missing reference picture` 경고가 무엇을 의미하는지 안다
- [ ] mp4 검증 잘 되던 모델이 RTSP 에서 떨어지면 어디서부터 의심해야 하는지 안다

## 9. 관련 파일

- [services/inference/tracker.py](../../services/inference/tracker.py) — STRICT_CONF / DETECT_CONF
- [services/inference/botsort.yaml](../../services/inference/botsort.yaml) — new_track_thresh / track_buffer
- [infra/mediamtx/mediamtx.yml](../../infra/mediamtx/mediamtx.yml) — RTSP 송출 설정 (개선 대상)
- [docs/learning/20-deepsort-deep-dive.md](20-deepsort-deep-dive.md) — 추적기 일반 이론
- [docs/learning/21-yolo-ultralytics.md](21-yolo-ultralytics.md) — YOLO 추론 인자
- [docs/proposals/08-tracker-choice.md](../proposals/08-tracker-choice.md) — BoT-SORT 선택 사유
