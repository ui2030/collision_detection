# 20. DeepSORT 완전 정복 — 알고리즘 + 라이브러리 사용법

> **목적**: DeepSORT 원리부터 `deep-sort-realtime` 라이브러리 실전 사용까지
> **관련 파일**: `services/inference/server.py`, `docs/proposals/07-deepsort-ttc-design.md`

---

## 1. 먼저 알아야 할 개념들

### IoU (Intersection over Union) — 두 박스의 겹침 비율

```
두 bbox가 얼마나 겹치는지를 0~1로 표현하는 수치

        ┌────┐
        │    │
   ┌────┼──┐ │
   │    │겹│ │
   │    │침│ │
   └────┼──┘ │
        └────┘

IoU = 겹친 넓이 / (전체 합친 넓이)

       교집합 넓이
IoU = ─────────────────
       합집합 넓이

범위:
  0.0 = 전혀 안 겹침
  1.0 = 완전히 일치 (같은 박스)
  0.5 = YOLO 검출 기준 (이 이상이면 같은 객체로 봄)
```

```python
def iou(box1, box2):
    """
    box: [x1, y1, x2, y2]
    """
    # 교집합 좌표
    xi1 = max(box1[0], box2[0])
    yi1 = max(box1[1], box2[1])
    xi2 = min(box1[2], box2[2])
    yi2 = min(box1[3], box2[3])

    inter_area = max(0, xi2 - xi1) * max(0, yi2 - yi1)

    box1_area = (box1[2] - box1[0]) * (box1[3] - box1[1])
    box2_area = (box2[2] - box2[0]) * (box2[3] - box2[1])

    union_area = box1_area + box2_area - inter_area
    return inter_area / union_area
```

### NMS (Non-Maximum Suppression) — 겹치는 박스 제거

YOLO는 같은 객체에 여러 박스를 예측할 수 있음 → 가장 좋은 것 1개만 남기는 과정

```
YOLO 출력 (3개 박스, 같은 사람):
  박스A: confidence 0.95, [100,150,200,300]
  박스B: confidence 0.80, [105,148,205,302]  ← 박스A와 70% 겹침
  박스C: confidence 0.70, [102,149,202,299]  ← 박스A와 80% 겹침

NMS 과정:
  1. confidence 내림차순 정렬: A(0.95) → B(0.80) → C(0.70)
  2. A 선택 (최고점)
  3. B와 A의 IoU = 0.70 > 임계값 0.5 → B 제거
  4. C와 A의 IoU = 0.80 > 임계값 0.5 → C 제거
  5. 결과: A 하나만 남음

NMS 임계값 (iou=0.7):
  임계값 낮추면: 조금만 겹쳐도 제거 → 박스가 더 줄어듦
  임계값 높이면: 많이 겹쳐야만 제거 → 박스 더 많이 남음
```

### Re-ID CNN — 같은 객체임을 외형으로 확인

```
일반 CNN (YOLO 등): "이게 사람인가?" → 클래스 예측
Re-ID CNN:          "이 사람이 저 프레임에서 본 그 사람과 같은 사람인가?" → 동일성 예측
```

**작동 방식**:

```
프레임 t:                        프레임 t+1:
  사람 A bbox 잘라냄               사람 A' bbox 잘라냄 (같은 사람)
         ↓                                ↓
    Re-ID CNN 통과               Re-ID CNN 통과
         ↓                                ↓
  벡터 [0.1, 0.5, -0.3, ...]    벡터 [0.12, 0.49, -0.28, ...]
         ↑                                ↑
         비슷한 벡터! → 같은 사람

  다른 사람 B':
  벡터 [-0.8, 0.1, 0.7, ...]
         ↑
         다른 벡터 → 다른 사람
```

**왜 CNN으로 뽑은 벡터가 "같은 사람"을 표현하나?**

```
학습 방식: 같은 사람의 다른 각도 사진 쌍을 대량으로 학습
→ "동일 사람" → 비슷한 벡터 나오도록 학습
→ "다른 사람" → 다른 벡터 나오도록 학습

결과: 옷 색깔, 걷는 자세, 조명이 달라져도 같은 사람은 비슷한 벡터
      (사람 "지문" 같은 것)
```

