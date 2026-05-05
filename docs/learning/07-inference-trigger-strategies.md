# Inference Trigger 전략 — Frame Skipping 너머

> 단순 frame skipping 보다 똑똑한 추론 트리거 전략들.
> "이벤트 성으로 움직임 감지되면 열심히 추론, 밤시간 안 쓴다" 같은 아이디어 정리.

---

## 1. 추론 트리거 전략 6가지 비교

| 전략 | 작동 | 장점 | 단점 | 우리 case |
|---|---|---|---|---|
| ① Fixed skip | N프레임마다 1번 | 단순 | 고정 부하 | MVP |
| ② Adaptive (시간 기반) | target_interval 마다 | 부하 적응 | 정적 fps | MVP |
| ③ Motion-triggered | 배경 차이 감지 시만 | GPU 90% 절감 | 정지 객체 X | ❌ |
| ④ Schedule-based | 시간대별 on/off | 밤 자원 절약 | 사고 시간 보장 X | 보조 |
| ⑤ ROI-based | 위험구역만 추론 | 부하 ↓ | 동선 추적 한계 | 보조 |
| ⑥ Detection-density | 객체 있을 때만 정밀 | 자연스러움 ✅ | 살짝 복잡 | **권장** |
| ⑦ Event-driven escalation | 위험 임박 시 fps↑ | 가장 효율 ✅ | 구현 복잡 | **권장** |
| ⑧ Two-stage cascade | 가벼운 → 무거운 모델 | 균형 | 두 모델 관리 | Phase 5+ |

---

## 2. ❌ Motion-triggered — 우리 case 부적합

### 작동
배경과 현재 frame 차이 (cv2.absdiff) → 픽셀 변화량이 임계 넘으면 추론.

```python
prev_gray = None
def has_motion(frame, threshold=10000):
    global prev_gray
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if prev_gray is None:
        prev_gray = gray
        return False
    diff = cv2.absdiff(prev_gray, gray)
    prev_gray = gray
    return diff.sum() > threshold
```

### 왜 우리 case 엔 안 맞나
- **정지 객체 무시**: 작업자가 위험 구역에 들어가서 가만히 있으면 motion=0 → 추론 안 함 → 위험 놓침
- **그림자/조명 변화 false positive**: 해 그림자가 지나가도 motion 감지
- **충돌 감지 본질**: "지금 움직이고 있냐" 가 아니라 "두 객체의 상대 위치/속도" 가 핵심

→ Frigate (홈 보안용) 에선 정답이지만, 산업안전 충돌 감지엔 ❌.

---

## 3. ⚠️ Schedule-based — 보조용으로만

### 작동
```python
from datetime import datetime

def get_target_fps():
    hour = datetime.now().hour
    if 22 <= hour or hour < 6:
        return 5         # 야간 — fps ↓ (작업자 적음)
    if 12 <= hour < 13:
        return 5         # 점심시간
    return 15            # 평상시
```

### 문제
- 사고가 야간에도 일어남 (24시간 운영 공장)
- 점심시간에도 청소 작업 등 발생
- **단독 사용 X**. ⑥/⑦ 와 결합해 보조

### 권장 사용
- **공장 비가동 시간 (확실히 사람 없을 때)** 만 fps 0 또는 1
- 사람이 들어오면 즉시 ramp-up

---

## 4. ⚠️ ROI-based — 좋지만 동선 한계

### 작동
카메라 시야 중 **위험 zone (관리자가 그린 polygon)** 안에만 추론.

```python
def in_risk_zone(detection, zone_polygon):
    cx, cy = detection.center
    return cv2.pointPolygonTest(zone_polygon, (cx, cy), False) >= 0

# 추론 후 zone 안 객체만 충돌 판정
detections = yolo(frame)
in_zone = [d for d in detections if in_risk_zone(d, RISK_ZONE)]
```

### 문제
- **객체가 zone 진입 직전 (순간) 감지 못 함** → 늦은 알람
- ROI 외 영역도 detection 은 해야 추적 끊김 방지

### 권장 사용
- **risk_score 가중치** 로 사용 (zone 안이면 +20점)
- 추론 자체를 ROI 로 자르진 X

---

## 5. ✅ Detection-Density 기반 — 권장 ①

### 핵심 아이디어
**객체가 있을 때만 본격 추론**. 객체 없는 빈 영상은 fps 1 로 충분.

```python
import time

state = {
    "last_detection_count": 0,
    "last_full_inference": 0,
    "current_fps": 1.0,  # idle 상태 fps
}

def get_target_fps():
    """객체 수에 따라 fps 동적 조정"""
    if state["last_detection_count"] == 0:
        return 1.0       # 객체 없음 — idle
    if state["last_detection_count"] >= 1:
        return 15.0      # 객체 있음 — 본격 추론
    return 5.0           # 미정 fallback

last = 0
while True:
    ret, frame = cap.read()
    now = time.time()
    interval = 1.0 / get_target_fps()

    if now - last < interval:
        continue
    last = now

    # 추론
    detections = yolo(frame)
    state["last_detection_count"] = len(detections)

    if detections:
        tracks = deepsort(detections)
        risk = collision_judge(tracks)
        push_to_websocket(...)
```

