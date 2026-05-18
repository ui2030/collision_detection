# 제안 07: DeepSORT + TTC 기반 충돌 위험 감지 설계

> 대상 Phase: **Phase 3** — YOLO + DeepSORT 실제 추론 연결
> 작성 목적: 알고리즘 흐름 정리 + 구현 전 팀 공유용
> 참고 파일: `services/inference/server.py` (`_build_dummy_detection_frame` 교체 지점)

---

## 1. 전체 파이프라인 흐름

```
RTSP 프레임
    │
    ▼
YOLO 검출 (Ultralytics)
    │ Detection 목록: [{bbox, class_id, confidence}, ...]
    ▼
DeepSORT 트래킹
    │ ┌──────────────────────────────────┐
    │ │ Kalman Filter                    │
    │ │  ↳ 이전 트랙 위치 → 다음 위치 예측 │
    │ │ Mahalanobis Distance Gate (1차) │
    │ │  ↳ 예측 범위 벗어난 detection 제거│
    │ │ Cosine Similarity Gate (2차)    │
    │ │  ↳ 외형 특징 불일치 detection 제거│
    │ │ Hungarian Algorithm (최종 매칭) │
    │ └──────────────────────────────────┘
    │ Track 목록: [{track_id, bbox, velocity}, ...]
    ▼
TTC 계산 (충돌까지 남은 시간)
    │ 트랙 쌍(i, j)마다 → TTC 값 (초)
    ▼
Risk Score 계산
    │ TTC → 0~1 위험도 점수
    ▼
Hysteresis Episode 관리 (현재 server.py 에 구현)
    │ ON(0.6) / OFF(0.3) / merge_gap(5s)
    ▼
DetectionFrame → backend /internal/ingest WS 전송
```

---

## 2. YOLO 검출

### 역할

각 프레임에서 객체를 찾아 bbox(bounding box)와 클래스(person, forklift 등)를 반환한다.
DeepSORT 에 넘기기 전의 "원시 감지" 단계.

### 코드 스케치

```python
from ultralytics import YOLO

model = YOLO("yolo11n.pt")  # 모델 크기: n(nano) < s < m < l < x

def detect(frame_bgr):
    results = model(frame_bgr, verbose=False)[0]
    detections = []
    for box in results.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        detections.append({
            "bbox": [x1, y1, x2 - x1, y2 - y1],  # [x, y, w, h] — DeepSORT 입력 형식
            "confidence": float(box.conf[0]),
            "class_id": int(box.cls[0]),
        })
    return detections
```

### 주의사항

- YOLO는 매 프레임 독립적으로 검출 → 같은 사람이 프레임마다 다른 bbox를 가질 수 있음.
- track_id가 없다. 동일 객체임을 연속 추적하는 것은 DeepSORT 담당.
- 검출 클래스를 `person`, `forklift`(custom 학습 필요) 등으로 제한하려면 `classes=[0, 1]` 파라미터 사용.

---

## 3. DeepSORT 트래킹

### DeepSORT란

SORT(Simple Online Realtime Tracking)에 외형 특징(Re-ID) 비교를 추가한 알고리즘.
핵심: **같은 객체에 시간이 지나도 동일한 track_id를 부여**.

```
새 프레임 detection → "어떤 기존 트랙에 매칭되는가?"
```

이 매칭 과정이 아래 3단계로 이뤄진다.

---

### 3-1. Kalman Filter — 위치 예측

#### 왜 필요한가

프레임 t에서 트랙의 위치를 알고 있으면, t+1 프레임에서 "이 트랙이 어디쯤 있을까?"를 예측할 수 있다.
예측값이 없으면 detection과 기존 트랙을 매칭할 기준이 없다.

#### Kalman Filter 상태 벡터

DeepSORT에서 각 트랙은 8차원 상태 벡터로 표현된다:

```
상태 벡터 = [cx, cy, a, h, vx, vy, va, vh]

cx, cy : bbox 중심 좌표 (픽셀)
a      : aspect ratio (width / height)
h      : bbox 높이 (픽셀)
vx, vy : 중심 좌표의 속도 (픽셀/프레임)
va, vh : a, h 의 변화 속도
```

#### 예측-갱신 사이클

```
예측(Predict):  이전 상태 + 속도 → 다음 프레임 예상 위치 (공분산 행렬도 함께 확장)
갱신(Update):   실제 detection이 들어오면 → 예측값과 가중 평균으로 상태 보정
```

#### 우리 코드에서 어디에 쓰이나

