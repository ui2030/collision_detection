# 27. filterpy API — KalmanFilter / ExtendedKalmanFilter / IMMEstimator

> **누구를 위한 글**: 비선형 궤적 예측 (IMM) 작업을 처음 보는 팀원.
> **선수 지식**: [19-kalman-filter.md](19-kalman-filter.md) (KF 기초). ω 가 헷갈리면 [28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md).
> **목적**: 우리가 왜 `filterpy` 를 골랐고, 어떤 클래스 3 개를 어떻게 조합하는지 정리.

---

## 0. 한줄 요약

| 클래스 | 무엇 | 우리 프로젝트에서의 역할 |
|--------|------|-------------------------|
| `KalmanFilter` | 선형 운동/측정 모델용 표준 KF | (직접 사용 X) BoT-SORT 안에서 이미 돌아감. IMM 의 CV/CA 모드 만들 때 *내부* 로 사용. |
| `ExtendedKalmanFilter` | 비선형 모델을 Jacobian 으로 선형화해서 KF 처럼 쓰는 변형 | **CTRV(좌·우회전) 운동 모델**을 처리. 직접 사용. |
| `IMMEstimator` | 여러 운동 모델(필터)을 동시에 굴리고 베이지안 가중평균으로 합치는 메타 필터 | **CV(직진) + CA(가속) + CTRV(회전)** 셋을 묶어 시나리오 자동 분기. 직접 사용. |

### 우리가 커버하려는 시나리오

| 객체 행동 | 담당 모드 |
|-----------|----------|
| 일정 속도 직진 | **CV** (Constant Velocity) |
| 가속/감속 | **CA** (Constant Acceleration) |
| 좌·우회전 (곡선) | **CTRV** (Constant Turn Rate and Velocity) |
| 회전 중 가속 (드묾) | CA + CTRV 베이지안 가중평균 |

→ 단일 모델로는 다 못 잡는다. 그래서 IMM.

---

## 1. filterpy 가 뭔가

