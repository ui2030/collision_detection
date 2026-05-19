# 25. 궤적 예측 — 선형 vs 비선형, 그리고 학습 없이 가능한 곳

> **목적**: TTC 예측을 위한 궤적(trajectory) 예측 알고리즘 정리.
> **배경**: 현재 `services/inference/extrapolation.py` 는 상수속도(CV) 직선 외삽.
> 회전·가속 시나리오에서 빗나가서 비선형 모델로 확장 검토 중.
> **선행 학습**: [19-kalman-filter.md](19-kalman-filter.md) (Kalman 기초),
> [22-ttc-risk-scoring.md](22-ttc-risk-scoring.md) (TTC 계산 다운스트림)

---

## 0. 한눈에 보기

| 질문 | 답 |
|------|---|
| 비선형은 무조건 학습 필요? | **❌ 아님**. Model-based 비선형 (CTRV/EKF/IMM) 은 학습 0. |
| 비선형은 느려서 실시간 불가? | **❌ 아님**. Kalman 계열은 객체당 µs. 큰 NN 만 무거움. |
| 데이터 없으면 못 함? | **❌ 아님**. 그 객체 자신의 최근 N프레임만 있으면 됨. |
| 그럼 LSTM 은 왜 있음? | 긴 horizon (≥3초) + 다객체 상호작용 + 의도 학습이 필요할 때. |
| 산업 현장의 표준은? | **선형 baseline + IMM 또는 EKF 결합**. 데이터 있으면 LSTM 보강. |

---

## 1. 왜 직선 외삽으로는 부족한가