`deep-sort-realtime` 라이브러리가 내부적으로 처리한다. 직접 Kalman 행렬을 짤 필요 없음.
우리가 받는 것: 트랙별 `(cx, cy, vx, vy)` — 이것이 TTC 계산의 입력.

---

### 3-2. Mahalanobis Distance Gate — 1차 필터링

#### 목적

Kalman Filter가 예측한 위치와 새로운 detection 위치의 거리를 계산한다.
거리가 너무 멀면 "이 detection은 이 트랙이 아닐 가능성이 높다"고 판단해서 후보에서 제거.

#### Mahalanobis Distance란

일반 유클리드 거리와 달리 **공분산(불확실성)을 고려한 거리**.

```
d² = (z - Hx)ᵀ S⁻¹ (z - Hx)

z  : 실제 detection 위치
Hx : Kalman 예측 위치 (측정 공간으로 투영)
S  : 예측 불확실성 공분산 행렬
```

직관: 트랙이 이동이 많아서 불확실할수록(S가 큼) 더 넓은 범위를 허용. 정지해 있으면 좁게.

#### 임계값

보통 χ² 분포 9.4877 (자유도 4, 유의수준 0.05) 사용.
이를 넘으면 "너무 멀다" → 해당 (트랙, detection) 쌍 제거.

#### 정리

| | 의미 |
|---|---|
| **입력** | 예측 위치 vs. 새 detection 위치 |
| **무엇을 거름** | 물리적으로 도달 불가능한 detection |
| **결과** | 가능성 있는 (트랙, detection) 쌍만 남김 |

---

### 3-3. Cosine Similarity Gate — 2차 필터링 (Re-ID)

#### 목적

Mahalanobis를 통과한 후보들 중에서 "같은 객체인가?"를 외형으로 재확인.

#### 원리

YOLO bbox 영역을 Re-ID CNN 모델(MobileNet, ResNet 계열)에 통과시켜 128차원 특징 벡터 추출.
기존 트랙이 저장해 둔 특징 벡터와 코사인 유사도 계산:

```
similarity = (a · b) / (‖a‖ × ‖b‖)   → -1 ~ 1 범위 (1 = 완전 동일)
```

#### 예시

- 프레임 t: 지게차 track_id=3이 화면 왼쪽에 있음.
- 프레임 t+1: 화면 오른쪽에 비슷한 크기의 detection이 등장.
- Mahalanobis: 거리가 멀어서 실패할 수도 있음. (갑자기 빠르게 이동한 경우 통과 가능)
- Cosine: 픽셀 외형이 같은 지게차 패턴이면 → 높은 유사도 → 같은 track_id 유지.

#### 임계값

보통 0.3 이하 (거리 기준; 유사도로는 0.7 이상)이면 같은 객체로 판단.
값은 환경(카메라 각도, 조명)에 맞게 튜닝 필요.

#### 정리

| | 의미 |
|---|---|
| **입력** | bbox 영역 픽셀 → Re-ID 특징 벡터 비교 |
| **무엇을 거름** | 외형이 다른 객체 (위치는 같아도 다른 사람) |
| **결과** | 외형 일치 쌍만 남김 |

---

### 3-4. Hungarian Algorithm — 최종 매칭

두 게이트를 통과한 (트랙, detection) 쌍들을 대상으로
**글로벌 최적 1:1 매칭**을 찾는다 (같은 detection이 두 트랙에 동시에 매칭되지 않도록).

```
비용 행렬 C[i][j] = 1 - cosine_similarity(트랙_i, detection_j)

→ Hungarian: 전체 비용 합을 최소화하는 매칭 선택
```

매칭되지 않은 detection: 새 트랙 생성 (track_id 신규 발급).
매칭되지 않은 트랙: 일정 프레임(max_age=30 등) 동안 유지 후 제거.

---

## 4. TTC 계산 (Time-to-Collision)

### TTC란

현재 속도와 방향을 유지할 때 두 객체가 충돌하기까지 남은 시간(초).

```
TTC → 0     : 지금 당장 충돌
TTC → ∞     : 같은 방향으로 이동 중 (충돌 없음)
TTC = 없음  : 서로 멀어지는 방향
```

### 기본 1D TTC (직선 접근)

```python
def ttc_1d(pos1, pos2, vel1, vel2):
    """두 객체의 상대 속도로 TTC 계산 (1차원)."""
    relative_vel = vel2 - vel1   # vel1 기준으로 vel2가 접근하는 속도
    relative_pos = pos2 - pos1   # vel1 기준 vel2의 위치

    # 접근 중인지 확인 (부호가 반대여야 접근)
    if relative_vel * relative_pos >= 0:
        return None  # 멀어지는 방향 → 충돌 없음

    return abs(relative_pos / relative_vel)  # 단위: 프레임
```

