# 22. TTC 계산 + 위험도 스코어링

> **목적**: TTC(Time-to-Collision) 계산 원리 + 실전 구현 + 면접 준비
> **배경**: DeepSORT로 얻은 속도(vx, vy)를 이용해 충돌 예측

---

## 1. TTC란

**Time-to-Collision**: 현재 속도와 방향을 유지할 때 두 객체가 충돌하기까지 남은 시간(초).

```
TTC가 작다(→0초) : 충돌 직전, 즉각 경보
TTC가 크다(→∞)  : 같은 방향으로 나란히 이동 중, 안전
TTC = None       : 서로 멀어지는 방향, 충돌 궤적 없음
```

---

## 2. 왜 TTC 계산이 필요한가?

```
단순 거리만으로 위험 판단하면?

  상황 A: 두 사람이 1m 거리에 있지만 서로 반대 방향으로 걸어감
           → 거리=짧음 → 위험? → 실제로는 안전

  상황 B: 두 사람이 10m 거리에 있지만 시속 30km로 정면 충돌 중
           → 거리=멀어 보임 → 안전? → 실제로는 0.3초 후 충돌

TTC는 "속도와 방향까지 고려한 충돌 예측" → 훨씬 정확
```

---

## 3. 1D TTC (단순 직선 모델)

```python
def ttc_1d(pos1: float, pos2: float, vel1: float, vel2: float) -> float | None:
    """
    같은 축(x 또는 y) 위의 두 객체 TTC 계산.

    pos1, pos2 : 위치 (픽셀)
    vel1, vel2 : 속도 (픽셀/프레임, 방향 포함 — 오른쪽/아래가 양수)
    반환       : TTC (프레임 단위). None이면 충돌 없음.

    원리:
      상대 속도 = vel2 - vel1  (vel1 기준으로 vel2가 얼마나 빠른가)
      상대 위치 = pos2 - pos1

      접근 중 조건: 상대 속도와 상대 위치가 반대 부호
        pos2 > pos1 (오른쪽에 있음) + rel_vel < 0 (가까워지는 중) → 접근

      TTC = |상대 위치| / |상대 속도|
    """
    rel_vel = vel2 - vel1     # 상대 속도
    rel_pos = pos2 - pos1     # 상대 위치

    # 같은 부호 = 멀어지거나 같은 방향
    if rel_vel * rel_pos >= 0:
        return None           # 충돌 없음

    return abs(rel_pos / rel_vel)   # 단위: 프레임


# 예시:
# A: pos=100, vel=+10 (오른쪽으로 이동)
# B: pos=400, vel=-15 (왼쪽으로 이동 = A에게 접근)
#
# rel_vel = -15 - 10 = -25 (A 기준 B가 왼쪽으로, 즉 접근)
# rel_pos = 400 - 100 = 300 (B가 오른쪽에 있음)
# rel_vel × rel_pos = -25 × 300 = -7500 < 0 → 접근 중
# TTC = 300 / 25 = 12 프레임

ttc = ttc_1d(100, 400, 10, -15)
print(ttc)   # 12.0 프레임
```

---

## 4. 2D TTC (실제 사용 — 이차방정식)

### 수식 유도

```
두 객체의 상대 위치와 속도:
  상대 위치 벡터: p = (dx, dy) = (cx2-cx1, cy2-cy1)
  상대 속도 벡터: v = (dvx, dvy) = (vx2-vx1, vy2-vy1)

t초(프레임) 후 상대 위치:
  p(t) = p + v×t = (dx + dvx×t, dy + dvy×t)

충돌 조건: 두 객체 간 거리 ≤ 충돌 반경 r
  |p(t)|² ≤ r²
  (dx + dvx×t)² + (dy + dvy×t)² = r²

전개:
  (dvx² + dvy²)×t² + 2×(dx×dvx + dy×dvy)×t + (dx² + dy² - r²) = 0
   ──────────────    ──────────────────────────   ────────────────
        a                       b                        c

→ at² + bt + c = 0 이차방정식!

판별식 D = b² - 4ac
  D < 0: 실근 없음 → 충돌 반경에 도달하지 않음
  D ≥ 0: t1, t2 두 근 → 양수 중 최솟값이 충돌 시점
```

### 구현