---

## 2. SORT → DeepSORT 진화

### SORT (2016): 위치만으로 매칭

```
SORT = Kalman Filter + IoU 매칭 + Hungarian Algorithm

문제:
  ┌──┐         ┌──┐
  │ A│→→→→→→→→→│ A│  정상
  └──┘         └──┘

  ┌──┐  ┌──┐
  │ A│  │ B│  ← 두 사람이 교차
  └──┘  └──┘
    ↘  ↙
     교차
    ↙  ↘
  ┌──┐  ┌──┐
  │ B│  │ A│  ← SORT는 이걸 "A가 오른쪽 가고, B가 왼쪽 감"으로 봄
  └──┘  └──┘
       ↑ ID가 바뀜! A→B, B→A
```

### DeepSORT (2017): 위치 + 외형으로 매칭

```
DeepSORT = SORT + Re-ID 특징(외형) 매칭

교차 상황:
  교차 직전 A의 외형 벡터: [0.1, 0.5, ...]
  교차 후 왼쪽 사람의 외형 벡터: [0.11, 0.49, ...] ← A와 비슷!
  교차 후 오른쪽 사람의 외형 벡터: [-0.8, 0.2, ...] ← B의 벡터와 비슷!
  → ID 교환 없이 A는 A, B는 B 유지
```

---

## 3. 트랙 상태: Tentative → Confirmed → Deleted

### Tentative (잠정)란?

```
새로 등장한 detection은 진짜 객체인지 오검출인지 모름
→ 일단 "잠정 트랙(Tentative)"으로 만들어 관찰

YOLO 오검출 예시:
  프레임 100: 벽 그림자를 사람으로 잘못 검출 (confidence=0.6)
  프레임 101: 같은 위치에 아무것도 없음 (사라짐)
  → Tentative 상태에서 매칭 실패 → 삭제
  → DB에 저장 안 됨, 경보 안 울림

진짜 사람:
  프레임 100~103: 4번 연속 같은 위치에서 검출됨
  → n_init(=3)번 이상 연속 매칭 성공 → Confirmed
  → track_id 발급, 경보 판단 대상에 포함
```

### 3단계 생명주기

```
새 detection 등장
      │
      ▼
[Tentative]  ← "일단 지켜볼게"
  - track_id는 있지만 아직 신뢰 안 함
  - n_init 프레임 연속 매칭 성공 시 → Confirmed
  - 매칭 실패 시 → 즉시 Deleted
      │
      │ (n_init번 연속 성공)
      ▼
[Confirmed]  ← "진짜 객체야"
  - 경보 판단, DB 저장 대상에 포함
  - max_age 프레임 동안 매칭 없으면 → Deleted
      │
      │ (max_age 프레임 동안 매칭 없음)
      ▼
[Deleted]    ← 사라진 객체
```

---

## 4. 매칭 파이프라인 (프레임마다 실행)

```
새 프레임 → YOLO 검출 → [detection 목록]
                                │
        [기존 트랙 목록]        │
               │                │
               ▼                ▼
         Step 1: Kalman Predict
         (모든 기존 트랙 다음 위치 예측)
               │
               ▼
         Step 2: Mahalanobis Gate (1차 필터)
         "위치상 불가능한 쌍 제거"
               │
               ▼
         Step 3: Cosine Distance Gate (2차 필터)
         "외형이 맞지 않는 쌍 제거"
               │
               ▼
         Step 4: Hungarian Algorithm
         "남은 쌍 중 최적 1:1 매칭"
               │
       ┌───────┼───────┐
       ▼       ▼       ▼
   매칭 성공  매칭 실패 트랙  매칭 안 된 detection
   Kalman     miss count +1   새 Tentative 트랙 생성
   Update     → max_age 초과시 Deleted
```

---

## 5. Mahalanobis Distance Gate (1차 필터) — 위치 기반

