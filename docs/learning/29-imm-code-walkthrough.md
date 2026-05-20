# 29. IMM 비선형 예측 코드 walkthrough — 파일/함수별 의도와 동작

> **누구를 위한 글**: `services/inference/nonlinear/` 안 코드가 *왜 이렇게 짰는지*, *각 함수가 정확히 뭐하는 건지* 못 따라가는 사람 (= 작성한 본인 포함).
>
> **선수 지식**:
> - [27-filterpy-imm-ekf-api.md](27-filterpy-imm-ekf-api.md) — KalmanFilter / EKF / IMMEstimator 가 뭐고 왜 쓰는지
> - [28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md) — ω 가 뭐고 왜 v/ω 가 등장하는지
>
> **목적**: 코드를 *읽기 전에* 머릿속에 큰 그림을 그려두기. 막 코드를 봤을 때 "이게 왜 여기 있지?" 를 줄이기.

---

## 0. 한 페이지 지도 — 무엇이 어디 있는지

```
services/inference/nonlinear/
├── __init__.py              ◀  factory (이름 → 인스턴스)
├── base.py                  ◀  Predictor Protocol (인터페이스)
├── linear_predictor.py      ◀  기존 직선 외삽을 Predictor 로 wrap (commit 1)
├── ctrv.py                  ◀  CTRV 운동방정식 + Jacobian + EKF helpers (commit 2a)
├── imm_predictor.py         ◀  IMMPredictor 본체 + _CTRVFilter (commit 2b)
└── tests/
    ├── test_linear.py
    ├── test_ctrv.py
    └── test_imm.py
```

**핵심 흐름** (외부에서 본 모습):

```
server.py
  ↓
PREDICTOR = make_predictor(os.getenv("PREDICTOR", "linear"))
  ↓ (환경변수 따라 분기)
  ├── "linear" → LinearPredictor 인스턴스
  └── "imm"    → IMMPredictor 인스턴스 (filterpy 지연 import)
  ↓
매 frame 마다:
  predicted_path = PREDICTOR.predict(track_id, cx, cy, vx, vy, fps, seconds)
  → list[PredictedPoint]
```

**즉, server.py 입장에서는 인터페이스 1개만 보임** (어느 알고리즘인지 모름). 이게 Strategy pattern 의 의도.

---

## 1. `base.py` — Predictor Protocol

### 코드 길이: ~50줄 (대부분 docstring)

```python
class Predictor(Protocol):
    def predict(self, track_id, cx, cy, vx, vy, fps, seconds) -> list[PredictedPoint]: ...
```

### 왜 Protocol 인가 (ABC 아님)

| 옵션 | 단점 |
|------|------|
| `class Predictor(ABC)` (추상 클래스) | 구현체가 반드시 상속해야 함 → 결합도 ↑ |
| **`class Predictor(Protocol)`** ✅ | 메서드 시그니처만 맞으면 OK. duck typing 기반, 상속 불필요. |

→ `LinearPredictor` 와 `IMMPredictor` 가 `Predictor` 를 import 도 안 함. 그냥 `predict()` 메서드가 일치하면 끝. mypy 가 정적으로 검사.

### 인자 하나하나 의미

| 인자 | 의미 | 누가 채우나 |
|------|------|------------|
| `track_id` | DeepSORT 가 부여한 트랙 ID | tracker.py |
| `cx, cy` | 박스 중심 좌표 (픽셀) | tracker.py 가 bbox 에서 계산 |
| `vx, vy` | px/frame 단위 속도 | BoT-SORT 내부 Kalman |
| `fps` | 영상 fps | server.py 의 `MOCK_VIDEO_FPS` |
| `seconds` | 예측할 미래 시점들 (초) | server.py 가 결정 (현재 `(1.0, 2.0)` 기본) |

**왜 vx/vy 가 있는데도 또 cx/cy 를 받나**: 트랙 *상태 초기화* 와 *측정값 흡수* 둘 다 필요. cx/cy 는 측정값, vx/vy 는 초기 v 와 ψ 추정.

---

## 2. `linear_predictor.py` — 기존 코드를 Predictor 로 wrap

### 코드 길이: ~50줄

```python
class LinearPredictor:
    def predict(self, track_id, cx, cy, vx, vy, fps, seconds=(1.0, 2.0)):
        del track_id  # 무시 (stateless)
        return compute_predicted_path(cx=cx, cy=cy, vx=vx, vy=vy, fps=fps, seconds=seconds)
```

