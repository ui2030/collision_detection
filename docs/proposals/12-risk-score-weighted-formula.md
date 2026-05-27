# 제안 12: Risk Score 가중치 공식 (TTC 중심, 거리·방향 보조)

> **상태**: ✅ **채택 완료** (2026-05-27) — [services/inference/risk.py](../../services/inference/risk.py) 가 본 공식을 단일 구현으로 채택. 이전 max 결합 (PR #66/#67/#71) 은 폐기.
>
> 대상 Phase: **Phase 3** — DeepSORT/IMM 트랙이 연결된 뒤 risk 평가 단계 교체
> 작성 목적: 기존 max 기반 [0,1] 스코어를 **0~100점 가중합** 으로 재설계 + PPT 발표 자료 기반
> 참고 파일: [services/inference/risk.py](../../services/inference/risk.py), [docs/learning/22-ttc-risk-scoring.md](../learning/22-ttc-risk-scoring.md), [docs/learning/23-ttc-risk-literature-basis.md](../learning/23-ttc-risk-literature-basis.md), [docs/adr/0003-ring-buffer-hysteresis-episode.md](../adr/0003-ring-buffer-hysteresis-episode.md)
>
> "왜 TTC 단독이 아닌 가중합인가" 의 학술 근거 (논문 인용) 는 별도 문서 [docs/learning/23-ttc-risk-literature-basis.md](../learning/23-ttc-risk-literature-basis.md) 에 정리.
>
> **구현 메모**: 본 제안의 [0, 100] 스케일은 코드에서 마지막에 /100 하여 0~1 로 환산 — CollisionAlert.risk schema (Field ge=0, le=1) / hysteresis (ADR 0003) / DB throttle / frontend 가 모두 0~1 전제이므로 호환 위해. §4-2 환산 표 (ON=0.6, OFF=0.3) 그대로 적용.

---

## 0. 요약

Risk Score 를 **0~100점** 으로 두고, 세 가지 부분 점수를 가중합한다.

```text
RS = clip(0.60 × S_TTC + 0.25 × S_dist + 0.15 × S_dir, 0, 100)
```

| 항목 | 가중치 | 의미 |
|------|------:|------|
| TTC  | 60%   | 충돌까지 남은 시간 (메인 지표) |
| 거리 | 25%   | 예측 궤적 간 최소 거리 (보조) |
| 방향 | 15%   | 서로 접근 중인지 (보조) |

TTC 가 가장 큰 영향력을 갖고, 거리와 방향은 **"TTC 만으로 놓칠 수 있는 근접 접근 상황"** 을 보완한다.

---

## 1. TTC 점수식 (S_TTC)

요구 조건:

```text
TTC ≤ 2초   → 100점
TTC = 3초   →  60점
TTC ≥ 5초   →   0점
```

이 조건을 만족하는 2차식:

```text
            ┌  100,                              t ≤ 2
S_TTC(t) =  │  (10/3)·t² − (170/3)·t + 200,     2 < t < 5
            └  0,                                t ≥ 5
```

값 표:

| TTC (초) | S_TTC |
|---------:|------:|
| 2        | 100   |
| 3        | 60    |
| 4        | 약 26.7 |
| 5        | 0     |

TTC 가 5초에서 2초로 가까워질수록 위험 점수가 **빠르게 커지는 형태** 다.

### 1-1. 보정 TTC

실제 운영에서는 시스템 지연을 빼고 계산한다.

```text
t = max(0, TTC_raw − system_delay)

system_delay = 카메라 지연
             + 추론 지연
             + 백엔드/프론트 전달 지연
             + 알림 반응 여유
```

초기 개발 단계에서는 `system_delay = 0` 으로 두고 시작한다. 현장 측정값이 나오는 시점에 env 로 주입한다 (예: `RISK_SYSTEM_DELAY_SEC`).

---

## 2. 거리 점수식 (S_dist)

픽셀 거리 자체보다 **정규화 거리** 를 쓴다.

```text
d = 사람과 지게차의 (현재 또는 예측) 궤적 간 최소 거리
R = 안전 거리 기준값
x = d / R
```

거리 점수:

```text
S_dist(d) = 100 · (1 − min(d/R, 1))²
```

값 표:

| d        | S_dist |
|---------:|-------:|
| 0        | 100    |
| R/2      | 25     |
| R 이상   | 0      |

가까워질수록 점수가 커지고, 특히 충돌 지점 부근에서 **2차 함수로 더 강하게** 올라간다.

### 2-1. d 산출 방식

권장 순서:

1. **예측 궤적 간 최소 거리** (1순위) — 칼만 / IMM 예측 trajectory 가 시간 t 동안 가장 가까워지는 거리
2. **현재 bbox 중심 거리** (폴백) — 예측이 불안정할 때

즉, 단순히 지금 가까운지가 아니라 **앞으로 지나갈 경로가 가까운지** 를 본다.

### 2-2. R 결정

R 은 객체 페어 종류에 따라 다르게 둔다.

| 페어              | 초기 R 후보 |
|-------------------|------------|
| 사람 ↔ 지게차     | 지게차 폭 × 2 (픽셀 기준) |
| 지게차 ↔ 지게차   | 지게차 폭 × 1.5 |
| 사람 ↔ 사람       | 사람 키 × 1 |

실측 캘리브레이션 (픽셀↔미터) 가 들어오면 미터 단위로 재정의한다.

---

## 3. 방향 점수식 (S_dir)

두 객체가 **서로 접근 중인지** 를 본다.

```text
r = worker_position - forklift_position      (상대 위치)
v = worker_velocity - forklift_velocity      (상대 속도)
```

거리가 줄어드는 방향이면 위험하다. `r · v` 가 음수면 접근 중.

방향 점수:

```text
S_dir = 100 · max(0, − (r · v) / (‖r‖ · ‖v‖))
```

해석:

| 상황                     | S_dir       |
|--------------------------|-------------|
| 서로 강하게 접근 중      | 100 점 근처 |
| 옆으로 지나감 (수직)     | 0 점 근처   |
| 서로 멀어지는 중         | 0 점        |

`‖r‖` 또는 `‖v‖` 가 0 이면 (정지 상태 등) `S_dir = 0` 으로 처리한다.

---

## 4. 최종 Risk Score

```text
RS = clip(0.60 · S_TTC + 0.25 · S_dist + 0.15 · S_dir, 0, 100)
```

### 4-1. 위험 단계 매핑

| Risk Score | 단계 | 프론트 표시 |
|-----------:|------|-------------|
| 0 ~ 29     | 정상 | 회색 / 표시 안 함 |
| 30 ~ 59    | 주의 | 노랑 |
| 60 ~ 79    | 경고 | 주황 |
| 80 ~ 100   | 위험 | 빨강 |

`TTC = 3초` → TTC 점수만 60점 → 거리·방향이 0이어도 **경고 시작점** 에 닿는다.
`TTC = 2초` → TTC 점수만 100점 → 다른 점수 무관하게 **위험** 단계.

### 4-2. 기존 [0,1] 임계값과의 환산

[ADR 0003](../adr/0003-ring-buffer-hysteresis-episode.md) 의 hysteresis 와 매핑하면:

| 기존 (0~1) | 신규 (0~100) | 의미 |
|-----------:|-------------:|------|
| ON  = 0.6  | ON  = 60     | episode 시작 |
| OFF = 0.3  | OFF = 30     | episode 종료 |

상수만 100배 스케일로 옮기면 기존 hysteresis 로직 재사용 가능.

---

## 5. 계산 예시

### 예시 A — 경고 단계

```text
입력:
  TTC = 3초     → S_TTC  = 60
  거리 점수      = 50
  방향 점수      = 80

계산:
  RS = 0.60 × 60 + 0.25 × 50 + 0.15 × 80
     = 36 + 12.5 + 12
     = 60.5

결과: 경고
```

### 예시 B — 주의 단계 (TTC 여유 있지만 가까움)

```text
입력:
  TTC = 5초     → S_TTC  = 0
  거리 점수      = 100
  방향 점수      = 100

계산:
  RS = 0.60 × 0 + 0.25 × 100 + 0.15 × 100
     = 40

결과: 주의
```

TTC 만 보면 안전(0점)이지만, **너무 가깝고 서로 접근 중** 이면 주의 알림은 뜬다. 현장 관제에서 자연스러운 동작이다.

### 예시 C — 정상 (옆으로 지나감)

```text
입력:
  TTC = 6초     → S_TTC  = 0
  거리 점수      = 30
  방향 점수      = 0    (수직 통과)

계산:
  RS = 0 + 7.5 + 0 = 7.5

결과: 정상
```

---

## 6. 기존 구현과의 차이

> 아래 표는 *제안 작성 시점 (2026-05-25)* 기준의 비교. 2026-05-27 본 제안 채택 후 "신규" 컬럼이 [services/inference/risk.py](../../services/inference/risk.py) 의 단일 구현이 됨.

| 항목 | 이전 (PR #66/#67/#71, 폐기) | 현재 (본 제안 채택) |
|------|------|------|
| 스케일 | [0, 1] | [0, 100] |
| 결합 방식 | `max(TTC risk, proximity risk)` | 가중합 (60/25/15) |
| TTC 매핑 | 선형 (`TTC_CRITICAL=2 ~ TTC_WARNING=5`) | 2차식 (2초→100, 3초→60, 5초→0) |
| 거리 점수 | 선형 ratio (`PROX_DANGER=1.0 / WARNING=3.0`) | 2차식 `(1 − d/R)²` |
| 방향 고려 | 없음 (TTC 내부에 암묵적) | 명시적 코사인 항 추가 |
| 알림 임계 | `ALERT_THRESHOLD=0.3` 단일 | 4단계 (정상/주의/경고/위험) |

### 6-1. 교체 범위

- [services/inference/risk.py](../../services/inference/risk.py) — `ttc_to_risk()`, `proximity_risk()`, `evaluate_pair()` 재작성 (채택 시점에 `ttc_score`, `dist_score`, `dir_score`, `_combined_risk`, `evaluate_pair` 로 정리됨)
- 알림 임계값 상수 → 100점 스케일로 환산 (ON=60, OFF=30)
- 프론트 — 4단계 배지 매핑 ([docs/api-contract/alert-history-table.md](../api-contract/alert-history-table.md) 의 severity → label 매핑 갱신)

---

## 7. 튜닝 파라미터 (env 후보)

| 변수 | 기본값 | 의미 |
|------|-------:|------|
| `RISK_WEIGHT_TTC`         | 0.60 | TTC 가중치 |
| `RISK_WEIGHT_DIST`        | 0.25 | 거리 가중치 |
| `RISK_WEIGHT_DIR`         | 0.15 | 방향 가중치 |
| `RISK_TTC_CRITICAL_SEC`   | 2.0  | TTC 100점 기준 |
| `RISK_TTC_SAFE_SEC`       | 5.0  | TTC 0점 기준 |
| `RISK_SYSTEM_DELAY_SEC`   | 0.0  | 시스템 지연 보정 |
| `RISK_SAFE_DISTANCE_PX`   | (페어별) | 안전 거리 R |
| `RISK_ALERT_THRESHOLD_ON` | 60   | episode 시작 임계 |
| `RISK_ALERT_THRESHOLD_OFF`| 30   | episode 종료 임계 |

가중치 3개의 합은 1.0 으로 고정 (검증 어서션 필요).

---

## 8. 향후 작업

1. **system_delay 현장 측정** — 카메라 → 추론 → 백엔드 → 프론트 → 알림까지 end-to-end 측정
2. **픽셀 ↔ 미터 캘리브레이션** — R 값을 미터 단위로 정의 가능하게
3. **IMM 예측 신뢰도 반영** — covariance 가 큰 트랙은 risk 가중치 감쇠
4. **임계값 튜닝 SOP** — 실제 사고 / near-miss 데이터로 60·30 조정 절차 문서화
5. **FP/FN 분석 플레이북** — 오탐/미탐 리뷰 → 가중치 피드백 루프

---

## 9. 문서 요약 (PPT 인용용)

> Risk Score 는 TTC, 예측 궤적 간 거리, 접근 방향성을 결합해 0~100점으로 산출한다. TTC 는 충돌까지 남은 시간을 직접 반영하므로 가장 높은 가중치인 60%를 부여한다. 거리 점수는 사람과 지게차의 예측 궤적 간 최소 거리가 가까울수록 2차 함수 형태로 증가하도록 설계한다. 방향 점수는 두 객체가 서로 접근 중인지 여부를 상대 위치 벡터와 상대 속도 벡터의 내적으로 계산한다. 초기 TTC 기준은 2초/5초를 사용하되, 실제 운영 환경에서는 카메라 지연, 추론 지연, 지게차 속도, 제동거리, 작업자 반응시간을 측정해 현장별로 보정한다.