### "후보에서 제거"가 무슨 뜻인가?

```
매 프레임:
  기존 트랙 3개: A(지게차), B(사람1), C(사람2)
  새 detection 4개: ①②③④

모든 가능한 쌍: A-①, A-②, A-③, A-④, B-①, B-②, ... (12쌍)

Mahalanobis Gate:
  A와 ① 거리 = 3.2  < 9.49 → 통과 (가능한 쌍)
  A와 ② 거리 = 12.5 > 9.49 → 제거 (너무 멀어서 물리적으로 불가능)
  A와 ③ 거리 = 8.1  < 9.49 → 통과
  ...

→ 제거 후 남은 쌍만 다음 단계로
```

### Mahalanobis 거리란?

**유클리드 거리의 한계**:

```
유클리드 거리: √((cx₁-cx₂)² + (cy₁-cy₂)²)

문제: 모든 방향을 동등하게 취급
  → x방향으로 100픽셀 오차가 있는 트랙
  → y방향으로 10픽셀 오차가 있는 트랙
  → 유클리드 거리는 이 차이를 무시

Mahalanobis 거리: 불확실성을 고려한 거리
  → x방향 오차가 크면: x방향 거리를 "그렇게 먼 게 아냐" (덜 페널티)
  → y방향 오차가 작으면: y방향 거리를 "이건 좀 이상해" (더 페널티)
```

**수식**:

```
d²(트랙i, detection j) = (dj - ŷi)ᵀ × Si⁻¹ × (dj - ŷi)

dj  : detection j의 위치 [cx, cy, a, h]
ŷi  : 트랙 i의 칼만 예측 위치 (측정 공간, 4차원)
Si  : 혁신 공분산 (= H × P⁻ × Hᵀ + R)

Si⁻¹: Si의 역행렬 → "Si로 정규화" = 불확실성으로 거리 나누기

비유:
  Si가 크다 (불확실) → Si⁻¹가 작다 → d²이 작아짐 → 더 넓은 범위 허용
  Si가 작다 (확실)   → Si⁻¹가 크다 → d²이 커짐  → 좁은 범위만 허용
```

**혁신 공분산 S란?**

```
혁신(Innovation): 예측과 관측의 차이 y = z - Hx

혁신 공분산 S: "혁신 y가 어떤 범위 안에서 흔들리는가"

S = H × P⁻ × Hᵀ + R
    ↑                  ↑
    예측 불확실성      관측 불확실성
    (8D → 4D 변환)

= "예측이 불확실하거나 YOLO가 부정확하면 S가 커짐"
= "Mahalanobis 거리 임계값이 이 S를 기준으로 계산됨"

"Innovation" 번역 문제:
  영어 "Innovation" = 예측과 관측의 차이(잔차)를 뜻하는 신호처리 용어
  "혁신"은 직역 — 한국 교재에서도 그냥 "혁신"이라 쓰는 경우 많음
  "예측 잔차(Prediction Residual)"가 더 직관적
```

**임계값 9.4877 어디서 나오나?**

```
Mahalanobis 거리²는 자유도 4(= cx, cy, a, h)인 χ²(카이제곱) 분포를 따름
χ² 분포에서 p=0.05(5% 유의수준)의 임계값 = 9.4877

의미: "이 거리 이상이면 같은 분포에서 나올 확률이 5% 미만 → 너무 이상함 → 제거"
```

```python
import numpy as np


def mahalanobis_gate(mean, covariance, measurements, threshold=9.4877):
    """
    트랙 1개에 대해 여러 detection의 Mahalanobis 거리² 계산.

    mean         : 칼만 예측 위치 [cx, cy, a, h]  — shape (4,)
    covariance   : 혁신 공분산 S = H×P⁻×Hᵀ + R   — shape (4,4)
    measurements : detection 위치들               — shape (N, 4)
    threshold    : χ² 임계값 (자유도4, p=0.05)
    """
    diff = measurements - mean               # 각 detection과 예측의 차이, shape (N,4)
    inv_cov = np.linalg.inv(covariance)      # S의 역행렬

    # d² = diff @ S⁻¹ @ diffᵀ 의 각 행
    # 수식: (dj - ŷ)ᵀ × S⁻¹ × (dj - ŷ)
    distances_sq = np.sum(diff @ inv_cov * diff, axis=1)  # shape (N,)

    valid = distances_sq < threshold         # 임계값 이하 = Gate 통과
    return valid, distances_sq
```