### 효과
- 빈 영상 (밤 / 점심) 에 fps 1 → GPU 사용률 5%
- 사람 등장 즉시 fps 15 ramp-up → 정상 추론
- 평균 GPU 부하 **70% 절감**

### 주의
- 객체 사라지면 즉시 fps 1 로 떨어뜨리지 말 것 (3~5초 hysteresis 두기)
- 그렇지 않으면 객체 깜빡일 때마다 fps oscillation

---

## 6. ✅ Event-Driven Escalation — 권장 ②

### 핵심 아이디어
**위험 임박 시 fps 증가**. TTC < 3초 진입하면 fps 30 으로 올려서 정밀 추적.

```python
def get_target_fps_by_risk():
    risk = get_current_max_risk_score()
    if risk >= 76:    return 30   # 긴급 — 최대 정밀
    if risk >= 51:    return 20   # 위험
    if risk >= 26:    return 10   # 주의
    return 5                       # 정상
```

### 왜 효과적
- 평상시 fps 낮춰서 GPU 절약
- **위험 순간 = fps 최대 = 가장 정확한 충돌 예측**
- 사고 직전 영상 클립도 fps 높은 상태로 저장됨 (학습 데이터 가치 ↑)

### 결합

**Detection-density + Event-driven 조합** (베스트):

```
객체 없음     → fps 1
객체 있음 (정상) → fps 10
주의          → fps 15
위험          → fps 25
긴급          → fps 30
```

---

## 7. ⚙️ Two-stage Cascade — Phase 5+ 검토

### 작동
1. **Stage 1**: 가벼운 detector (YOLOv8n, 10ms) 30fps → 사람/지게차 검출만
2. **Stage 2**: 검출 시 무거운 모델 (YOLOv8m + classifier) 15fps → 정밀 추적

### 장점
- 30fps 정밀 모니터링 + 무거운 모델 정확도
- 다중 카메라 GPU 효율 ↑

### 단점
- 두 모델 관리 (학습/배포 2배)
- Triton Inference Server 같은 서빙 인프라 필요

---

## 8. 우리 프로젝트 권장 — 단계별

### Phase 1~2 (MVP)
**②번 Adaptive (시간 기반) 만**.

```python
target_interval = 1.0 / 15
last = 0
while True:
    if time.time() - last < target_interval:
        continue
    # ...
```

코드 단순. 바로 써도 됨.

### Phase 3 (개선)
**⑥번 Detection-Density 추가**.

```python
target_fps = 1.0 if no_recent_detection else 15.0
```

객체 없을 때 GPU 부하 줄임.

### Phase 4 (운영 진입)
**⑦번 Event-Driven Escalation 추가**.

```python
target_fps = base_fps_by_density() * (1 + risk_score / 100)
# 0~25: 1x / 26~50: 1.3x / 51~75: 1.7x / 76~100: 2x
```

위험 순간 fps 자동 ramp-up.

### Phase 5+ (고도화)
- Two-stage cascade (Triton)
- Schedule-based (공장 비가동 시간)
- ROI 가중치 (risk_score 에 +)

---

## 9. 코드 통합 예시 (Phase 4 수준)

```python
import time
from collections import deque

class AdaptiveInferenceTrigger:
    def __init__(self):
        self.last_inference = 0
        self.recent_detections = deque(maxlen=30)  # 최근 30프레임 detection 카운트
        self.recent_max_risk = 0

    def update(self, detections, risk_score):
        self.recent_detections.append(len(detections))
        self.recent_max_risk = max(self.recent_max_risk * 0.9, risk_score)  # decay

    def target_fps(self) -> float:
        # Density 기반 base
        recent_avg = sum(self.recent_detections) / max(len(self.recent_detections), 1)
        if recent_avg < 0.1:
            base = 1.0
        elif recent_avg < 1:
            base = 5.0
        else:
            base = 15.0

        # Risk escalation
        if self.recent_max_risk >= 76: base = max(base, 30.0)
        elif self.recent_max_risk >= 51: base = max(base, 20.0)
        elif self.recent_max_risk >= 26: base = max(base, 12.0)

        return base

    def should_infer(self) -> bool:
        now = time.time()
        target_interval = 1.0 / self.target_fps()
        if now - self.last_inference < target_interval:
            return False
        self.last_inference = now
        return True


# 사용
trigger = AdaptiveInferenceTrigger()
while True:
    ret, frame = cap.read()
    if not trigger.should_infer():
        continue

    detections = yolo(frame)
    tracks = deepsort(detections)
    risk = collision_judge(tracks)
    trigger.update(detections, risk)
    push_result(detections, tracks, risk)
```

---

## 결론

- **Motion-triggered** ❌ 우리 case 부적합 (정지 객체 무시)
- **Schedule** 보조용으로만 (단독 X)
- **ROI** risk_score 가중치로만 사용
- ✅ **Detection-Density (객체 있을 때만 본격) + Event-Driven Escalation (위험 시 fps↑)** 조합이 우리 정답
- 평균 GPU 부하 70% 절감 + 위험 순간 fps 30 정밀 추적
- Phase 4 부터 도입 권장