### 2D TTC (실제 사용)

```python
import math

def ttc_2d(cx1, cy1, vx1, vy1, cx2, vy2, vx2, cy2_val,
           collision_radius=80.0):
    """
    두 객체의 2D 위치와 속도로 TTC 계산.
    collision_radius: 이 거리(픽셀) 이하면 충돌로 간주.

    수식:
        상대 위치 벡터: p = (cx2-cx1, cy2-cy1)
        상대 속도 벡터: v = (vx2-vx1, vy2-vy1)

        |p + v*t|² = collision_radius²
        → |v|²t² + 2(p·v)t + |p|² - r² = 0
        → 이차방정식 풀기
    """
    dx = cx2 - cx1
    dy = cy2 - cy1
    dvx = vx2 - vx1
    dvy = vy2 - vy1

    dist = math.hypot(dx, dy)
    if dist <= collision_radius:
        return 0.0  # 이미 충돌 반경 내

    # 이차방정식 계수
    a = dvx**2 + dvy**2
    b = 2 * (dx * dvx + dy * dvy)
    c = dx**2 + dy**2 - collision_radius**2

    if a < 1e-6:
        return None  # 상대 속도 거의 없음 → 충돌 안 함

    discriminant = b**2 - 4 * a * c
    if discriminant < 0:
        return None  # 실근 없음 → 궤적이 교차하지 않음

    t1 = (-b - math.sqrt(discriminant)) / (2 * a)
    t2 = (-b + math.sqrt(discriminant)) / (2 * a)

    # 양의 시간 중 가장 작은 것 (가장 가까운 미래 충돌 시점)
    candidates = [t for t in [t1, t2] if t > 0]
    if not candidates:
        return None  # 이미 지나쳤거나 멀어지는 중

    return min(candidates)   # 단위: 프레임
```

### fps 변환

```python
FPS = 30   # 카메라 실제 fps

ttc_frames = ttc_2d(...)
if ttc_frames is not None:
    ttc_seconds = ttc_frames / FPS
```

---

## 5. Risk Score 계산

### TTC → Risk 매핑

```python
def ttc_to_risk(ttc_seconds: float | None,
                ttc_danger: float = 2.0,
                ttc_warning: float = 5.0) -> float:
    """
    TTC 값을 0~1 위험도로 변환.

    ttc_seconds=None : 충돌 궤적 아님 → risk 0.0
    ttc < ttc_danger : 2초 미만 → risk 1.0 (위험)
    ttc < ttc_warning: 5초 미만 → 선형 보간 0.6~1.0
    그 외             : risk 0.0 (안전)
    """
    if ttc_seconds is None:
        return 0.0
    if ttc_seconds < ttc_danger:
        return 1.0
    if ttc_seconds < ttc_warning:
        # 5초에서 2초로 줄어들수록 0.6 → 1.0 선형 증가
        ratio = (ttc_warning - ttc_seconds) / (ttc_warning - ttc_danger)
        return round(0.6 + 0.4 * ratio, 3)
    return 0.0
```

### 거리 기반 risk (TTC 보조)

TTC만 쓰면 속도가 0일 때 항상 risk=0 → 정지 상태 근접은 감지 못함.
거리 기반 risk를 병행해서 max로 합산:

```python
def proximity_risk(dist_px: float, danger_px: float = 100.0, warning_px: float = 300.0) -> float:
    if dist_px < danger_px:
        return 1.0
    if dist_px < warning_px:
        return round((warning_px - dist_px) / (warning_px - danger_px), 3)
    return 0.0

def combined_risk(ttc_seconds, dist_px):
    r_ttc = ttc_to_risk(ttc_seconds)
    r_proximity = proximity_risk(dist_px)
    return max(r_ttc, r_proximity)
```

### Hysteresis 임계값과의 연결

계산된 `combined_risk`가 현재 `server.py`의 Hysteresis 로직 입력이 된다:

```
risk ≥ 0.6 (ALERT_THRESHOLD_ON) → 에피소드 시작
risk < 0.3 (ALERT_THRESHOLD_OFF) → 에피소드 종료
```

---

## 6. 비선형 예측 (향후 고도화)

### 현재 (Phase 3): 선형 외삽

```
미래 위치 = 현재 위치 + velocity * frame_offset
```

구현이 간단하고 TTC 계산 공식도 이차방정식으로 닫힌 해.

### 한계

- 직선 이동 가정 → 커브 구간에서 예측 오차 큼.
- 갑작스러운 방향 전환(급브레이크, 회피) 반영 불가.

### 향후 고도화 옵션