---

## 6. Cosine Distance Gate (2차 필터) — 외형 기반

### 코사인 유사도 / 거리란?

**벡터 방향의 유사성을 0~1로 표현**

```
코사인 유사도는 삼각함수 코사인에서 나옴:

두 벡터 a, b가 있을 때:
  cos(θ) = (a · b) / (‖a‖ × ‖b‖)

θ = 0° (같은 방향): cos(0) = 1.0  → 같음
θ = 90° (직각):     cos(90) = 0.0 → 관련 없음
θ = 180° (반대):    cos(180) = -1.0 → 완전 반대
```

**그림으로 이해**:

```
         벡터 a (사람A 특징)
         ↗
    θ=10°  ← 거의 같은 방향 = 같은 사람
         ↗
      ──────────────→ 벡터 b (사람A 다른 프레임)

         벡터 a (사람A)
         ↗
    θ=85° ← 거의 직각 = 다른 사람
    ↑
    벡터 c (사람B)

코사인 거리 = 1 - cos(θ) (거리라서 작을수록 유사)
  θ=10° → cos=0.985 → 거리=0.015 (매우 유사)
  θ=85° → cos=0.087 → 거리=0.913 (매우 다름)
```

**왜 Re-ID에 코사인 거리를 쓰나?**

```
Re-ID 벡터는 L2 정규화(크기=1)가 된 단위 벡터
  → 모든 벡터의 길이가 1 = 단위 구(hypersphere) 위에 있음
  → 위치(크기) 차이가 없으니 방향 차이만 비교
  → 코사인 = 방향 비교에 최적

유클리드 거리: 단위 구 위에서는 코사인 거리와 수학적으로 동치
  (크기가 모두 1이면 두 공식의 랭킹이 항상 같음)
  → 어느 것을 써도 되지만 코사인이 "같은 방향 = 같은 사람" 의미가 더 직관적
```

### 임계값과 트랙 히스토리

```python
MAX_COSINE_DISTANCE = 0.3   # 기본값
# 0.3 이하 = "충분히 같은 외형" → 통과
# 0.3 초과 = "다른 객체일 가능성 큼" → 이 쌍 제거

# 트랙별 특징 히스토리:
# 각 트랙은 최근 N번 매칭된 Re-ID 벡터를 저장
# 새 detection과 히스토리 전체의 최솟값을 거리로 사용

def min_feature_distance(track_features, query_feat):
    """히스토리 중 가장 유사한 것과의 거리."""
    from scipy.spatial.distance import cosine
    return min(cosine(f, query_feat) for f in track_features)
```

---

## 7. Hungarian Algorithm (헝가리안 알고리즘) — 최적 1:1 매칭

### 문제 상황

```
트랙 3개: A(지게차), B(사람1), C(사람2)
detection 4개: ①②③④

가능한 매칭 중 어떤 것이 "전체적으로 가장 좋은가?"

나쁜 예:
  A-①(코사인거리 0.1), B-③(0.3), C-④(0.2) → 합계 0.6

좋은 예:
  A-②(코사인거리 0.05), B-①(0.15), C-④(0.1) → 합계 0.3 ← 최소

헝가리안 알고리즘 = 전체 합계를 최소화하는 1:1 매칭을 효율적으로 찾음
```

### 구체적 과정