```python
import math


def ttc_2d(
    cx1: float, cy1: float, vx1: float, vy1: float,
    cx2: float, cy2: float, vx2: float, vy2: float,
    collision_radius: float = 80.0,
) -> float | None:
    """
    2D TTC 계산 (이차방정식 기반).

    Parameters
    ----------
    cx1, cy1 : 객체 1 중심 좌표 (픽셀)
    vx1, vy1 : 객체 1 속도 (픽셀/프레임, 칼만 필터에서 추출)
    cx2, cy2 : 객체 2 중심 좌표
    vx2, vy2 : 객체 2 속도
    collision_radius : 이 거리(픽셀) 이하면 충돌. 보통 두 bbox 반지름 합.

    Returns
    -------
    float : TTC (프레임 단위). / fps 하면 초.
    None  : 충돌 궤적 없음 (멀어지거나 스치는 경우).
    """
    dx  = cx2 - cx1     # 상대 위치
    dy  = cy2 - cy1
    dvx = vx2 - vx1     # 상대 속도
    dvy = vy2 - vy1

    dist = math.hypot(dx, dy)
    if dist <= collision_radius:
        return 0.0       # 이미 충돌 반경 내

    # 이차방정식 계수
    a = dvx**2 + dvy**2
    b = 2 * (dx * dvx + dy * dvy)
    c = dx**2 + dy**2 - collision_radius**2

    if a < 1e-6:
        # 상대 속도 거의 0 → 정지 상태 (거리 기반 risk로 보완)
        return None

    discriminant = b**2 - 4 * a * c
    if discriminant < 0:
        return None      # 허근 → 궤적이 충돌 반경에 도달 안 함

    sqrt_d = math.sqrt(discriminant)
    t1 = (-b - sqrt_d) / (2 * a)   # 먼저 진입하는 시점
    t2 = (-b + sqrt_d) / (2 * a)   # 나중에 빠져나오는 시점

    # 양의 시간 중 가장 가까운 충돌 시점 선택
    positives = [t for t in (t1, t2) if t > 0]
    if not positives:
        return None   # 과거에 교차했거나 이미 지남

    return min(positives)   # 단위: 프레임


# 사용 예시
FPS = 30

ttc_frames = ttc_2d(
    cx1=200, cy1=300, vx1=12, vy1=0,     # 오른쪽으로 이동
    cx2=800, cy2=300, vx2=-15, vy2=0,    # 왼쪽으로 이동
    collision_radius=60,
)

if ttc_frames is not None:
    ttc_sec = ttc_frames / FPS
    print(f"충돌까지 {ttc_sec:.2f}초")
else:
    print("충돌 없음")
```

---

## 5. TTC 기반 Risk Score

```python
def ttc_to_risk(
    ttc_seconds: float | None,
    ttc_critical: float = 2.0,   # 이 미만 = 즉시 위험
    ttc_warning: float = 5.0,    # 이 미만 = 경고 시작
) -> float:
    """
    TTC → 0~1 위험도 변환.

    None 또는 음수 → 0.0 (충돌 없음, 안전)
    ttc < ttc_critical = 2초 → 1.0 (즉각 위험)
    ttc_critical ~ ttc_warning = 2~5초 → 0.6~1.0 선형 보간
    ttc > ttc_warning = 5초 이상 → 0.0 (안전)
    """
    if ttc_seconds is None or ttc_seconds < 0:
        return 0.0
    if ttc_seconds < ttc_critical:
        return 1.0
    if ttc_seconds < ttc_warning:
        # 5초 → 2초로 갈수록 0.6에서 1.0으로 선형 증가
        ratio = (ttc_warning - ttc_seconds) / (ttc_warning - ttc_critical)
        return round(0.6 + 0.4 * ratio, 4)
    return 0.0


# 예시 확인:
print(ttc_to_risk(1.5))   # 1.0 (2초 미만 = 즉시 위험)
print(ttc_to_risk(3.5))   # 0.8 (2~5초 사이)
print(ttc_to_risk(6.0))   # 0.0 (5초 이상 = 안전)
print(ttc_to_risk(None))  # 0.0 (충돌 없음)
```

---

## 6. 거리 기반 Risk (TTC 보완용)

```
TTC의 한계:
  상대 속도가 0이면 TTC = None → risk = 0.0
  → 지게차와 사람이 50cm 앞에서 정지해 있어도 "안전"으로 판단

  실제로는 매우 가까우면 위험!
  → 거리 기반 risk 병행
```