### 의도 — 가장 얇은 어댑터

기존 [extrapolation.compute_predicted_path](../../services/inference/extrapolation.py) 는 함수 1 개. 이걸 *클래스* 로 감싸서 Predictor Protocol 을 만족시킴.

### Stateless 가 의미하는 것

`track_id` 인자를 받지만 무시 (`del track_id`).
- LinearPredictor 인스턴스 1 개를 카메라/트랙 전체가 공유 OK.
- 내부 dict / state 없음 → race 없음, 메모리 누수 없음.
- 같은 (cx, cy, vx, vy) 면 항상 같은 결과 (멱등).

### 핵심 invariant (test_linear.py 가 검증)

> "wrap 한 결과 == 직접 compute_predicted_path 호출 결과" — byte 단위 동일.

이게 commit 1 의 안전성 보장. 만약 wrap 이 다른 결과를 주면 `PREDICTOR=linear` (기본값) 에서 silent regression.

---

## 3. `ctrv.py` — CTRV 운동방정식 + Jacobian

### 코드 길이: ~220줄 (수식 + 주석 빼면 ~80줄 실코드)

이 파일이 commit 2 작업의 *수학적 핵심*. 자율주행 표준 공식을 그대로 구현.

### 3.1 상태 벡터 — 5 차원 약속

```python
x[0] = cx      # 픽셀
x[1] = cy      # 픽셀
x[2] = v       # px/frame, ≥ 0
x[3] = psi     # rad, heading angle
x[4] = omega   # rad/frame, yaw rate
```

**왜 5 차원** ([28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md) §1):
- (cx, cy): 위치
- v, ψ: "지금 어디로 얼마나 빨리" — 이것만으로 직진 예측 가능
- ω: "방향이 얼마나 빨리 변하나" — 이게 회전 표현의 단일 변수

### 3.2 `ctrv_motion(x, dt)` — 한 step 미래 예측

```python
def ctrv_motion(x, dt):
    cx, cy, v, psi, omega = x[0], x[1], x[2], x[3], x[4]
    if abs(omega) < OMEGA_EPSILON:
        # 직진 분기
        new_cx = cx + v * cos(psi) * dt
        new_cy = cy + v * sin(psi) * dt
    else:
        # 회전 분기 — v/ω = 회전 반경
        new_cx = cx + (v/omega) * (sin(psi+omega*dt) - sin(psi))
        new_cy = cy + (v/omega) * (cos(psi) - cos(psi+omega*dt))
    return [new_cx, new_cy, v, psi+omega*dt, omega]
```

**왜 분기가 필요** ([28](28-yaw-rate-omega-explained.md) §4):
- `v/ω` 항이 들어가서 ω=0 일 때 ∞ → NaN → 필터 발산.
- 직진 객체의 ω 는 노이즈 수준이라 `|ω| < 1e-3 rad/frame` 이면 직선으로 간주.

**v, ω 가 상수인 이유** (CTRV 의 C):
- C = Constant. 짧은 dt 동안 "v 와 ω 가 변하지 않는다" 고 *가정*.
- 실제로 변하면? → IMM 의 다른 모드 (CA: v 변함, …) 가 가중치 가져감.

### 3.3 `ctrv_jacobian_F(x, dt)` — Jacobian (5×5 행렬)

EKF 가 *공분산 P* 를 propagate 하려면 운동방정식의 1차 미분이 필요. 이게 Jacobian.

```python
F = ∂(ctrv_motion)/∂x
  = [[ ∂x'/∂cx,  ∂x'/∂cy,  ∂x'/∂v,  ∂x'/∂ψ,  ∂x'/∂ω ],
     [ ∂y'/∂cx,  ∂y'/∂cy,  ∂y'/∂v,  ∂y'/∂ψ,  ∂y'/∂ω ],
     [ 0,        0,        1,       0,       0       ],   # v' = v
     [ 0,        0,        0,       1,       dt      ],   # ψ' = ψ + ω·dt
     [ 0,        0,        0,       0,       1       ]]   # ω' = ω
```

**왜 자율주행 책 공식 그대로 쓰나** (handoff §6):
- 직접 미분하다 부호 한 줄 틀리면 필터 발산.
- Schubert 2008 / Probabilistic Robotics §7 의 공식은 *검증된 표준*.
- test_ctrv.py 의 `test_jacobian_matches_finite_difference` 가 분석 미분 ↔ 유한차분을 비교해 부호 실수 자동 탐지.