```python
from scipy.optimize import linear_sum_assignment
import numpy as np

# 비용 행렬 만들기 (행=트랙, 열=detection)
n_tracks, n_dets = 3, 4
cost = np.array([
    # det① det② det③ det④
    [0.1,  0.05, 0.9,  0.8],   # 트랙 A
    [0.15, 0.9,  0.3,  0.85],  # 트랙 B
    [0.85, 0.8,  0.85, 0.1],   # 트랙 C
])

# Gate 통과 못 한 쌍은 큰 값으로 막기 (사실상 제거)
# 예: A와 ③이 Mahalanobis Gate 실패 → cost[0][2] = 1e5

row_idx, col_idx = linear_sum_assignment(cost)
# → row_idx = [0, 1, 2], col_idx = [1, 0, 3]
# = A-②(0.05), B-①(0.15), C-④(0.1) — 합계 0.3으로 최소

for r, c in zip(row_idx, col_idx):
    if cost[r, c] < 0.3:   # 최종 거리 임계값도 확인
        print(f"트랙 {r} ↔ detection {c} 매칭")
    else:
        print(f"트랙 {r} 매칭 실패")
```

**"Gate 1, 2 통과한 쌍만 유효"의 의미**:

```
비용 행렬의 모든 칸을 다 쓰는 게 아니라:
  - Mahalanobis Gate 실패 → cost = 1e5 (엄청 큰 값 → 사실상 매칭 안 됨)
  - Cosine Gate 실패     → cost = 1e5

→ 헝가리안은 이 큰 값들을 피해서 실제로 유효한 쌍만 선택
```

### 시간복잡도 O(N³) — 문제 있나?

```
N=10 트랙/detection: 1,000번 연산 → 수 ms
N=50:                125,000번  → 수십 ms
N=100:               1,000,000번 → 수백 ms → 30fps에서 부담

개선 방법:
1. Gate로 미리 제거 (사실 이게 핵심 — Gate 없으면 N³가 다 적용)
   Gate 후 유효 쌍이 N의 10%라면 사실상 O(0.1N)²
2. 트랙 수가 많아지면 카메라별 영역 분할 (클러스터링)
3. 실제 현장: 카메라 당 동시 객체 30개 이하 → N<30이면 문제없음
```

---

## 8. deep-sort-realtime 라이브러리 완전 가이드

### 설치

```bash
pip install deep-sort-realtime
```

### DeepSort 클래스 파라미터