- **저자**: Roger Labbe — [Kalman-and-Bayesian-Filters-in-Python](https://github.com/rlabbe/Kalman-and-Bayesian-Filters-in-Python) 저자 (자율주행 추적 분야의 사실상 교재).
- **성격**: pure Python + numpy/scipy. 학습/연구용으로 시작했지만 산업 코드에도 자주 쓰임 (검증된 구현체).
- **라이센스**: MIT.
- **무게**: 자체 코드 작음 (~200KB). scipy/numpy 의존 — 우리 inference 컨테이너엔 이미 깔려 있음.
- **버전**: 1.4.5 (2022-09 마지막) — 활발한 개발은 멈췄지만 KF/EKF/IMM 의 *수학 자체가 안정적*이라 큰 문제 없음.

**왜 직접 구현 안 하나**: Jacobian 부호 한 줄만 틀려도 필터가 발산. 자율주행 책 표준 공식 그대로 검증된 구현을 빌려쓰는 게 안전. 3일 예산엔 직접 구현 비용 비합리.

---

## 2. KalmanFilter — 선형 가정의 표준 KF

### 2.1 어떤 상황에 쓰나
객체 운동이 **선형 모델**로 충분히 표현될 때 — 예: 일정 속도 직진 (CV) 또는 일정 가속 (CA).

상태 전이가 행렬 곱 `x' = F·x` 로 끝나면 KF 가 정답. 회전·곡선 운동은 sin/cos 가 들어가서 비선형 → KF 못 씀 → 다음 절의 EKF.

### 2.2 우리 프로젝트에서의 위치
- **직접 호출 X**. BoT-SORT 내부가 이미 (`x, y, w, h, vx, vy`) 6 차원 상태로 KF 을 돌려서 vx, vy 를 뽑아주고 있음 — 그게 `Track.direction` 의 출처. 우리가 KalmanFilter 를 또 만들 필요 없음.
- **IMM 내부 사용 O**. IMMEstimator 에 들어갈 **CV 모드** 와 **CA 모드** 는 `filterpy.kalman.KalmanFilter` 인스턴스로 만든다. 운동방정식이 선형이라 EKF 까지 갈 필요 없음.

### 2.3 코드 모양 (개념만)
```python
from filterpy.kalman import KalmanFilter

kf = KalmanFilter(dim_x=4, dim_z=2)   # 상태 (x,y,vx,vy), 측정 (x,y)
kf.F = np.array([[1,0,dt,0],          # 상태 전이 행렬
                 [0,1,0,dt],
                 [0,0,1,0],
                 [0,0,0,1]])
kf.H = np.array([[1,0,0,0],           # 측정 행렬 (x, y 만 본다)
                 [0,1,0,0]])
kf.Q = np.eye(4) * 0.01               # process noise
kf.R = np.eye(2) * 1.0                # measurement noise

kf.predict()                          # F·x 적용
kf.update(z=np.array([px, py]))       # 관측값 흡수
```

---

## 3. ExtendedKalmanFilter — Jacobian 으로 비선형 처리

### 3.1 EKF 가 뭔지 — 한 문단

**선형 칼만 필터 (KF)** 는 "다음 상태 = 행렬 × 현재 상태" (`x' = F·x`) 처럼 *깔끔한 선형* 모델에서만 동작한다. 회전·곡선 운동은 sin/cos 가 끼면서 **비선형** 이 되는데, KF 공식은 비선형엔 못 들어간다.

**해법**: 매 step 마다 *현재 상태 근처에서 운동방정식을 1차 테일러 전개* (= Jacobian 행렬 계산) → 그 점에서 *국소적으로 선형* 인 시스템을 얻음 → KF 공식 그대로 적용.

비유:
- 지구는 둥글지만, 동네 지도는 평면 (= 1차 근사) 으로 그려도 잘 맞는다.
- 운동방정식이 곡선이지만, *지금 위치 근처에서 짧은 dt 동안* 은 직선 (= Jacobian) 으로 근사해도 충분.

EKF = "동네 지도로 그때그때 갈아끼우는 KF".

### 3.2 KF vs EKF — 무엇이 다른가

| 항목 | KF | EKF |
|------|-----|-----|
| 상태 전이 | `x' = F · x` (행렬 곱) | `x' = f(x)` (임의 함수) |
| 전이 행렬 | F 상수 (또는 dt 만 변함) | **F = ∂f/∂x** 매 step 새로 계산 (Jacobian) |
| 측정 | `z = H · x` | `z = h(x)`, **H = ∂h/∂x** 매 step |
| 적용 가능 모델 | 선형 only | 비선형도 OK (단 1차 근사 오차) |
| 비용 | 가볍 | Jacobian 계산만큼 무거움 (그래도 ms 단위) |

### 3.3 우리에게 EKF 가 필요한 이유

**CTRV (Constant Turn Rate and Velocity)** 운동 모델은 회전 표현을 위해 sin/cos 를 쓴다:

```
x'  = x + (v / ω) · (sin(ψ + ω·dt) − sin(ψ))
y'  = y + (v / ω) · (cos(ψ) − cos(ψ + ω·dt))
v'  = v
ψ'  = ψ + ω·dt
ω'  = ω
```

> ω 가 뭐고 왜 핵심 변수인지: [28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md) 참고.

이건 `F·x` 같은 행렬 곱이 아니다 (sin 안에 상태 변수 들어감) → 선형 KF 못 씀 → EKF.

### 3.4 우리가 직접 구현해야 하는 부분 (`ctrv.py`)

| 함수 | 내용 |
|------|------|
| `f(x, dt)` — 상태 전이 함수 | 위 5 줄 운동방정식. **|ω| < 1e-3 분기 포함** (직진 fallback). |
| `F_jacobian(x, dt)` — 5×5 Jacobian | 자율주행 책 표준 공식 그대로. 부호 실수가 가장 큰 리스크. |
| `h(x)` — 측정 함수 | `[x, y]` (선형이지만 인터페이스 통일). |
| `H_jacobian(x)` — 2×5 measurement Jacobian | `[[1,0,0,0,0], [0,1,0,0,0]]` (상수). |

ω → 0 분기가 빠지면 직진 객체에서 v/ω 가 NaN → 필터 전체 발산 → predicted_path 가 빈 채로 frontend 에 흘러가 곡선 안 그려짐. 핸드오프 §6 의 위험 표 1순위.

### 3.5 코드 모양
```python
from filterpy.kalman import ExtendedKalmanFilter

ekf = ExtendedKalmanFilter(dim_x=5, dim_z=2)
ekf.x = np.array([cx, cy, v, psi, omega])     # 초기 상태
ekf.P = np.diag([10, 10, 5, 0.5, 0.5])         # 초기 공분산
ekf.Q = np.diag([0.1, 0.1, 0.5, 0.05, 0.05])  # process noise (핸드오프 §4)
ekf.R = np.diag([1.0, 1.0])                    # measurement noise (px²)

# 매 step:
ekf.F = F_jacobian(ekf.x, dt)                  # 우리가 구현
ekf.predict_x()                                # f(x, dt) 적용
ekf.predict_update_covariance()
ekf.update(z=np.array([px, py]),
           HJacobian=lambda x: H_2x5,
           Hx=lambda x: x[:2])
```

filterpy 의 EKF 는 KalmanFilter 보다 약간 변칙적 — `predict()` 가 분리돼 있고 우리가 직접 `f(x, dt)` 호출 후 `F` 만 넣어주는 식. ctrv.py 에서 깔끔하게 래핑할 예정.

---

## 4. IMMEstimator — 여러 모드를 동시에 굴리고 합치기

### 4.1 왜 IMM 인가 (단일 EKF 가 아닌)

CTRV 단독으로도 회전은 표현된다. 그런데 단점:
- **직진 객체**도 ω 노이즈 때문에 미세하게 곡선으로 휘어서 예측됨.
- **급가속 객체**는 v 상수 가정 위반 → 못 따라감.

해결: 여러 운동모델을 동시에 가동하고, 매 step 마다 "지금은 어느 모델이 가장 잘 맞나" 가중치를 베이지안 업데이트.

| 모드 | 모델 | 잘 맞는 시나리오 | filterpy 클래스 |
|------|------|------------------|-----------------|
| CV | Constant Velocity | 일정 속도 직진 | `KalmanFilter` |
| CA | Constant Acceleration | 가속/감속 | `KalmanFilter` |
| CTRV | Constant Turn Rate and Velocity | 좌/우회전 | `ExtendedKalmanFilter` |

3 모드를 매 step 동시에 굴리고 가중평균. 이게 **Interacting Multiple Model (IMM)**.

### 4.2 베이지안 가중치 — 직관

- **모드 확률 μ** (mu): 각 모드의 *현재* 가중치. `[0.7, 0.1, 0.2]` 면 "현재 직진일 가능성 70%, 가속 10%, 회전 20%" 라는 뜻.
- **전이 확률 행렬 M_ij** (Markov chain): 모드 간 전환 확률. `M[CV][CTRV] = 0.05` = "다음 step 에 직진→회전 으로 바뀔 확률 5%". 우리가 사전 설정.
- 매 step:
  1. **Mixing**: 모드별 상태를 다른 모드 상태와 섞어 다음 step 초기값으로 만듦.
  2. **Filtering**: 각 모드가 자기 KF/EKF 로 predict+update.
  3. **Probability update**: 각 모드의 likelihood 로 μ 갱신.
  4. **Output mixing**: μ 가중평균으로 단일 추정값 산출 → 이게 우리가 predicted_path 로 내보내는 값.

직진하던 객체가 갑자기 회전하면, 회전 모드의 likelihood 가 급격히 올라가 μ_CTRV 가 0.2 → 0.8 로 이동. **자동 분기 — 우리가 if 문으로 시나리오 안 가른다**.

### 4.3 우리가 정해야 하는 것

| 파라미터 | 핸드오프 §4 결정 | 의미 |
|----------|------------------|------|
| 모드 수 | 3 (CV, CA, CTRV) | 더 추가 가능 (CTRA 등) 하지만 cost↑ |
| 초기 μ | `[0.6, 0.2, 0.2]` 정도 | 직진이 흔하니 CV 무겁게 |
| M_ij | 대각이 큰 행렬 (`0.94, 0.03, 0.03`) | 모드는 *대부분 유지* 가 자연스러움 |
| Q/R | §4 의 초기값 → 측정 후 튜닝 | 핸드오프 §6 의 "Stop rule" 참고 |
| Stale TTL | 60 프레임 | 사라진 트랙 state 정리 |

### 4.4 코드 모양

```python
from filterpy.kalman import IMMEstimator

# 각 모드의 필터 (모두 같은 dim_x = 5 차원 통일 — 4.5 절 참고)
filter_cv   = make_cv_filter()    # KalmanFilter
filter_ca   = make_ca_filter()    # KalmanFilter
filter_ctrv = make_ctrv_ekf()     # ExtendedKalmanFilter

mu = np.array([0.6, 0.2, 0.2])
M  = np.array([[0.94, 0.03, 0.03],
               [0.03, 0.94, 0.03],
               [0.03, 0.03, 0.94]])

imm = IMMEstimator([filter_cv, filter_ca, filter_ctrv], mu, M)

# 매 frame:
imm.predict()
imm.update(z=np.array([px, py]))

# imm.x 가 가중평균 상태 (5차원), 여기서 (x, y, v, ψ, ω) 뽑아서 미래 외삽.
```

### 4.5 차원 통일 설계 노트

filterpy IMMEstimator 는 모든 필터의 `dim_x` 가 같아야 다루기 쉽다 (mixing 행렬 차원 호환).

→ **CV/CA 도 5 차원 상태 (x, y, v, ψ, ω) 통일**.
- CV: ω 컴포넌트 Q 를 0 으로 두면 자연스럽게 ω → 0 으로 수렴 (회전 안 함).
- CA: 추가로 a (가속도) 정보를 v 의 process noise 로 흡수. 또는 6 차원 확장하고 CV/CTRV 의 6번째 컴포넌트만 0 처리.

자세한 구현 트레이드오프는 imm_predictor.py 작성 시점에 결정.

---

## 5. 우리 코드와의 연결

```
services/inference/nonlinear/
├── base.py                ← Predictor Protocol (commit 1, 완료)
├── linear_predictor.py    ← 기존 직선 외삽 wrap (commit 1, 완료)
├── ctrv.py                ← CTRV motion + Jacobian + ω 분기   ◀ EKF 사용
├── imm_predictor.py       ← IMMEstimator 인스턴스 보관 + Predictor 인터페이스 구현
│                            ◀ KalmanFilter ×2 + ExtendedKalmanFilter ×1 조합
└── tests/
    ├── test_linear.py     ← (commit 1, 완료)
    ├── test_ctrv.py       ← 합성 trajectory (직진/곡선) 로 CTRV 단독 검증
    └── test_imm.py        ← 4 시나리오 (직진/좌회전/우회전/가속) sanity check
```

`server.py` 의 `PREDICTOR=imm` 환경변수가 켜지면 `IMMPredictor` 인스턴스가 트랙별로 IMM state 보관 + 매 frame 갱신.

---

## 6. 자주 헷갈리는 것

### Q. KF/EKF/IMM 셋 다 직접 안 쓰고 LSTM 하나로 끝낼 수 없나
가능. 그러나 (1) 학습 데이터가 없고, (2) 짧은 horizon 에서 LSTM 의 한계효용이 크지 않고, (3) 산업 안전 도메인은 해명 가능성이 중요. 핸드오프 §1.2 참고.

### Q. BoT-SORT 안에서 이미 KF 돌리는데 왜 또 KF/EKF 를 굴리나
**층(layer) 가 다르다**:
- BoT-SORT 의 KF: 노이즈 섞인 검출 박스를 *부드러운 트랙*으로 다듬는 용. 단기 (1~2 프레임) 평활화.
- 우리 IMM: 트랙이 안정된 상태에서 *미래 1~3 초*를 예측. 운동모델 자체가 다름 (회전 표현).
두 KF 는 독립이라 충돌 없음. 핸드오프 §6 위험표의 "filterpy ↔ BoT-SORT Kalman 충돌" 항목 참고.

### Q. 왜 측정값에 (vx, vy) 는 안 넣고 (x, y) 만 넣나
vx, vy 도 BoT-SORT 의 KF 추정값이라 *진짜 측정* 이 아닌 *2차 가공물*. 진짜 관측은 박스 중심 (x, y) 뿐. EKF/IMM 의 measurement 는 raw observation 만 — Kalman 정통 관례.

### Q. CTRV 만으로 가속도 모자라지 않나
CTRV 의 v 는 상수 가정 — 급가속은 못 잡음. 그래서 IMM 에 **CA 모드 따로** 둠. 가속 객체에서는 IMM 의 μ_CA 가 자연 상승.

### Q. ω 가 noise 만으로도 회전으로 오인되지 않나
회전 likelihood 가 일관되게 올라가야 μ_CTRV 가 올라간다. 한두 프레임 노이즈는 mixing 단계에서 평활됨. 다만 초기 5 프레임은 warm-up — 그 동안은 직선 fallback 유지 (핸드오프 §6).

---

## 7. 참고

- [Kalman-and-Bayesian-Filters-in-Python](https://github.com/rlabbe/Kalman-and-Bayesian-Filters-in-Python) — filterpy 저자의 인터랙티브 책. 11 장 (Adaptive Filtering) 이 IMM.
- 자율주행 표준 교과서: Probabilistic Robotics (Thrun et al., 2005). 3-4 장 KF/EKF, 7 장 multi-model.
- filterpy IMMEstimator 소스: `filterpy/kalman/IMM.py` — 50 줄 안짝. 베이지안 mixing 식 그대로.

## 8. 관련 학습 노트

- [19-kalman-filter.md](19-kalman-filter.md) — KF 기초 (이 글의 선수).
- [20-deepsort-deep-dive.md](20-deepsort-deep-dive.md) — BoT-SORT 가 어떻게 vx, vy 를 만드는지.
- [22-ttc-risk-scoring.md](22-ttc-risk-scoring.md) — predicted_path 가 어디로 흘러가는지 (TTC 계산).
- [28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md) — ω 변수 자체에 대한 전용 노트.