### 3.4 `Hx(x)` 와 `H_jacobian(x)` — 측정 함수

```python
def Hx(x):
    return x[:2]  # 박스 중심 (cx, cy) 만 관측

H_MATRIX = [[1, 0, 0, 0, 0],
            [0, 1, 0, 0, 0]]
```

**왜 (vx, vy) 는 측정에 안 넣나** ([27-filterpy-imm-ekf-api.md](27-filterpy-imm-ekf-api.md) §6):
- vx/vy 는 BoT-SORT 의 *추정값* (2차 가공물). 진짜 raw 측정이 아님.
- EKF 의 z 는 raw observation 이어야 — 박스 중심만.
- v 와 ψ 는 EKF 가 *역추정* 해야 할 *숨겨진 상태*.

**왜 H 가 상수인가**:
- h(x) = [x[0], x[1]] = (cx, cy) 가 *선형*. 미분도 상수.
- 매 update 마다 같은 행렬 반환 → 효율.

### 3.5 `make_ctrv_ekf(initial_state, ...)` — filterpy EKF 인스턴스 생성

```python
ekf = ExtendedKalmanFilter(dim_x=5, dim_z=2)
ekf.x = initial_state            # 5d 초기 상태
ekf.P = np.diag(p_diag)          # 초기 불확실성
ekf.Q = np.diag(q_diag)          # process noise
ekf.R = np.diag(r_diag)          # measurement noise
```

**왜 헬퍼로 분리**:
- imm_predictor.py 에서 *모드별로* EKF 인스턴스 3 개 만듦. 매번 같은 셋업 코드 반복 회피.
- CTRV 단독 사용 (테스트 / 디버깅) 시에도 동일 헬퍼 호출 → 일관성.

### 3.6 ω→0 분기의 *연속성* 보장

`OMEGA_EPSILON = 1e-3` 경계에서:
- 일반 CTRV 공식: `(v/ω)·(sin(ψ+ω·dt) - sin(ψ))`
- 직진 공식: `v·cos(ψ)·dt`

ω→0 의 *극한* 을 테일러 전개하면 일반 CTRV 가 자연스럽게 직진 공식으로 수렴 (`sin(ψ+ω·dt) - sin(ψ) ≈ cos(ψ)·ω·dt` 이라서). 그래서 경계에서 *점프 없음*.

test_ctrv.py 의 `test_motion_omega_epsilon_no_nan` 이 이 연속성 (5 px 이내) 을 검증.

---

## 4. `imm_predictor.py` — IMMPredictor 본체

### 코드 길이: ~280줄

가장 복잡한 파일. 하나씩 분해.

### 4.1 모드별 Q (process noise) — 알고리즘의 본질

```python
Q_CV   = (0.1, 0.1, 0.1, 0.01, 0.0001)   # 직진: 모든 변화 작음
Q_CA   = (0.1, 0.1, 2.0, 0.01, 0.0001)   # 가속: v 변할 수 있음
Q_CTRV = (0.1, 0.1, 0.5, 0.05, 0.05)     # 회전: ω 변할 수 있음
```

**핵심 통찰**: 모든 모드가 *같은 운동방정식 (ctrv_motion)* 을 쓴다. 차이는 **noise 분포** 만.

| 모드 | "이런 변화를 자연스럽게 받아들임" |
|------|--------------------------------|
| CV | v ≈ 상수, ω ≈ 0 (둘 다 변하면 likelihood 낮아짐) |
| CA | v 변해도 OK, ω ≈ 0 |
| CTRV | ω 변해도 OK |

→ 실제 trajectory 가 회전 (ω 갑자기 증가) 하면, CV 모드는 "이건 우리 모델이 예측 못 한 노이즈" 라며 likelihood 낮음. CTRV 모드는 "노이즈 budget 안에 있음" 으로 likelihood 높음 → μ_CTRV 가 올라감.

**같은 motion 인데 어떻게 다른 예측을 내나**:
- 각 모드의 EKF 가 *각자* x 와 P 를 유지.
- IMM mixing 단계에서 모드들이 서로의 state 를 섞음.
- 결과적으로 mu 가중평균이 우세 모드 쪽으로 기울어짐.

### 4.2 `_CTRVFilter` — filterpy ExtendedKalmanFilter 를 *상속하면서 predict() override*