```python
from deep_sort_realtime.deepsort_tracker import DeepSort

tracker = DeepSort(
    max_age=30,
    # Confirmed 트랙이 매칭 없이 살아있을 수 있는 최대 프레임 수.
    # 기본 30.
    #
    # "30fps면 약 1초 동안 사라져도 유지" 설명:
    #   30fps = 초당 30프레임 → 30프레임 = 1초
    #   max_age=30 → 1초 동안 매칭 없어도 트랙 유지
    #   사람이 기둥 뒤에 1초 이하로 숨었다가 나오면 같은 ID 유지
    #
    # 낮추면(예:10): 0.33초만 사라져도 삭제 → ID 자주 바뀜
    # 높이면(예:90): 3초까지 기다림 → 사라진 트랙이 오래 남음

    n_init=3,
    # Tentative → Confirmed 되려면 연속으로 매칭되어야 하는 프레임 수.
    #
    # "n_init과 등록 속도의 관계":
    #   n_init=3: 3프레임(0.1초) 연속 검출되면 Confirmed
    #             → 오검출(1~2프레임만 나타나는 것)은 Confirmed 안 됨
    #   n_init=1: 1프레임만 검출되면 즉시 Confirmed → 오검출도 트랙이 됨
    #   n_init=5: 5프레임 연속 필요 → 실제 객체도 0.17초 뒤에나 등록
    #
    # 오검출이 많으면 높이기 / 빠른 등록 필요하면 낮추기

    nms_max_overlap=1.0,
    # DeepSort 내부 NMS 임계값.
    # YOLO가 이미 NMS 처리함 → 중복 제거 불필요 → 1.0 (비활성화).
    # YOLO 없이 raw detection 쓰면 0.5~0.7로 조정.

    max_cosine_distance=0.3,
    # Re-ID 코사인 거리 임계값. 이 값 초과 = 다른 객체로 판단.
    # 낮추면: 매칭 엄격 (ID 자주 바뀜) / 높이면: 느슨 (다른 사람도 같은 ID)

    nn_budget=None,
    # 트랙별 Re-ID 특징 히스토리 최대 개수. None=무제한.
    # 메모리 제한 있으면 100~200.

    embedder="mobilenet",
    # Re-ID 특징 추출 모델.
    #
    # "mobilenet vs torchreid 차이":
    #   mobilenet (기본):
    #     - MobileNet 기반 경량 모델
    #     - 추론 속도: 매우 빠름 (CPU에서도 실시간)
    #     - 정확도: 보통
    #     - torch 설치 불필요
    #
    #   torchreid:
    #     - OSNet, ResNet 등 강력한 Re-ID 전용 모델
    #     - 추론 속도: 느림 (GPU 권장)
    #     - 정확도: mobilenet보다 높음 (ID switch↓)
    #     - torch + torchreid 설치 필요
    #     - embedder_model_name으로 구체적 모델 선택
    #
    #   권장: 빠른 PoC → mobilenet, 실제 운영 → torchreid + GPU

    half=True,
    # FP16 반정밀도(Half Precision).
    #
    # 기본 float32: 숫자 1개를 32비트(4바이트)로 저장
    # FP16 half:    숫자 1개를 16비트(2바이트)로 저장
    #
    # → 메모리 절반, GPU 연산 ~2배 빠름
    # → 정확도 미세하게 감소 (대부분 무시 가능)
    # → CPU에서는 효과 없음 (CPU는 FP16 가속 없음)
    # → GPU 있을 때만 True 의미있음

    bgr=True,
    # 입력 이미지 채널 순서.
    # OpenCV: BGR(파란색-녹색-빨간색 순서) → True
    # PIL/torchvision: RGB → False
    # (색을 거꾸로 읽으면 Re-ID 성능 매우 나빠짐)

    embedder_gpu=True,
    # Re-ID 모델을 GPU에서 실행.
    # GPU 없으면 자동으로 CPU 폴백.

    embedder_model_name=None,
    # torchreid 사용 시 모델명.
    # 예: "osnet_x0_25"(경량), "resnet50", "densenet121"
    # None이면 기본 모델 사용.

    embedder_wts=None,
    # 커스텀 Re-ID 가중치 경로. None=공개 사전학습 가중치.
    # 공장 데이터로 Re-ID 파인튜닝하면 여기에 경로 입력.
)
```

### update_tracks() 파라미터

```python
tracks = tracker.update_tracks(
    raw_detections,
    # detection 목록. 아래 3가지 형식 중 선택:
    #
    # 형식 A (xyxy):
    #   ([x1, y1, x2, y2], confidence, class_id)
    #   예: ([100, 150, 200, 300], 0.92, 0)
    #
    # 형식 B (xywh):
    #   ([x, y, w, h], confidence, class_id)
    #   — 자동으로 xyxy로 변환됨
    #
    # 형식 C (특징 직접 제공):
    #   ([x1, y1, x2, y2], confidence, class_id, feature_vector)
    #   — embedder=None일 때 사용

    frame=frame_bgr,
    # 현재 프레임 이미지 (numpy array, BGR).
    # embedder가 bbox 영역 잘라서 Re-ID 특징 추출.
    # embedder=None이면 frame=None 가능.
)
```

### Track 객체 속성 전체