현재 외삽 수식 ([extrapolation.py:84-86](../../services/inference/extrapolation.py#L84)):

```
future_x = cx + vx * frame_offset
future_y = cy + vy * frame_offset
```

이건 **CV(Constant Velocity) 모델** — "현재 속도가 영원히 유지된다" 라는 가정.

문제 시나리오:

```
시나리오 A: 직진 → 좌회전 중
  현재 heading: 동쪽(0°)
  실제 다음: 0° → 30° → 60° → 90°
  CV 예측: 0° 로 직진 → 2초 후 실제 위치와 수 m 빗나감

시나리오 B: 감속 중
  현재 속도: 5 m/s
  실제 다음: 5 → 3 → 1 → 0
  CV 예측: 5 m/s 유지 → 정지지점 한참 지나쳐서 예측

시나리오 C: 가속 중
  현재 속도: 1 m/s
  실제 다음: 1 → 3 → 5
  CV 예측: 1 m/s 유지 → 실제보다 한참 뒤에 예측
```

비선형 모델이 풀려는 건 정확히 이 세 케이스다.

---

## 2. 비선형의 두 갈래 — 자주 혼동하는 부분

**가장 중요한 오해 정리**: "비선형 = 딥러닝/학습" 이 아니다.

| 분류 | 원리 | 학습 데이터 | 그 객체 trajectory 만으로? |
|------|------|------------|--------------------------|
| **Model-based 비선형** | 수식·운동방정식 (가속, 회전 등) | **0** | **✅** |
| **Data-driven 비선형** | 데이터 통계 학습 | 수천~수만 trajectory | ❌ (외부 데이터셋 필요) |

### Model-based 비선형 예시

- CA (Constant Acceleration) — `x = x₀ + v·t + ½a·t²`
- CTRV (Constant Turn Rate & Velocity) — 회전하는 객체용
- EKF / UKF (Extended/Unscented Kalman Filter) — 위 모델을 노이즈와 함께 추정
- IMM (Interacting Multiple Models) — 위 모델들을 가중평균
- Polynomial fit — 최근 N프레임에 2~3차 다항식 fitting
- Social Force Model — 사람-장애물 간 가상의 힘 시뮬레이션
- Gaussian Process Regression — 통계적이지만 학습데이터 적게도 가능

### Data-driven 비선형 예시

- LSTM, GRU
- Social-LSTM, Social-GAN
- Trajectron++, AgentFormer, MTR, QCNet (Transformer 계열)
- Neural ODE

> **핵심**: "그 객체의 최근 trajectory 만 보고 좌회전 예측" 은 model-based 의 영역이다. 학습 0. 데이터 수집 0.

---

## 3. 왜 산업 현장에선 선형이 베이스라인인가

학계는 비선형 (특히 딥러닝) 논문이 압도적인데도 프로덕션은 선형이 베이스라인으로 살아남는 데에는 이유가 있다.

| 항목 | 선형 (CV/CA) | 비선형 NN (LSTM 등) |
|------|--------------|-------------------|
| 1프레임 추론 비용 | µs 단위 | ms ~ 수십 ms |
| 짧은 horizon (≤1초) 정확도 | 거의 동급 | 약간 우위 |
| 긴 horizon (≥3초) 정확도 | 빠르게 발산 | 우위 (의도 학습) |
| 학습 데이터 | 0 | 수십만 trajectory |
| 디버깅 / 해명 | 수식으로 설명 | "왜?" 답 어려움 |
| 도메인 이전 | 그대로 작동 | 카메라/조명 바뀌면 재학습 |
| 안전인증 | 통과 쉬움 | 통과 어려움 |

핵심 이유 3개:

1. **TTC horizon 이 짧다 (0.5~2초)** — 이 안에서는 가속도가 거의 일정 → 선형도 평균오차 작음.
2. **데이터가 없으면 NN 학습 불가** — 라벨링 비용이 모델 자체보다 큼.
3. **실시간성** — 30fps × 다중카메라 × 다중객체 환경에서 객체당 ms 추론은 누적되면 무거움.

> 결론: "비선형이 안 쓰여서가 아니라, **선형의 ROI 가 너무 좋다**". 산업 표준은 *선형을 베이스라인으로 깔고, 위험 객체나 긴 horizon 만 비선형 보강*.

---

## 4. 알고리즘 카탈로그 (실전 채택률 순)

### Tier 1 — 데이터 없이 즉시 적용 (model-based)

| 모델 | 핵심 가정 | 적합한 시나리오 |
|------|---------|---------------|
| CV (Constant Velocity) | 속도 일정 | 직진 + 정속 |
| CA (Constant Acceleration) | 가속도 일정 | 가속/감속 직진 |
| CTRV (Constant Turn Rate & Velocity) | 각속도 일정 | 코너링, 회전 |
| CTRA | 각속도 + 가속도 동시 일정 | 가속하며 회전 |
| Polynomial fit (2~3차) | trajectory 가 매끄러운 곡선 | 짧은 horizon |

### Tier 2 — 노이즈 강건 (model-based + filtering)

| 모델 | 특징 |
|------|------|
| EKF (Extended Kalman Filter) | 비선형 모델 + Kalman 노이즈 처리. Jacobian 필요. |
| UKF (Unscented Kalman Filter) | Jacobian 없이 sigma points 로 비선형 처리. EKF 보다 정확. |
| **IMM (Interacting Multiple Models)** | **CV+CA+CTRV 동시 굴리고 베이지안 가중평균. 산업 표준.** |
| Particle Filter | 다중 가설 추적. 무거움. |

### Tier 3 — 적은 데이터로 가능

| 모델 | 특징 |
|------|------|
| Gaussian Process Regression | 불확실성 자연스러움. O(N³) — 느림. |
| Social Force Model | 사람-사람, 사람-장애물 상호작용. 물리 기반. |

### Tier 4 — 데이터 풍부할 때 (data-driven)

| 모델 | 특징 |
|------|------|
| Social-LSTM / Social-GAN | 사람 보행 trajectory 고전 |
| Trajectron++ | 이종 객체 (사람+차량) 처리. open-source. |
| AgentFormer / MTR / QCNet | nuScenes·Waymo SOTA. 학습 비용 큼. |
| Neural ODE | 연속시간 ODE 를 NN 으로 학습. 해석성 절충. |

---

## 5. CTRV 깊게 — 학습 없이 회전 예측

### 5.1 상태 변수

```
x, y  : 현재 위치
v     : 속력 (스칼라, m/s 또는 px/frame)
θ     : heading (진행 방향 각도, radian)
ω     : 각속도 (얼마나 빨리 회전 중인가, rad/s)
```

이 5개만 추적. 모두 **최근 몇 프레임에서 즉석 계산** 가능.

### 5.2 매 프레임 갱신

```python
v  = sqrt(vx**2 + vy**2)         # BoT-SORT Kalman 출력에서
θ  = atan2(vy, vx)               # 현재 진행 방향
ω  = (θ_now - θ_prev) / dt       # 두 프레임 차이 — 또는 이동평균으로 부드럽게
```

### 5.3 미래 위치 예측

회전 중 (ω ≠ 0):

```
x(t) = x + (v/ω) · ( sin(θ + ω·t) - sin(θ) )
y(t) = y + (v/ω) · ( cos(θ) - cos(θ + ω·t) )
θ(t) = θ + ω·t
```

직진 중 (ω ≈ 0, 0으로 나누기 방지):

```
x(t) = x + v · cos(θ) · t
y(t) = y + v · sin(θ) · t
```

> 수식 유도: 회전운동의 변위 적분. 자율주행 교과서마다 똑같이 등장.

### 5.4 좌회전 시나리오 비교 (감각용 숫자)

지게차가 30fps 로 좌회전 중. 최근 8프레임 (0.27초) 동안 heading 10° → 50° (+40°). ω ≈ +148°/s ≈ +2.58 rad/s. 속력 v = 3 m/s.

2초 후 예측:

| 모델 | 2초 뒤 예측 | 실제 (좌회전 계속) | 오차 |
|------|-----------|------------------|------|
| CV (직선) | heading 50° 로 6m 직진 | 90° 방향으로 코너 돌고 있음 | 수 m |
| **CTRV** | (v/ω)·sin/cos 적분 → 곡선 | 거의 일치 | 작음 |

CTRV 는 ω 하나 더 가지고 있을 뿐인데 코너 예측이 가능해진다.

### 5.5 노이즈 문제 — 그래서 EKF 가 필요

θ, ω 를 단순 finite difference 로 뽑으면 BoT-SORT Kalman 출력 노이즈가 그대로 들어와서 ω 진동. 직진 중인데 ω = ±0.3 rad/s 가 펄럭 → 예측 경로가 좌우로 흔들림.

해결:

1. **이동평균 (간단)**: 최근 N프레임 ω 평균. 1줄 코드. 초기 PoC 에 충분.
2. **EKF (정석)**: state = [x, y, v, θ, ω] 를 Kalman 으로 직접 추적. 노이즈 자연스럽게 흡수. `filterpy.kalman.ExtendedKalmanFilter` 가 다 해줌.

---

## 6. EKF — 비선형 모델에 Kalman 적용

Kalman 기초는 [19-kalman-filter.md](19-kalman-filter.md) 참고. 여기선 비선형 확장만.

### 6.1 EKF 가 푸는 문제

표준 Kalman 은 선형 시스템 (`x_{t+1} = F·x_t + w`) 만 다룬다. CTRV 의 sin/cos 는 비선형 → 표준 Kalman 불가.

EKF 의 해결책: **현재 상태 근처에서 1차 Taylor 전개로 선형화** (Jacobian).

```
x_{t+1} ≈ f(x_t) + F(x_t) · Δx,    F = ∂f/∂x  (Jacobian)
```

이 Jacobian 만 짜주면 나머지는 Kalman 그대로.

### 6.2 UKF vs EKF

| 특징 | EKF | UKF |
|------|-----|-----|
| 선형화 방법 | Jacobian (1차) | Sigma points (deterministic sampling) |
| 비선형 강함 | 약함 (강한 비선형에서 발산) | 강함 |
| 구현 난이도 | Jacobian 직접 짜야 함 | Jacobian 불필요 |
| 계산 비용 | 낮음 | EKF × 2~3 |

CTRV 처럼 *적당히* 비선형인 경우 EKF 로 충분. 강한 비선형 (예: bicycle model + 큰 조향) 은 UKF 권장.

---

## 7. IMM — 여러 모델 자동 스위칭

CTRV 만 쓰면 직진 객체도 살짝씩 곡선으로 예측되어 어색. 그래서 산업표준은 **IMM**.

### 7.1 원리

```
모델 후보: [CV(직선), CA(가속), CTRV(회전)]

매 프레임:
  1. 3개 모두 예측
  2. 각자의 최근 예측오차로 베이지안 가중치 갱신
        w_i ∝ likelihood(observation | model_i) × prior
  3. 최종 예측 = Σ w_i · 예측_i
  4. 모델 간 mixing (각 필터의 상태도 가중평균으로 갱신)
```

### 7.2 동작 양상

| 시나리오 | CV 가중치 | CA 가중치 | CTRV 가중치 |
|---------|---------|---------|-----------|
| 정속 직진 | 0.85 | 0.10 | 0.05 |
| 감속 중 | 0.10 | 0.85 | 0.05 |
| 좌회전 중 | 0.10 | 0.05 | 0.85 |
| 회전 → 직진 전환 | (점점 ↑) | 0.05 | (점점 ↓) |

**손으로 if/else 안 짜도 알아서 스위칭**. 가중치는 베이지안 업데이트로 자동.

### 7.3 구현

`filterpy.kalman.IMMEstimator` 한 줄로 가능. 각 sub-filter (EKF) 만 직접 짜주면 IMM 본체는 라이브러리 처리.

### 7.4 IMM 의 보너스 — 공분산 출력

IMM/EKF 는 예측 위치뿐 아니라 **공분산 (불확실성)** 도 같이 뱉음.

```
1초 후: (x, y) ± 0.3 m   ← 좁음 → 확실
2초 후: (x, y) ± 0.8 m
3초 후: (x, y) ± 1.6 m
5초 후: (x, y) ± 4.0 m   ← 사실상 "어디든 갈 수 있음"
```

frontend 에서 점선 + 반투명 타원으로 시각화하면 "이 정도는 확실, 저 정도는 추측" 을 사용자가 시각적으로 구분 가능. 위험점수에도 confidence weighting 으로 자연스럽게 녹임.

---

## 8. 실시간성 — 모델별 비용

객체 100개 (지게차 + 사람) 동시 처리 기준.

| 모델 | 객체당 | 100객체 | 30fps 실시간 | 코멘트 |
|------|--------|---------|------------|-------|
| CV 직선 | < 1 µs | < 0.1 ms | ✅ 무료 | baseline |
| CA | < 1 µs | < 0.1 ms | ✅ 무료 | 수식 한 줄 추가 |
| EKF (CTRV) | 10–30 µs | 1–3 ms | ✅ 충분 | filterpy 한 줄 |
| IMM (3모델) | 30–100 µs | 3–10 ms | ✅ 여유 | 산업 표준 |
| Sparse GP | 0.5–3 ms | 50–300 ms | ❌ 위험 | local window 필수 |
| LSTM (hidden=64) batched GPU | – | 3–8 ms | ✅ 가능 | batching 필수 |
| LSTM CPU only | 1–5 ms | 100–500 ms | ❌ 못 함 | |
| Trajectron++ | 10–30 ms (batched) | 10–30 ms | ⚠ 빠듯 | 30fps 어려움, 10fps OK |
| AgentFormer / MTR | 30–100 ms | – | ❌ 30fps 불가 | 자율주행은 10Hz 라 OK |

> **핵심**: "비선형 = 느림" 은 *큰 NN* 에만 해당. Kalman 계열은 사실상 공짜.

### 30fps 프레임 예산 분해

30fps = 프레임당 33.3 ms. 일반적 분포:

| 단계 | 일반적 소요 (GPU) |
|------|----------------|
| YOLO 추론 (yolov8s, 640px) | 8–15 ms |
| BoT-SORT (CPU) | 3–8 ms |
| 좌표/스키마 변환 | < 1 ms |
| **예측** | **? ms** |
| 위험점수 | 1–2 ms |
| WebSocket 직렬화 | 1–3 ms |
| **여유** | **5–15 ms** |

→ 예측에 5~15ms 만 써도 충분. IMM 은 1/100 도 안 씀.

---

## 9. 지연(latency) 의 진짜 원인 — 모델이 아닌 파이프라인

실측하면 "모델 추론" 보다 다음 3가지가 더 큰 지연을 만든다.

1. **CPU↔GPU 데이터 이동** — trajectory 텐서를 매 프레임 `.cuda()` 호출하면 transfer 가 모델 추론보다 큼.
   - 해결: batching 으로 묶고 pinned memory 사용.

2. **객체별 루프 (per-object inference)** — Python for-loop 으로 객체마다 `model.predict()` 호출하면 100객체 × 호출 overhead.
   - 해결: 한 번의 forward pass 에 `[B=100, T=8, F=4]` 텐서로 batching.

3. **GIL / 동기화** — YOLO 워커와 예측 워커가 같은 프로세스면 GIL 충돌.
   - 해결: `multiprocessing` 또는 별도 컨테이너.

> **교훈**: 모델 골라서 느려지는 게 아니라 **파이프라인 설계 잘못해서 느려진다**. Kalman 도 잘못 짜면 느리고, LSTM 도 batching 하면 30fps 거뜬.

---

## 10. 실시간성 보장 설계 패턴

### 10.1 Hot path vs Warm path 분리

```
30fps Hot path  : YOLO + Tracker + 직선 외삽 (즉시 frontend, 시각화)
10fps Warm path : 비선형 예측기 (위험점수 갱신, 알람 판단)
```

frontend 시각화는 Hot path 로 충분히 부드러움. 무거운 비선형은 10Hz 만 돌아도 사람 반응시간 (200ms+) 보다 빠름.

### 10.2 비동기 큐

```
[YOLO worker] ──push──> [trajectory queue] ──pop──> [predictor worker]
                                                            ↓
                                                    [risk queue]
                                                            ↓
                                                    [WebSocket]
```

`asyncio.Queue` 또는 `multiprocessing.Queue`. predictor 가 느려져도 영상 송출 안 막힘.

### 10.3 Triage (위험객체만 비싼 모델)

```python
if distance < ALERT_RADIUS or speed > FAST_THRESHOLD:
    use_nonlinear_model()       # 위험 후보만 무거운 모델
else:
    use_linear_or_kalman()      # 나머지는 가볍게
```

객체 100개 중 위험후보는 보통 5~10개 → 무거운 모델 비용 1/10.

### 10.4 Batching

객체별 호출 금지. 한 카메라의 모든 trajectory 를 `[N, T, F]` 텐서로 한 번에 forward.

### 10.5 ONNX / TensorRT / Quantization

LSTM 정도면 ONNX 변환만으로 2~3배 빠름. INT8 quantization 으로 추가 2배. 큰 모델일수록 효과적.

---

## 11. 지연 측정 — 모델 선택 전 필수

추측 말고 실측. 5줄짜리 profiler.

```python
import time, statistics
from contextlib import contextmanager

@contextmanager
def measure(name, store):
    t0 = time.perf_counter_ns()
    yield
    store.setdefault(name, []).append((time.perf_counter_ns() - t0) / 1e6)  # ms

# 사용
timings = {}
with measure("yolo", timings):       result = yolo(frame)
with measure("track", timings):      tracks = tracker.update(result)
with measure("predict", timings):    paths = predictor(tracks)
with measure("risk", timings):       scores = risk_scorer(paths)

# 1분 후
for k, v in timings.items():
    p50 = statistics.median(v)
    p99 = sorted(v)[int(len(v)*0.99)]
    print(f"{k:10s}  p50={p50:.2f}ms  p99={p99:.2f}ms")
```

**중요**: p50 (중간값) 이 아니라 **p99 (상위 1%)** 가 사용자가 체감하는 지연. p99 가 33ms 넘으면 프레임 드롭.

---

## 12. 평가 지표 — 정의부터 안 하면 튜닝 방향 못 잡음

| 지표 | 의미 | 우선순위 |
|------|------|---------|
| ADE (Average Displacement Error) | 예측경로 전체 평균 픽셀거리 | 보조 |
| FDE (Final Displacement Error) | T초 후 끝점 오차 | 주요 |
| Miss Rate @ 2m | 2m 이상 빗나간 비율 | 안전 KPI |
| **TTC MAE** | **실제 충돌시각 vs 예측시각** | **충돌예측 핵심** |
| Precision / Recall @ 위험알람 | 알람 정확도 | 운영 KPI |

> 지표 안 정해놓고 모델부터 만들면 튜닝 방향을 못 잡는다. **평가 인프라가 모델보다 먼저**.

평가는 **녹화영상 (offline)** 으로 해야 함 — 실시간 영상으론 ground truth (실제 미래 위치) 확보 불가. 5분짜리 녹화로 trajectory 100~500건 추출 → 충분.

---

## 13. 성능 낮을 때 진단 체크리스트

순서대로. 사람들이 자주 하는 실수 — **모델부터 키운다**. 거의 항상 데이터·전처리가 원인.

### 13.1 데이터 진단 (먼저)

- **라벨 노이즈** — DeepSORT ID switch 가 trajectory 끊고 있지 않은가? (영향 가장 큼)
- **좌표계** — 픽셀좌표 그대로 학습하면 카메라 바뀔 때마다 재학습. **homography 로 BEV (Bird's Eye View) 변환 후** 학습하면 일반화 ↑.
- **클래스 불균형** — 사람 99% / 지게차 1% 면 위험상황 못 배움. weighted loss 또는 oversampling.
- **길이 분포** — 너무 짧은 trajectory (< 1초) 는 노이즈만 학습. 필터링.

### 13.2 모델 진단

- **Underfitting** (train/val 둘 다 나쁨): 모델 키우기, lookback 늘리기, feature 추가 (class one-hot, scene context)
- **Overfitting** (train 좋고 val 나쁨): dropout, weight decay, data augmentation (시간 reverse, mirror flip, noise injection)
- **Long-horizon 발산**: teacher forcing → scheduled sampling, multi-step loss
- **특정 카메라만 나쁨**: domain adaptation, 카메라별 fine-tuning

### 13.3 평가 진단

- **정성적 시각화** — 빗나간 trajectory 100개를 frontend 에 직접 그려봐라. 패턴 보임 (코너? 가림? 정지직전?).
- **Error slicing** — 객체 클래스별, 속도구간별, 카메라별 FDE 분리. *전체평균은 거짓말한다*.

### 13.4 최후 전략

- **Curriculum learning**: 쉬운 (직선) → 어려운 (회전, 가림) 순서로 학습
- **Self-supervised pretraining**: 라벨 없는 trajectory 로 masked prediction 사전학습 후 fine-tune
- **앙상블** (→ 14절)

---

## 14. 앙상블 — 선형 + 비선형 결합

가능할 뿐 아니라 **이 도메인에선 거의 표준**.

### 14.1 Switching (게이팅)

```python
if track_age < 0.5 or speed < threshold:
    use linear           # 데이터 부족 / 거의 정지
elif curvature_recent > theta:
    use CTRV or LSTM     # 회전 중
else:
    use CA               # 일반 직진/가속
```

가장 단순. 해명 쉬움. 운영부담 적음.

### 14.2 Weighted blending (IMM 의 아이디어)

각 모델 예측 후, **최근 N프레임 예측오차로 가중치** 산정 후 평균.

```
ŷ = Σ w_i · ŷ_i,    w_i ∝ exp(-recent_error_i)
```

IMM 의 베이지안 업데이트 쓰면 더 깔끔. **산업 표준**.

### 14.3 Stacking (메타 학습기)

선형/CA/LSTM 각자 예측 → 작은 NN 이 메타 결합. 데이터 많을 때만.

### 14.4 어디서 가장 큰 이득?

**TTC 점수 산정** 단계에 앙상블이 가장 유효. 두 모델 모두 "충돌" 이면 confidence ↑, 의견 갈리면 ↓ → 점수에 자연스럽게 녹음.

경로 자체 (predicted_path) 는 단일 모델로 그리고, **위험점수만 앙상블** 하는 분리 구조도 깔끔.

---

## 15. LSTM / Transformer 는 언제 의미 있어지는가

다음 셋 중 둘 이상 충족 전엔 오버스펙.

1. **IMM 평가했더니 충돌예측 miss rate 가 여전히 높음**
2. **Trajectory 데이터셋 1만 건 이상 확보 가능**
3. **6초 이상 long-horizon 이 필요**

자율주행은 셋 다 충족 (대규모 데이터, 6초+ planning, 도시 보행자 복잡도) → Trajectron++, MTR, AgentFormer 가 표준.

산업 CCTV 충돌예측은 셋 다 미충족이 일반적 → IMM 까지가 sweet spot.

LSTM 의 진짜 강점:
- **의도/맥락 학습** — "사람이 횡단보도 앞에서 멈췄음 → 다음에 어디로 갈지" 같은 패턴
- **다객체 상호작용** — Social-LSTM 이 군중 회피 자연스럽게 학습
- **긴 horizon** — 5~8초 예측에서 model-based 대비 우위

---

## 16. 추천 진화 경로

| 단계 | 모델 | 학습 | 회전 | 직진 노이즈 | 비고 |
|------|------|------|-----|-----------|------|
| 0 | CV (직선) | 0 | ❌ | ⚠ | 현재 |
| 1 | CA | 0 | ❌ | ⚠ | 가속 추가 |
| 2 | CTRV + 이동평균 ω | 0 | ✅ | ✅ | 좌회전 예측 됨 |
| 3 | EKF (CTRV) | 0 | ✅ | ✅✅ | 노이즈 강건 |
| 4 | **IMM (CV+CA+CTRV)** | **0** | **✅✅** | **✅✅** | **산업 표준** |
| 5 | LSTM/Transformer | 필요 | ✅✅ | ✅ | 데이터 모이면 |

**자기 trajectory 만으로 가능한 최대 지점 = 4단계 (IMM)**. 영상 수집·라벨링 필요 없음.

---

## 17. 자주 묻는 질문 모음

### Q1. CTRV 가 안 되면 IMM 으로 가는 건가?

아니. **CTRV 와 IMM 은 부품 관계** — IMM 안에 CTRV 가 들어감. CTRV 의 약점 (직진도 곡선으로 살짝 휨) 을 보완하려고 IMM 으로 확장하는 것이지, CTRV 가 "실패" 한 게 아님.

### Q2. 학습이 정말 0인가? 어디서 객체별 파라미터가 결정되는가?

학습이라 부르는 건 *오프라인 데이터셋으로 모델 weight 최적화* 를 말함. CTRV 의 ω 는 그 객체의 **최근 몇 프레임에서 즉석 계산** — 다른 객체 데이터 필요 없음. EKF/IMM 의 `Q` (process noise), `R` (measurement noise) 는 **수동 튜닝** (또는 합성 데이터로 한 번 fitting). 이건 학습이 아니라 *하이퍼파라미터 설정* 에 가까움.

### Q3. 비선형이 항상 선형보다 좋은가?

아니. **horizon 이 짧고 trajectory 가 매끄러우면 선형이 더 좋다** — 노이즈 영향 적고 계산 가벼움. CV 가 모든 시나리오에서 진다고 단정하면 안 됨. 그래서 IMM 안에 CV 가 부품으로 들어감.

### Q4. 충돌예측에서 horizon 은 얼마가 적정인가?

**1~3초**. 5초 이상은 자율주행 SOTA 도 miss rate 40~50%. 그리고 사람·기계 반응시간 1~2초 → TTC > 5초는 액션 가능 구간 밖. 출력은 해도 알람·점수 계산엔 안 씀.

### Q5. BoT-SORT 가 이미 Kalman 인데 또 Kalman 을 위에 쌓는 건 중복 아닌가?

부분적으로 맞음. BoT-SORT 의 Kalman 은 **detection-tracking 연결** 용 — bbox 의 noisy 측정을 부드럽게 만드는 데 초점. 우리가 위에 쌓는 EKF/IMM 은 **미래 위치 예측** 용 — 다른 운동모델 (CTRV) 위에서 동작. 출력 단위 (px/frame) 가 같으면 BoT-SORT 출력을 EKF 의 measurement 로 그대로 사용 가능. 중복이 아니라 *층층 구조*.

---

## 18. 핵심 결론 5줄

1. **"비선형 = 학습 필요" 는 오해**. Model-based 비선형 (CTRV, EKF, IMM) 은 학습 0.
2. **그 객체의 trajectory 만으로 좌회전 예측 가능** — CTRV 의 ω 한 변수만 추가하면 됨.
3. **실시간성도 문제 없음** — Kalman 계열은 객체당 µs. 큰 NN 만 무거움.
4. **산업 현장 표준은 IMM** (CV+CA+CTRV 가중평균). filterpy 로 50줄.
5. **LSTM/Transformer 는 데이터 1만+ 와 horizon 6초+ 가 동시에 필요할 때만**.

---

## 관련 학습 노트

- [19-kalman-filter.md](19-kalman-filter.md) — Kalman 기초 (EKF/UKF 이해 전제)
- [20-deepsort-deep-dive.md](20-deepsort-deep-dive.md) — BoT-SORT 의 Kalman 출력 = 이 예측기의 입력
- [22-ttc-risk-scoring.md](22-ttc-risk-scoring.md) — 예측 경로 → TTC → 위험점수 다운스트림
- [06-inference-performance.md](06-inference-performance.md) — fps 예산 분배 기초