| 방법 | 설명 | 난이도 |
|------|------|--------|
| 등속 원운동 | vx/vy 회전 반경 추정 | 보통 |
| 상수 가속도 | Kalman 상태에 ax, ay 추가 | 보통 |
| LSTM | 과거 N프레임 궤적 → 미래 예측 | 높음 |
| Social Force Model | 다른 객체와의 상호작용 고려 | 높음 |

Phase 3는 선형으로 시작하고, 실제 데이터 수집 후 오차 분석 → 고도화 결정.

---

## 7. Phase 3 구현 체크리스트

### 7-1. 의존성 (pyproject.toml 주석 해제)

```toml
# pyproject.toml [project] dependencies 에서 아래 주석 해제:
"ultralytics>=8.0",
"deep-sort-realtime>=1.3",
"opencv-python-headless>=4.8",
"numpy>=1.24",
```

> 주의: `torch` 는 별도 설치 (GPU 환경마다 휠 다름).
> Mac MPS: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`
> CUDA: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121`

### 7-2. 교체 지점

`services/inference/server.py` 의 아래 두 곳:

1. **`_build_dummy_detection_frame(frame_id)`** → 실제 추론 함수로 교체
2. **`rtsp_loop` 내 `_build_dummy_detection_frame(frame_count)` 호출부** → 실제 파이프라인 호출

```python
# Phase 3 교체 후 흐름 (의사 코드):

def run_inference_pipeline(frame_bgr, frame_id: int, tracker) -> DetectionFrame:
    # 1. YOLO 검출
    detections = detect_yolo(frame_bgr)       # → [{bbox, confidence, class_id}]

    # 2. DeepSORT 트래킹
    tracks = tracker.update_tracks(detections, frame=frame_bgr)
    # tracks[i].track_id, tracks[i].to_tlbr(), tracks[i].get_det_conf()

    # 3. 트랙별 속도 추정 (Kalman 상태에서 vx, vy 추출)
    track_states = extract_track_states(tracks)   # → [{track_id, cx, cy, vx, vy, ...}]

    # 4. 트랙 쌍마다 TTC + Risk 계산
    alerts = []
    for i, t1 in enumerate(track_states):
        for t2 in track_states[i+1:]:
            ttc = ttc_2d(t1.cx, t1.cy, t1.vx, t1.vy,
                         t2.cx, t2.cy, t2.vx, t2.vy)
            risk = combined_risk(ttc, dist(t1, t2))
            if risk > 0:
                alerts.append(CollisionAlert(
                    track_ids=(t1.track_id, t2.track_id),
                    risk=risk,
                    ttc_seconds=ttc / FPS if ttc else None,
                    ...
                ))

    return DetectionFrame(
        frame_id=frame_id,
        timestamp=int(time.time() * 1000),
        tracks=[to_track_schema(t) for t in track_states],
        alerts=alerts,
    )
```

### 7-3. 브랜치 / 커밋 전략

```
feat/phase3-yolo-deepsort
  ├── feat(inference): YOLO 검출 통합 + 검출 결과 스키마 연결
  ├── feat(inference): DeepSORT 트래커 초기화 + track_id 유지 확인
  ├── feat(inference): TTC 계산 + Risk Score 함수 추가
  └── feat(inference): 실제 DetectionFrame 생성으로 더미 교체
```

### 7-4. 검증 기준

| 항목 | 확인 방법 |
|------|-----------|
| track_id 지속성 | 동영상 재생하며 같은 사람에게 동일 ID 유지되는지 눈으로 확인 |
| TTC 합리성 | 두 객체가 빠르게 접근 시 TTC↓, 멀어질 때 TTC=None |
| Risk 임계값 | 에피소드 시작 로그가 실제 충돌 상황에서 발생하는지 |
| DB 저장 | `collision_events` 테이블에 episode_id, ring_buffer 정상 기록 |

---

## 8. 참고 자료

- DeepSORT 원 논문: Wojke et al., "Simple Online and Realtime Tracking with a Deep Association Metric" (2017)
- `deep-sort-realtime` 라이브러리: [GitHub levan92/deep_sort_realtime](https://github.com/levan92/deep_sort_realtime)
- Kalman Filter 시각화: [rlabbe/Kalman-and-Bayesian-Filters-in-Python](https://github.com/rlabbe/Kalman-and-Bayesian-Filters-in-Python)
- Hungarian Algorithm: `scipy.optimize.linear_sum_assignment` (deep-sort-realtime 내부 사용)
- 이 프로젝트 관련 ADR: `docs/adr/` (충돌 판정 기준 결정 시 추가 예정)