```python
for track in tracks:
    # ── 상태 확인 ──────────────────────────────────────────────────
    track.track_id           # int: 고유 ID (1, 2, 3, ...)
    track.is_confirmed()     # bool: Confirmed 상태인지
    track.is_tentative()     # bool: Tentative 상태인지
    track.is_deleted()       # bool: 삭제 여부 (보통 이미 필터링됨)
    track.age                # int: 생성 후 총 프레임 수
    track.time_since_update  # int: 마지막 매칭 후 경과 프레임
    track.hits               # int: 지금까지 총 매칭 성공 횟수

    # ── bbox 좌표 ───────────────────────────────────────────────────
    track.to_tlbr()   # [x1, y1, x2, y2] top-left, bottom-right
    track.to_ltrb()   # [x1, y1, x2, y2] 동일 (alias)
    track.to_tlwh()   # [x1, y1, w, h]   top-left, width, height
    track.to_ltwh()   # [x1, y1, w, h]   동일 (alias)

    # ── 검출 정보 ───────────────────────────────────────────────────
    track.get_det_conf()   # float | None: 최근 매칭 detection confidence
    track.get_det_class()  # int | None: 최근 매칭 detection class_id
    track.get_feature()    # np.ndarray | None: 최근 Re-ID 특징벡터

    # ── Kalman 상태 ─────────────────────────────────────────────────
    track.mean         # np.ndarray (8,): [cx,cy,a,h,vx,vy,va,vh]
    track.covariance   # np.ndarray (8,8): 불확실성 공분산

    # 속도 추출 (vx, vy)
    vx, vy = track.mean[4], track.mean[5]

    # 중심 좌표
    x1, y1, x2, y2 = track.to_tlbr()
    cx = (x1 + x2) / 2
    cy = (y1 + y2) / 2
```

---

## 9. FP16 (반정밀도)이란? GPU Docker 설정은?

### FP16 개념

```
float32 (기본): 1개 숫자를 32비트로 표현
  → 소수점 이하 약 7자리까지 정확
  → 예: 3.14159265

float16 (half precision): 1개 숫자를 16비트로 표현
  → 소수점 이하 약 3자리까지 정확
  → 예: 3.141

GPU 효과:
  - 메모리 사용량 절반
  - NVIDIA Tensor Core(Volta 이상): FP16 연산이 FP32보다 ~2배 빠름
  - 딥러닝 추론에서 0.1% 이하 정확도 차이 (무시 가능)
```

### 현재 Dockerfile 상태

```dockerfile
# 현재 (CPU 전용):
FROM python:3.11-slim
# → GPU 없음, half=True 효과 없음
```

### GPU 전환 방법 (Dockerfile 주석에 이미 명시됨)

```dockerfile
# Phase 3에서 GPU 쓸 때:
FROM nvidia/cuda:12.1-cudnn8-runtime-ubuntu22.04
RUN apt-get install -y python3.11 python3-pip ...
# → torch가 자동으로 CUDA 인식 → GPU 사용
```

```yaml
# docker-compose.yml에 추가 필요:
services:
  inference:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
```

---

## 10. 완전한 사용 예시

```python
import cv2
from deep_sort_realtime.deepsort_tracker import DeepSort
from ultralytics import YOLO

# 초기화
yolo = YOLO("yolo11n.pt")
tracker = DeepSort(
    max_age=30,
    n_init=3,
    max_cosine_distance=0.3,
    embedder="mobilenet",
    bgr=True,
)

cap = cv2.VideoCapture("video.mp4")

while True:
    ret, frame = cap.read()
    if not ret:
        break

    # 1. YOLO 검출
    results = yolo(frame, verbose=False)[0]
    detections = []
    for box in results.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        conf = float(box.conf[0])
        cls  = int(box.cls[0])
        if conf > 0.5:
            detections.append(([x1, y1, x2, y2], conf, cls))

    # 2. DeepSORT 트래킹 (내부적으로 Mahalanobis → Cosine → Hungarian)
    tracks = tracker.update_tracks(detections, frame=frame)

    # 3. 결과 처리
    for track in tracks:
        if not track.is_confirmed():
            continue   # Tentative는 무시

        tid = track.track_id
        x1, y1, x2, y2 = [int(v) for v in track.to_tlbr()]
        vx = track.mean[4]   # 칼만 추정 x속도 (픽셀/프레임)
        vy = track.mean[5]   # 칼만 추정 y속도

        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(frame, f"ID:{tid} vx:{vx:.1f}",
                    (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

    cv2.imshow("Tracking", frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
```

---

## 11. 면접 Q&A

**Q1. SORT와 DeepSORT의 차이는?**