```python
def proximity_risk(
    dist_px: float,
    danger_dist: float = 100.0,    # 이 거리 미만 = 위험
    warning_dist: float = 300.0,   # 이 거리 미만 = 경고 시작
) -> float:
    """
    두 객체 중심 거리(픽셀) → 위험도.

    dist_px < danger_dist  → 1.0
    danger_dist ~ warning_dist → 선형 보간 0~1
    dist_px > warning_dist → 0.0
    """
    if dist_px < danger_dist:
        return 1.0
    if dist_px < warning_dist:
        return round((warning_dist - dist_px) / (warning_dist - danger_dist), 4)
    return 0.0
```

---

## 7. 최종 통합 Risk

```python
import math


def combined_risk(
    cx1: float, cy1: float, vx1: float, vy1: float,
    cx2: float, cy2: float, vx2: float, vy2: float,
    fps: float = 30.0,
    collision_radius: float = 80.0,
) -> tuple[float, float | None]:
    """
    TTC risk + 거리 risk 통합.

    Returns
    -------
    (risk: float, ttc_seconds: float | None)
    """
    dist = math.hypot(cx2 - cx1, cy2 - cy1)

    ttc_frames = ttc_2d(cx1, cy1, vx1, vy1, cx2, cy2, vx2, vy2, collision_radius)
    ttc_sec = ttc_frames / fps if ttc_frames is not None else None

    r_ttc   = ttc_to_risk(ttc_sec)
    r_prox  = proximity_risk(dist)

    # 어느 하나라도 위험하면 전체 위험
    final = max(r_ttc, r_prox)

    return round(final, 4), ttc_sec
```

---

## 8. collision_radius 설정 방법

```python
# 방법 1: bbox 반지름 합산
def get_collision_radius(bbox1, bbox2):
    """
    두 bbox의 반지름(대각선 절반) 합.
    두 중심이 이 거리 이하면 bbox가 겹치기 시작.
    """
    def radius(b):
        x1, y1, x2, y2 = b
        return math.hypot(x2-x1, y2-y1) / 2

    return radius(bbox1) + radius(bbox2)

# 예:
# 사람 bbox: 70×150px → 대각선 ≈ 165px → 반지름 ≈ 82px
# 지게차: 200×160px → 대각선 ≈ 256px → 반지름 ≈ 128px
# collision_radius = 82 + 128 = 210px

# 방법 2: 고정값으로 시작
# 실제 데이터 없을 때: 80~150px로 시작 → 실험으로 조정
```

---

## 9. 예측 궤적 시각화 (predicted_path)

```python
def predicted_path(
    cx: float, cy: float,
    vx: float, vy: float,
    n_frames: int = 15,
    step: int = 3,
) -> list[dict]:
    """
    현재 위치/속도로 미래 궤적 예측 (선형 외삽).

    n_frames : 몇 프레임 앞까지 예측할지
    step     : 몇 프레임 간격으로 점을 찍을지
    """
    return [
        {
            "x": round(cx + vx * offset, 1),
            "y": round(cy + vy * offset, 1),
            "frame_offset": offset,
        }
        for offset in range(step, n_frames + 1, step)
    ]

# 예시:
# cx=100, cy=200, vx=10, vy=5, n_frames=15, step=3
# → 3프레임 후: (130, 215)
# → 6프레임 후: (160, 230)
# → ... → 15프레임 후: (250, 275)
```

---

## 10. Hysteresis와의 연결

```
TTC + 거리로 계산된 risk가 Hysteresis 상태머신에 들어감

risk ≥ 0.6 (ALERT_THRESHOLD_ON)  → 에피소드 시작 (episode_id 발급)
risk < 0.3 (ALERT_THRESHOLD_OFF) → 에피소드 종료 (ring_buffer 저장)

왜 ON/OFF 두 임계값?:
  단일 임계값(예 0.5)이면 risk가 0.49 ↔ 0.51 왔다갔다할 때
  에피소드가 수십 번 시작/종료 반복 (chattering)
  → 0.6 이상에서만 시작, 0.3 아래에서만 종료 → 한번 켜지면 확실히 꺼질 때만 끄기
```

---

## 11. 임계값 튜닝 가이드