```python
class _CTRVFilter(ExtendedKalmanFilter):
    def predict(self, u=0):
        # filterpy 기본: x = F·x (선형) ← 우리 비선형엔 부적합
        # override: x = ctrv_motion(x, dt), P = F·P·Fᵀ + Q
        f_jac = ctrv_jacobian_F(self.x, dt=1.0)
        self.x = ctrv_motion(self.x, dt=1.0)
        self.P = f_jac @ self.P @ f_jac.T + self.Q
        self.F = f_jac

    def update(self, z, *args, **kwargs):
        # IMMEstimator 가 f.update(z) 만 호출 — HJacobian/Hx 자동 주입
        kwargs.setdefault("HJacobian", H_jacobian)
        kwargs.setdefault("Hx", Hx)
        super().update(z, *args, **kwargs)
```

**왜 override 가 필요했나**:
1. filterpy `ExtendedKalmanFilter.predict()` 가 `x = F·x` 같은 선형 계산. CTRV 는 비선형 (sin/cos) 이라 그대로 두면 틀린 결과.
2. filterpy `IMMEstimator.update(z)` 는 z 만 받고 HJacobian/Hx 를 안 넘김. 우리 update 에서 자동 주입해야 IMMEstimator 안에서 작동.

**개발 중 발견된 함정** ([commit 2b 이슈 #1](#)):
- 처음엔 `imm.update(z, HJacobian=..., Hx=...)` 로 직접 넘기려 했으나 `IMMEstimator.update()` 가 kwargs 거부 → TypeError.
- 해결: filter 별 update() 안에서 default 채우기.

### 4.3 `_make_imm(initial_state)` — 3-모드 IMMEstimator 생성

```python
def _make_imm(initial_state):
    filters = []
    for q in (Q_CV, Q_CA, Q_CTRV):
        f = _CTRVFilter(q)
        f.x = initial_state.copy()
        filters.append(f)
    return IMMEstimator(filters, INITIAL_MU.copy(), TRANSITION_MATRIX.copy())
```

세 EKF 가 같은 초기 상태로 시작. Q 만 다름. IMMEstimator 가 매 step 가중평균.

**INITIAL_MU / TRANSITION_MATRIX 의 의미**:
- `μ = [0.6, 0.2, 0.2]` — "처음엔 직진일 가능성 60%, 가속 20%, 회전 20%" 사전 분포
- `M_ij` 대각 0.94 — "다음 step 도 같은 모드일 확률 94%, 다른 모드로 전환 3%+3%" → 모드는 *천천히* 바뀜

### 4.4 `_TrackState` — 트랙별 IMM state 보관

```python
@dataclass
class _TrackState:
    imm: IMMEstimator
    frames_since_init: int = 0
    last_seen_frame: int = 0
```

`IMMPredictor._states` 가 `{track_id: _TrackState}` 형태.

**왜 dict 인가**:
- track_id 별로 IMM 인스턴스가 다름 (한 트랙의 회전이 다른 트랙 예측 오염 X).
- 트랙 사라지면 dict 에서 제거 (TTL cleanup).

### 4.5 `IMMPredictor.predict(...)` — 핵심 메서드 (한 줄씩 보기)

```python
def predict(self, track_id, cx, cy, vx, vy, fps, seconds=DEFAULT_HORIZON_SEC):
    self._frame_counter += 1
    if self._frame_counter % CLEANUP_INTERVAL == 0:
        self._cleanup_stale()              # ────── (1)

    state = self._states.get(track_id)

    if state is None:                       # ────── (2) 트랙 첫 등장
        v_mag = sqrt(vx² + vy²)
        if v_mag < MIN_SPEED_PER_FRAME:
            return []                       # 정지 트랙 — 빈 리스트
        psi = atan2(vy, vx)
        initial_x = [cx, cy, v_mag, psi, 0.0]
        state = _TrackState(imm=_make_imm(initial_x), ...)
        self._states[track_id] = state
        return _linear_fallback(...)        # 첫 frame 은 update 없으니 linear

    state.last_seen_frame = self._frame_counter
    state.frames_since_init += 1

    try:                                    # ────── (3) IMM 사이클
        state.imm.predict()                 # 모든 모드 predict
        state.imm.update([cx, cy])          # 모든 모드 update + μ 갱신
    except LinAlgError:
        return _linear_fallback(...)        # 발산 — 안전한 fallback

    if state.frames_since_init < WARMUP_FRAMES:   # ── (4) warm-up
        return _linear_fallback(...)        # μ/P 안정화 시간

    if not np.isfinite(state.imm.x).all():        # ── (5) NaN 방어
        return _linear_fallback(...)

    return _roll_forward(state.imm.x, fps, seconds)  # ── (6) 미래 예측
```

**각 분기 의도**:

| 분기 | 시점 | 왜 |
|------|------|------|
| (1) cleanup | 30 frame 마다 | 사라진 트랙의 state 누수 방지 |
| (2) 첫 등장 | 트랙 ID 처음 보일 때 | IMM 초기화 + linear fallback (update 할 게 없으니) |
| (3) IMM 사이클 | 매 frame | predict (F·P 전파) + update (z 흡수, μ 갱신) |
| (4) warm-up | frames_since_init < 5 | IMM 의 P 가 크고 μ 가 prior 그대로일 시기 — IMM 결과 신뢰 X |
| (5) NaN 방어 | x 가 inf/nan | 한 프레임이라도 발산하면 그 frame 만 fallback (state 는 유지 — 다음 frame 회복 가능) |
| (6) forward roll | warm-up 끝난 정상 케이스 | imm.x (가중평균 상태) 로 horizon 외삽 |

### 4.6 `_roll_forward(state_x, fps, seconds)` — 미래 외삽

```python
def _roll_forward(state_x, fps, seconds):
    points = []
    current = state_x.copy()
    last_frame_offset = 0
    for t in sorted(seconds):
        frame_offset = max(1, round(t * fps))
        steps = frame_offset - last_frame_offset
        for _ in range(steps):
            current = ctrv_motion(current, dt=1.0)
        points.append(PredictedPoint(x=current[0], y=current[1], frame_offset=frame_offset))
        last_frame_offset = frame_offset
    return points
```

**왜 dt=1.0 으로 frame 단위 누적**:
- closed-form 으로 한 번에 (예: dt=30 for 1초 후) 계산하면 *1차 근사 오차* 가 큼 (회전이 컸을 때).
- frame 단위로 누적하면 30 step → 정확도 ↑.
- 비용: 30 step × O(1) = 무시 가능.

**왜 sorted(seconds)**:
- (0.25, 0.5, ...) 처럼 정렬돼 있다고 가정. 정렬 안 돼있으면 step 빼기 (`steps = frame_offset - last_frame_offset`) 가 음수 → 버그.
- 안전하게 매번 정렬.

### 4.7 `_cleanup_stale()` — TTL

```python
def _cleanup_stale(self):
    threshold = self._frame_counter - STALE_TTL_FRAMES
    stale = [tid for tid, s in self._states.items() if s.last_seen_frame < threshold]
    for tid in stale:
        del self._states[tid]
```

**왜 60 frame**: 30fps 기준 2초. occlusion / ID switch 복구 가능 시간 보장 + 메모리 누수 방지.

**왜 매 frame 안 하고 30 frame 마다** (CLEANUP_INTERVAL):
- 매 frame O(N) 순회 = 비용. 30 frame 마다면 *체감 지연 없이* 정리 가능.

---

## 5. `__init__.py` — factory

### 코드 길이: ~50줄

```python
def make_predictor(name: str) -> Predictor:
    normalized = name.strip().lower()
    if normalized == "linear":
        return LinearPredictor()
    if normalized == "imm":
        from .imm_predictor import IMMPredictor   # ← 지연 import
        return IMMPredictor()
    raise ValueError(f"Unknown predictor: {name!r}")
```

### 지연 import 의 의미

`linear` 만 쓰는 환경에서 *filterpy 가 없어도* import 통과. 이게 중요한 이유:

| 환경 | filterpy 있나? | linear 동작? | imm 동작? |
|------|---------------|-------------|----------|
| 운영 컨테이너 (재빌드 전) | ❌ | ✅ | ❌ ImportError |
| 운영 컨테이너 (재빌드 후) | ✅ | ✅ | ✅ |
| 로컬 (.venv 기본) | ❌ | ✅ | ❌ |
| 로컬 (.venv + pip install filterpy) | ✅ | ✅ | ✅ |

→ `PREDICTOR=linear` (기본) 인 모든 환경은 filterpy 없이도 정상 동작.

### case-insensitive + ValueError

`make_predictor("IMM")`, `make_predictor("  Linear  ")` 모두 OK (환경변수 손가락 실수 흡수).
`make_predictor("imm2")` 같은 오타는 silent fallback 안 함 → 명시적 ValueError. 환경변수 오타를 즉시 발견하기 위함.

---

## 6. 테스트 — 무엇이 무엇을 검증하나

### test_linear.py (7 케이스)
- `test_linear_wrap_matches_direct_call`: wrap == 직접 호출 (commit 1 의 핵심 invariant)
- `test_linear_below_min_speed_returns_empty`: 정지 트랙 → []
- `test_linear_custom_horizon`: seconds 인자로 horizon 변경 가능
- factory: case-insensitive / 미지원 이름 ValueError 등

### test_ctrv.py (17 케이스)
- 운동방정식 직접: 직진(x/y축), 1/4 원호 *정확한 위치*, 좌·우회전 부호 대칭, 원 한 바퀴 닫힘
- ω→0 분기: NaN 없음 + epsilon 경계 연속성 (점프 < 5 px)
- **Jacobian = 유한차분 수치 미분** (3 시나리오 parametrize) ← 부호 실수 자동 탐지
- 측정 함수 H 의 shape / 상수성
- EKF 1 사이클 NaN 없음

### test_imm.py (10 케이스)
- 시나리오: 직진/좌회전/우회전/가속 → predicted_path 의 방향 검증
- Warm-up: 첫 5 frame IMM ≡ Linear
- post-warmup: IMM 곡선이 linear 와 의미 있게 다름
- 엣지: 정지 트랙 [] / TTL cleanup / 다중 트랙 격리

---

## 7. 한 frame 의 데이터 흐름 (전체 그림)

```
RTSP frame (cv2 ndarray)
    │
    ▼
[server.py rtsp_loop]
    │
    ▼ run_tracking(frame, state)
[tracker.py]
    │  YOLO 검출 → BoT-SORT 추적 → vx,vy Kalman 평활화
    │
    ▼ list[Track]
[server.py _build_real_detection_frame]
    │
    │ for each forklift track:
    │   cx = bbox.x + bbox.width/2
    │   cy = bbox.y + bbox.height/2
    │
    ▼ PREDICTOR.predict(track_id, cx, cy, vx, vy, fps, seconds=(1.0, 2.0))
[nonlinear/__init__.py make_predictor()] (1회 실행, 모듈 초기화 시)
    │
    ▼ Predictor 인스턴스 (LinearPredictor 또는 IMMPredictor)
[nonlinear/linear_predictor.py 또는 nonlinear/imm_predictor.py]
    │
    │ LinearPredictor: compute_predicted_path() 직접 호출
    │ IMMPredictor:
    │   - track_id state 조회/초기화
    │   - state.imm.predict() + state.imm.update([cx, cy])
    │   - μ/P 안정화 검사
    │   - state.imm.x 로부터 ctrv_motion N step 누적
    │
    ▼ list[PredictedPoint]
[server.py]
    │
    │ track.predicted_path = list[PredictedPoint]
    ▼
DetectionFrame → backend WebSocket → frontend overlay
```

---

## 8. 자주 헷갈리는 의문 (FAQ)

### Q. IMM 인데 왜 *같은* ctrv_motion 을 모드 셋에서 다 쓰나?
모드의 차이는 운동방정식이 아니라 **noise 분포 (Q)**. CV 는 "v 가 변하면 안 됨", CA 는 "v 변해도 OK". 실제 trajectory 의 변화량과 각 모드의 noise budget 이 얼마나 맞느냐로 likelihood 가 결정됨. 자세히는 [27](27-filterpy-imm-ekf-api.md) §4.5.

### Q. 왜 filterpy `IMMEstimator.update(z)` 는 HJacobian/Hx 안 받나?
filterpy IMMEstimator 가 EKF/KalmanFilter 혼용 가능하게 설계됨 — 공통 분모인 `update(z)` 만 호출. EKF 의 추가 인자는 각 filter 가 *자체적으로* 채워야 함. 그래서 `_CTRVFilter.update()` 안에서 `kwargs.setdefault` 로 주입.

### Q. `_CTRVFilter` 의 `predict()` 의 `self.F = f_jac` 마지막 줄이 필요한가?
필요. 다음 update() 호출 시 부모 EKF.update() 가 self.F 를 참조할 수도 있음 (filterpy 내부 동작 안전망). 명시적으로 두는 게 안전.

### Q. 왜 PredictedPoint.frame_offset 은 1 이상의 정수인가?
[schemas.py:90](../../services/inference/schemas.py#L90) 의 Pydantic 스키마 제약: `frame_offset: int = Field(..., ge=1)`. 0 은 *현재* 라 의미 없음. 그래서 `_roll_forward` 의 `max(1, round(t * fps))` 가 안전망.

### Q. 정지 트랙은 빈 리스트만 반환하면 IMM state 가 영원히 안 생기는데, 다시 움직이면?
다음 frame 에 v_mag 가 임계값 넘으면 state 가 그때 처음 생김. 즉 *움직이기 시작한 시점* 부터 추적 시작. 정지 동안 누적된 history 가 없으므로 warm-up 5 frame 부터 다시 시작. 충분히 합리적.

### Q. μ 가 합성 데이터에선 CV 만 dominant 였는데 실 데이터에선 잘 변동함. 이건 우연?
우연 아님. 합성은 noise 0 → IMM 의 likelihood 가 거의 똑같음 → 사전 분포 (CV 0.6) 가 그대로 유지됨. 실 데이터는 BoT-SORT noise 가 mode likelihood 를 흔들어 dynamic. **이게 IMM 의 본 가치**.

### Q. 왜 ω 가 noise 만으로 회전으로 오인되지 않나?
- mu 의 변화는 likelihood 의 *연속된 증거* 가 쌓여야 함.
- 한두 frame 노이즈는 mixing 단계의 평활로 흡수됨.
- 게다가 warm-up 5 frame 은 무조건 linear fallback → 초기 발산 차단.

### Q. dt=1.0 인 이유 — 만약 fps 변동이 크면?
현재 BoT-SORT 가 frame 단위로 동작하므로 dt 단위가 frame. fps 자체는 horizon 계산 (`frame_offset = t * fps`) 에만 영향. dt 가 1 인 건 *한 step 이 한 frame* 이라는 약속.

### Q. forward roll 에서 fps=30 인 1초 외삽이면 ctrv_motion 30 번 호출인데 비용 괜찮나?
ctrv_motion 한 번 = O(1) numpy 연산 ~µs. horizon 10 점, 평균 30 frame_offset = 300 ctrv_motion 호출 = 1 ms 이하. 30fps 면 frame 당 33 ms 예산이라 충분.

---

## 9. 알면 좋은 (코드에는 없는) 디자인 결정

### 5d 통일 상태의 트레이드오프
- **장점**: IMM mixing 단순 (차원 호환), 코드 가독성 ↑.
- **단점**: CV 모드 입장에선 ω 컴포넌트가 *불필요한 변수*. 약간의 계산 낭비.
- 대안: filterpy 의 차원 변환 행렬 사용 → 복잡도 ↑. 우리 PoC 에선 5d 통일이 합리적.

### Q 값 튜닝의 어려움
- 실측에서 결정하는 게 정답이지만 사고 데이터 없음.
- 현재 값은 자율주행 책의 *transferable 권장값*. 실제 정합 보장 X.
- commit 4 의 evaluator (FDE 측정) 로 튜닝 가능. 또는 별도 튜닝 PR.

### IMM 의 한계
- 모드가 정의된 시나리오만 잡음. 예: 갑작스러운 *방향 전환 + 가속* 동시 (사람의 회피 행동) 는 CV+CA+CTRV 어느 것도 정확히 모델링 X.
- 모드 추가 가능 (CTRA — Constant Turn Rate and Acceleration) 하지만 cost ↑.
- LSTM/Transformer 가 잡을 패턴 — handoff §1.2 의 trade-off 분석 참고.

---

## 10. 관련 문서

- [27-filterpy-imm-ekf-api.md](27-filterpy-imm-ekf-api.md) — filterpy 의 클래스 의미.
- [28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md) — ω 변수 자체에 대한 깊은 설명.
- [19-kalman-filter.md](19-kalman-filter.md) — KF 기초 (이 글의 선수).
- [20-deepsort-deep-dive.md](20-deepsort-deep-dive.md) — BoT-SORT 가 vx/vy 를 만드는 방법.
- [22-ttc-risk-scoring.md](22-ttc-risk-scoring.md) — predicted_path 가 흘러갈 위험점수 계산.
- `handoff_nonlinear.md` — 설계 결정 요약 + 작업 단위 + 리스크 (gitignore).