> SORT: 칼만 필터 + IoU 위치 기반 매칭.
> DeepSORT: 여기에 Re-ID 모델의 외형 특징(코사인 거리)을 추가.
> 교차/가려짐 상황에서 DeepSORT가 track_id 안정성이 훨씬 높다.

**Q2. 2단계 매칭(Mahalanobis → Cosine)인 이유는?**

> 1단계 Mahalanobis: 위치 계산만 → 빠름, 물리적으로 불가능한 쌍 제거.
> 2단계 Cosine: Re-ID 모델 실행 → 느림, 정확.
> 빠른 것으로 먼저 걸러서 느린 것의 계산량을 줄임.
> 둘 다 안 쓰면 비용행렬 크기가 최대 → O(N³) 그대로.

**Q3. IoU란?**

> 두 bbox의 교집합 넓이 / 합집합 넓이. 0~1 범위.
> 1이면 완전히 일치, 0이면 전혀 안 겹침.
> NMS(중복 제거), mAP(정확도 평가), SORT 매칭에 사용.

**Q4. n_init=1과 n_init=5의 트레이드오프는?**

> n_init=1: 1프레임 검출 즉시 Confirmed → 오검출도 트랙 됨 → 잡음↑
> n_init=5: 5프레임 연속 검출 필요 → 오검출 필터 좋음 → 실제 객체 등록 지연 5프레임

**Q5. max_age=30은 왜 30fps에서 약 1초인가?**

> 30fps = 초당 30프레임. max_age=30프레임 = 30/30 = 1초.
> 즉, 1초 동안 매칭 없어도 트랙을 유지한다는 의미.

**Q6. ID switch 줄이는 방법은?**

> 1. max_cosine_distance 낮추기 (외형 매칭 엄격하게)
> 2. max_age 높이기 (가려진 후에도 더 오래 기다림)
> 3. embedder를 mobilenet → torchreid로 교체 (정확도↑)
> 4. n_init 낮추기 (교차 순간 Tentative로 처리되지 않도록 빠른 등록)

---

## 12. 암기 요약

```
DeepSORT = SORT + Re-ID (외형)
SORT     = Kalman + IoU 매칭 + Hungarian

트랙 상태:
  Tentative → Confirmed (n_init번 연속) → Deleted (max_age 초과)

매칭 4단계:
  1. Kalman Predict   : 모든 트랙 위치 예측
  2. Mahalanobis Gate : 위치 불가능한 쌍 제거 (χ²=9.49)
  3. Cosine Gate      : 외형 다른 쌍 제거 (기본 0.3)
  4. Hungarian        : 최적 1:1 매칭 (O(N³))

핵심 파라미터:
  max_age    : 매칭 없이 생존 프레임 (fps×초 = 프레임 수)
  n_init     : Confirmed 되는 데 필요한 연속 매칭
  max_cosine_distance : Re-ID 유사도 임계값
  embedder   : "mobilenet"(빠름) / "torchreid"(정확)
  half=True  : GPU FP16 가속 (CPU에서는 무의미)

Track 속도 추출: track.mean[4], track.mean[5] → vx, vy
Track bbox:      track.to_tlbr() → [x1, y1, x2, y2]

IoU = 교집합/합집합 (0~1)
코사인 거리 = 1 - cos(θ) (방향 차이, 0에 가까울수록 같은 객체)
```

---

## 13. 셀프 테스트

- [ ] SORT와 DeepSORT 차이를 30초에 설명
- [ ] Tentative 상태가 필요한 이유
- [ ] Mahalanobis 거리가 유클리드보다 나은 점
- [ ] "Gate 통과한 쌍만 유효"의 의미를 비용 행렬로 설명
- [ ] n_init=5로 올리면 어떤 트레이드오프?
- [ ] max_age=60이면 30fps 카메라에서 몇 초 유지?
- [ ] mobilenet vs torchreid 선택 기준
- [ ] FP16이 CPU에서 효과 없는 이유
- [ ] 코사인 거리 0.05 vs 0.8 — 어느 것이 같은 객체인가?
- [ ] O(N³) 개선 방법