| 파라미터 | 기본값 | 낮추면 | 높이면 |
|----------|--------|--------|--------|
| `collision_radius` | 80px | 충돌 감지 늦음 | 오경보↑ |
| `ttc_critical` | 2.0s | 경보 늦음 | 오경보↑ |
| `ttc_warning` | 5.0s | 경보 영역 좁음 | 경보 너무 자주 |
| `danger_dist` | 100px | 근접 감지 못함 | 오경보↑ |
| `ALERT_THRESHOLD_ON` | 0.6 | 에피소드 과다 | 에피소드 과소 |

**실제 튜닝 순서**:
1. 실제 사고/아차사고 영상 수집
2. 각 사건의 TTC, 거리 분포 분석
3. Precision-Recall 곡선 그려서 최적 임계값 선택
4. 운영하면서 FP(오경보), FN(미경보) 사례 모니터링

---

## 12. 선형 예측의 한계와 향후 고도화

### 현재 Phase 3: 선형 외삽

```
미래 위치 = 현재 위치 + velocity × frame_offset
```

**장점**: 구현 단순, TTC가 이차방정식으로 닫힌 해

**한계**:
- 직선 이동 가정 → 커브, 급브레이크 반영 불가
- 갑작스러운 방향 전환 예측 불가능

### 향후 고도화 옵션

| 방법 | 설명 | 난이도 |
|------|------|--------|
| 등속 원운동 | 각속도 추가, 커브 예측 | 보통 |
| Constant Acceleration | 칼만 상태에 ax, ay 추가 | 보통 |
| LSTM | 과거 N프레임 → 미래 예측 | 높음 |
| Social Force Model | 다른 객체와 상호작용 | 높음 |

→ Phase 3는 선형으로 시작, 실제 데이터 분석 후 결정

---

## 13. 면접 Q&A

**Q1. TTC가 None이 되는 3가지 경우는?**

> 1. 서로 멀어지는 방향 (상대 속도와 위치가 같은 부호)
> 2. 궤적이 충돌 반경에 도달 안 함 (판별식 D < 0)
> 3. 상대 속도 ≈ 0 (정지 또는 같은 속도로 나란히 이동)

**Q2. 이차방정식으로 TTC를 구하는 원리?**

> 상대 위치 p(t) = p₀ + v×t 의 크기가 r이 되는 시점 t를 구함.
> |p(t)|² = r² → at² + bt + c = 0 형태로 정리.
> 판별식 D ≥ 0이면 두 근 중 양수 최솟값이 첫 충돌 시점.

**Q3. TTC만으로 위험도를 판단하지 않는 이유?**

> 상대 속도가 0이면 TTC=None → 두 객체가 바짝 붙어 정지해 있어도 risk=0.
> 거리 기반 proximity_risk를 병행해서 정지 상태 근접도 포착.

**Q4. collision_radius를 어떻게 설정하나?**

> 두 객체 bbox의 반지름(대각선/2) 합산.
> 또는 고정값(80~150px)으로 시작 → 실제 사고 영상 보면서 조정.

**Q5. 선형 예측의 한계와 대안?**

> 한계: 직선 이동 가정 → 커브, 급브레이크 반영 불가.
> Phase 3 대안: 선형으로 시작 후 데이터 수집 → LSTM 또는 가속도 칼만 고려.

---

## 14. 암기 요약

```
TTC = 충돌까지 남은 시간 (프레임 단위 / fps = 초)
  None   → 충돌 없는 궤적
  0.0    → 이미 충돌 반경 내

2D TTC 이차방정식:
  a = |Δv|²  = dvx² + dvy²
  b = 2×(Δp·Δv) = 2×(dx×dvx + dy×dvy)
  c = |Δp|² - r² = dx²+dy² - r²
  D = b² - 4ac → D<0이면 충돌 없음
  t = (-b - √D) / 2a → 첫 충돌 시점

Risk = max(ttc_risk, proximity_risk)
  ttc < 2s   → 1.0
  dist < 100px → 1.0

Hysteresis: ON=0.6, OFF=0.3, merge_gap=5s
  → chattering 방지 + 중복 에피소드 억제
```

---

## 15. 셀프 테스트

- [ ] TTC=None이 되는 3가지 상황
- [ ] 이차방정식 계수 a, b, c 유도하기
- [ ] proximity_risk가 필요한 이유
- [ ] collision_radius를 bbox에서 계산하는 공식
- [ ] ttc_critical=2s, ttc_warning=5s 기준으로 TTC=3.5초의 risk 계산
- [ ] Hysteresis ON/OFF 이중 임계값이 필요한 이유
- [ ] 선형 예측이 실패하는 상황 2가지
