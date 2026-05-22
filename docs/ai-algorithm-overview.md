# AI 모델·알고리즘 개요 (장표용)

> 용도: PPT 장표 작성자에게 전달하기 위한 AI 파이프라인 설명서.
> 코드 디테일보다 **단계 / 입력 / 출력 / 사용 기법** 위주로 정리.
> 실제 구현은 [services/inference/](../services/inference/) 참고.

---

## 1. 한눈에 보는 전체 흐름

```mermaid
flowchart LR
    A["1. 영상 입력<br/>(RTSP)"] --> B["2. 객체 검출<br/>(YOLO)"]
    B --> C["3. 객체 추적<br/>(BoT-SORT)"]
    C --> D["4. 미래 예측<br/>(등속 외삽)"]
    D --> E["5. 위험 평가<br/>(TTC)"]
```

| 단계         | 역할 한 줄                 | 출력                        |
| ------------ | -------------------------- | --------------------------- |
| 1. 영상 입력 | 카메라에서 프레임 가져오기 | 프레임 (numpy)              |
| 2. 객체 검출 | "무엇이 있는가"            | 박스 좌표 + 클래스 + 신뢰도 |
| 3. 객체 추적 | "동일 객체 연속 추적"      | track_id + 속도 (vx, vy)    |
| 4. 미래 예측 | "어디로 갈까"              | 1~2초 후 좌표               |
| 5. 위험 평가 | "위험한가"                 | risk_score + CollisionAlert |

각 단계는 독립적으로 갈아끼울 수 있도록 모듈화돼 있음 (예: YOLO → 다른 검출기, BoT-SORT → ByteTrack 등).

---

## 2. 단계별 설명

### 단계 1. 영상 입력 (RTSP 스트림)

| 항목 | 내용                                                             |
| ---- | ---------------------------------------------------------------- |
| 입력 | CCTV / 카메라 RTSP URL                                           |
| 출력 | 단일 프레임 (numpy ndarray, BGR)                                 |
| 핵심 | "최신 1프레임만 유지" 패턴 — 큐 대신 슬롯 1개 (메모리 폭주 방지) |

산업현장 CCTV 를 가정하므로 **고정 카메라**. 카메라가 움직이지 않는다는 전제는 이후 단계의 알고리즘 선택(BoT-SORT 의 GMC off 등)에 영향을 줌.

---

### 단계 2. 객체 검출 (YOLO)

**역할**: "이 프레임에 무엇이, 어디에 있는가" 를 한 번에 답하기.

| 항목   | 내용                                                       |
| ------ | ---------------------------------------------------------- |
| 모델   | YOLO (One-stage object detector, 자체 학습 `best.pt`)      |
| 클래스 | `forklift` (지게차), `person` (사람) — 2-class             |
| 출력   | 박스 좌표 `(x1, y1, x2, y2)` + 클래스 + 신뢰도(confidence) |

#### YOLO 내부 흐름 (장표용 도식)

> One-stage detector — Backbone(특징 추출) → Neck(다중 스케일 융합) → Head(박스/클래스 회귀) → NMS(중복 제거) 의 4 블록을 한 번의 forward pass 로 통과.

```mermaid
flowchart LR
    F["프레임<br/>BGR ndarray"] --> BB["Backbone<br/>(CSPDarknet)<br/>특징 추출"]
    BB --> NK["Neck<br/>(PAN-FPN)<br/>다중 스케일 융합"]
    NK --> HD["Head<br/>박스 + 클래스 + conf 회귀"]
    HD --> NMS["NMS<br/>(IoU 0.45)<br/>중복 박스 제거"]
    NMS --> SP{"confidence<br/>분류"}
    SP -->|"≥ 0.3 (track_high_thresh)"| HI["high-conf 박스<br/>→ BoT-SORT First Association"]
    SP -->|"< 0.3"| LO["low-conf 박스<br/>→ BoT-SORT Second Association"]
```

- **Backbone (CSPDarknet)** — 입력 프레임에서 저/중/고 수준 특징 맵 추출.
- **Neck (PAN-FPN)** — 다중 해상도 특징 맵을 결합 → 작은 객체부터 큰 객체까지 동시 처리.
- **Head** — 각 격자 셀에서 박스 좌표 + 클래스 확률 + objectness(confidence) 를 회귀.
- **NMS (Non-Max Suppression)** — 같은 객체에 겹치는 박스를 IoU 임계값(0.45) 으로 제거.
- **Confidence 분기** — NMS 통과 박스를 high/low 두 묶음으로 나눠 BoT-SORT 의 1차/2차 Association 으로 각각 공급 (ByteTrack 계열 입력 형태).

#### 알고리즘 관점 핵심

- **One-stage** detector — 한 번의 forward pass 로 "위치 + 클래스" 동시 예측 (R-CNN 계열의 2-stage 대비 빠름, 실시간 적합).
- **Anchor / Grid 기반** — 이미지를 격자로 나눠 각 셀에서 박스 후보 회귀.
- **NMS (Non-Max Suppression)** — 같은 객체에 중복 박스가 잡힐 때 IoU 임계값(0.45) 으로 제거.
- **Confidence threshold = 0.1 (의도적으로 낮춤)** — 약한 검출도 일단 받음. _진짜/가짜_ 의 최종 판단은 뒷단(추적기 + 화이트리스트)에서.

#### 우리 프로젝트에서의 적용

- 지게차·사람 두 객체만 검출하면 충분 (충돌 대상이 이 둘).
- 검출 임계값을 낮게 두는 대신 **추적 단계에서 한 번 더 거름** — 가림(occlusion) 상황에서 끊김을 줄이는 트레이드오프.

---

### 단계 3. 객체 추적 (BoT-SORT)

**역할**: 매 프레임 따로따로 잡힌 박스들을 _같은 객체_ 끼리 묶어 ID 부여. 추가로 속도를 추정.

| 항목      | 내용                                                                                    |
| --------- | --------------------------------------------------------------------------------------- |
| 알고리즘  | BoT-SORT (ByteTrack 계열의 향상판)                                                      |
| 핵심 기법 | Kalman Filter + Hungarian Algorithm (IoU 매칭) + 2단계 Association (+ 옵션: Re-ID, GMC) |
| 출력      | `track_id` (객체 고유 번호) + Kalman state `(cx, cy, w, h, vx, vy, vw, vh)`             |

#### BoT-SORT 내부 흐름 (장표용 도식)

> 검출(Detector) → 매칭(Association) → 관리(Tracklets Management) 의 3 블록 구조.
> 원 논문 Figure 6 의 구조를 우리 프로젝트 표기로 정리.

```mermaid
flowchart TB
    Frame["video frame"] --> Det["Detector<br/>YOLO (best.pt, 2-class)"]
    Frame -.->|고정 카메라 → 비활성| GMC["Estimate Camera Motion<br/>(gmc_method = none)"]

    Det -->|high-conf 검출| First["First Association<br/>Hungarian + IoU<br/>(옵션: Re-ID 가중 결합)"]
    Det -->|low-conf 검출| Second["Second Association<br/>Hungarian + IoU"]

    TS[("Tracklet State<br/>이전 프레임")] --> KF["Predicted BB<br/>Kalman Filter prediction"]
    GMC --> KF
    KF -->|예측 박스 공급| First

    First -->|matched| Mgmt
    First -->|unmatched track| Second

    Second -->|matched| Mgmt["Tracklets Management<br/>• Kalman 상태 갱신<br/>• Appearance 갱신 (옵션)<br/>• 신규 트랙 생성<br/>• Kill inactive (30f)<br/>• Tracked ↔ Lost 전환"]
    Second -->|still unmatched| Lost["Lost 전환<br/>(track_buffer 동안 Kalman 만으로 보존)"]

    Mgmt --> TS
    Lost --> TS
```

#### Process (4 단계 요약)

1. **YOLO 가 객체 탐지** — 프레임 안에 무엇이 어디 있는지 박스 + confidence 출력.
2. **Confidence 에 따라 박스를 두 그룹으로 분리** — 높은 신뢰도(high-conf) vs 낮은 신뢰도(low-conf).
3. **Kalman Filter 로 다음 위치 예측** — 이전 트랙의 위치·속도로 이번 프레임 예상 박스 계산.
4. **안정적 ID 기반 추적 수행** — Hungarian Algorithm 으로 예측 박스 ↔ 검출 박스를 2단계로 매칭, ID 유지.

#### 블록별 알고리즘 해설

- **Detector (YOLO)** — 단계 2 에서 나온 박스를 _confidence 기준으로 high/low 두 묶음_ 으로 나눠 추적기로 보냄. ByteTrack 계열의 핵심 입력 형태.
- **Predicted BB (Kalman Filter)** — 트랙의 상태 `(cx, cy, w, h, vx, vy, vw, vh)` 를 등속 가정으로 한 프레임 진행 → 이번 프레임의 _예상 위치_ 박스 생성. "이번 프레임에 객체가 있어야 할 자리".
- **First Association** — _high-conf 검출 박스_ 와 _예측 박스_ 를 **Hungarian Algorithm** 으로 1:1 최적 매칭 (비용 = 1 − IoU). 옵션으로 Re-ID(외관 유사도)를 IoU 와 가중 결합(fused IoU & ReID) 가능.
- **Second Association** — 1차에서 매칭 못 한 트랙과 _low-conf 검출 박스_ 를 같은 방식으로 한 번 더 매칭. → 약한 검출도 살려서 **가림 상황에서 ID 끊김 감소** (ByteTrack 의 핵심 아이디어).
- **Tracklets Management** — 매칭 결과에 따라 트랙 상태 갱신:
  - _Matched_ → Kalman state 업데이트 + (옵션) appearance 업데이트.
  - _Unmatched detection_ → 신규 트랙 생성 (new tracklet).
  - _Unmatched tracklet_ → "lost" 상태로 전환, `track_buffer` 동안 Kalman 만으로 위치 유지.
  - _Lost 가 N 프레임 (우리 설정: 30f) 동안 다시 매칭 안 되면_ → 트랙 삭제 (kill inactive).
- **Estimate Camera Motion (GMC, 옵션)** — 카메라가 움직이면 이전 프레임의 예측 박스 좌표가 어긋남. Global Motion Compensation 으로 카메라 이동을 보정해 예측 박스를 정렬. _우리는 고정 CCTV 라 끔_ (`gmc_method: none`).
- **Deep Appearance / Re-ID (옵션)** — 매칭 단계에서 IoU 만으로 부족할 때 외관 임베딩으로 보조. _우리는 추가 모델 의존성 줄이려고 끔_ (`with_reid: False`). 가림 빈도 높아지면 켜는 게 후보.

#### 왜 Kalman Filter 인가

- 객체의 움직임이 _짧은 시간 안에는 선형_ 이라고 가정 (실제로 산업현장 지게차/사람 움직임은 이 가정에 잘 맞음).
- 위치 + 속도를 확률적으로 추정 → **검출이 한두 프레임 빠져도** 위치 보간이 가능 → 가림 복원.
- 우리는 Kalman state 에서 `vx, vy` 를 꺼내 **다음 단계(외삽)에 그대로 사용**.

#### 왜 Hungarian Algorithm 인가

- "예측 박스 N 개 vs 검출 박스 M 개" 의 **1:1 최적 매칭** 문제 → 할당 문제(Assignment Problem).
- 비용 행렬 (cost matrix) = `1 − IoU` (또는 Re-ID 거리 결합) → Hungarian 으로 전체 비용 최소화하는 매칭 한 번에 산출.
- 그리디 매칭보다 안정적이고 결정적(deterministic) — 같은 입력에 항상 같은 결과.

#### 우리 프로젝트 튜닝 포인트

| 설정                | 값              | 이유                                                                             |
| ------------------- | --------------- | -------------------------------------------------------------------------------- |
| `with_reid`         | False           | 외관 비교(Re-ID) 미사용. 추가 모델 의존성 없음, 사실상 ByteTrack 수준 단순 모드. |
| `gmc_method`        | none            | 카메라가 고정이라 Global Motion Compensation 불필요.                             |
| `track_buffer`      | 30 frame (~1초) | 가림 1초 정도까지는 ID 유지. 길게 하면 ghost 박스가 오래 남음.                   |
| `track_high_thresh` | 0.3             | First Association 통과 신뢰도 하한. 낮춰서 가림 직후도 받음.                     |
| `new_track_thresh`  | 0.4             | 신규 ID 부여 문턱. 너무 낮으면 오탐 ID 가 많아짐.                                |

#### "신뢰도 화이트리스트" 패턴 (우리 자체 추가 로직)

YOLO 임계값을 낮춰 약한 검출까지 받으면 오탐(false positive)이 늘어남. 그래서 추적 결과에 한 겹 게이트를 더 둠:

- **한 번이라도 conf ≥ 0.6 통과한 track ID** → "신뢰 객체" 로 등록.
- 등록된 ID 는 이후 약한 검출도 통과 (가림 후 복원).
- 등록 안 된 ID 의 약한 검출은 즉시 차단 (오탐 방지).

→ 결과: **가림에는 강하면서 오탐은 적은** 추적기.

---

### 단계 4. 미래 위치 예측 (외삽, Extrapolation)

**역할**: 현재 위치와 속도로 _1~2초 후 어디에 있을지_ 추정.

| 항목     | 내용                                                                     |
| -------- | ------------------------------------------------------------------------ |
| 알고리즘 | 등속 직선 외삽 (Linear extrapolation, 가장 단순한 모델)                  |
| 입력     | 현재 위치 `(cx, cy)` + 속도 `(vx, vy)` (BoT-SORT Kalman state 에서 추출) |
| 출력     | 1초 후 / 2초 후 예상 좌표 `(x, y)` 리스트                                |

#### 수식 (장표용)

```
future_x = cx + vx × frame_offset
future_y = cy + vy × frame_offset
   (frame_offset = 예측 초 × fps)
```

#### 알고리즘 선택 이유

- **간단함이 곧 강점** — 짧은 시간(1~2초) 안에서는 등속 가정이 충분.
- 더 복잡한 모델(IMM, Social-LSTM 등)도 후보였으나 baseline 으로 직선 외삽을 채택. (향후 IMM 도입 여지는 [docs/proposals/](proposals/) 에서 검토 중.)
- **정지 객체는 예측 생략** — 속도가 노이즈 수준이면 외삽이 무의미 + 화면이 어지러워짐.

---

### 단계 5. 충돌 위험도 평가 (TTC 기반)

**역할**: 두 객체 (예: 지게차 ↔ 사람) 의 _충돌 가능성_ 을 점수화 + 위험하면 Alert 생성.

| 항목      | 내용                                                   |
| --------- | ------------------------------------------------------ |
| 핵심 지표 | TTC (Time-to-Collision, 충돌까지 남은 시간) + 거리     |
| 출력      | `risk_score` (0~1) + `CollisionAlert` (임계값 초과 시) |

#### 알고리즘 관점 핵심

**TTC = "현재 속도로 계속 갔을 때 두 객체가 충돌하기까지 몇 초인가"**

- 두 객체의 위치 + 속도로 미래 거리를 시간 함수로 표현 → **2차 방정식** 풀이 → 거리가 충돌 반경 이하가 되는 시점이 TTC.
- TTC 작을수록 위험 (2초 미만이면 즉시 위험, 5초까지는 주의).

**두 종류의 위험을 결합**:

1. **TTC 위험** — "곧 충돌하는가" (미래 기반).
2. **근접 위험 (Proximity Risk)** — "이미 가까운가" (현재 기반).
3. 두 값을 결합한 `combined_risk` 가 최종 점수.

→ 둘 다 보는 이유: **느리지만 이미 옆에 있는 경우** 도, **빠르게 접근 중인 경우** 도 모두 경보해야 함.

#### 정규화 트릭 (장표 어필 포인트)

거리 임계값을 **픽셀이 아닌 "객체 평균 크기의 몇 배"** 로 정의.

```
정규화 거리 = 픽셀 거리 / (객체1 평균크기 + 객체2 평균크기) / 2
```

- 픽셀 임계값은 카메라 거리/해상도에 의존 (같은 100px 가 어떤 카메라엔 5m, 어떤 카메라엔 1m).
- 객체 크기로 나누면 **카메라 무관한 의미** ("객체 크기의 1배 거리" = "거의 닿음").
- → **원근법 자동 보정 효과** + 모든 카메라에 동일 임계값 적용 가능.

---

## 3. 핵심 수식 모음 (장표 어필용)

> 단계별로 흩어진 핵심 수식을 한 곳에 모은 레퍼런스. 슬라이드에 그대로 인용 가능.
> GitHub 마크다운은 `$...$` / `$$...$$` 형식의 LaTeX 수식을 렌더링.

### IoU (Intersection over Union)

박스 매칭 / NMS / 추적기 비용 함수의 기본 메트릭. 두 박스의 겹침 정도 (0~1).

$$IoU(A, B) = \frac{|A \cap B|}{|A \cup B|}$$

### NMS (Non-Max Suppression)

같은 객체에 중복으로 잡힌 박스를 제거하는 후처리. confidence 가 가장 높은 박스를 기준으로 IoU 임계값(우리: 0.45) 초과하는 박스를 솎아냄.

```
sort detections by confidence desc
while detections not empty:
    pick top → keep
    remove all boxes where IoU(top, box) > 0.45
```

### Kalman Filter — 상태 + 예측/갱신

상태 벡터 (BoT-SORT 의 8차원 표현):

$$\mathbf{x} = (c_x, c_y, w, h, v_x, v_y, v_w, v_h)^\top$$

예측 (등속 가정, $\Delta t$ = 1 frame):

$$\hat{\mathbf{x}}_{k|k-1} = F\,\mathbf{x}_{k-1}, \quad F = \begin{pmatrix} I_4 & I_4 \cdot \Delta t \\ 0 & I_4 \end{pmatrix}$$

갱신 (검출 $\mathbf{z}_k$ 이 들어오면 Kalman 이득 $K_k$ 로 보정):

$$\mathbf{x}_k = \hat{\mathbf{x}}_{k|k-1} + K_k\,(\mathbf{z}_k - H\,\hat{\mathbf{x}}_{k|k-1})$$

### Hungarian Algorithm — 1:1 최적 매칭

예측 박스 $i$ 와 검출 박스 $j$ 의 비용 행렬:

$$C[i, j] = 1 - IoU(\text{predicted}_i,\, \text{detected}_j)$$

(옵션) Re-ID 결합 — 외관 임베딩 거리 $d_{reid}$ 를 가중 결합:

$$C[i, j] = \lambda\,(1 - IoU) + (1 - \lambda)\,d_{reid}$$

Hungarian 으로 매칭 $M$ 의 총비용 $\sum_{(i,j) \in M} C[i, j]$ 를 최소화.

### 등속 외삽 (Linear Extrapolation)

Kalman state 의 위치 $(c_x, c_y)$ 와 속도 $(v_x, v_y)$ 로 $\Delta t$ 뒤 위치 예측:

$$\text{future}_x = c_x + v_x \cdot \Delta t, \qquad \text{future}_y = c_y + v_y \cdot \Delta t$$

$\Delta t = \text{예측 초} \times \text{fps}$ (= `frame_offset`).

### TTC (Time-to-Collision)

두 객체의 상대 위치 $\Delta\mathbf{p}_0$, 상대 속도 $\Delta\mathbf{v}$, 충돌 반경 $r$ 에 대해:

$$\|\Delta\mathbf{p}_0 + \Delta\mathbf{v} \cdot t\|^2 = r^2$$

2차방정식의 **양의 실근 중 작은 값** 이 $TTC$. 실근이 없으면 "현재 진행 방향으로는 충돌 안 함".

전개하면:

$$(\|\Delta\mathbf{v}\|^2)\,t^2 + 2(\Delta\mathbf{p}_0 \cdot \Delta\mathbf{v})\,t + (\|\Delta\mathbf{p}_0\|^2 - r^2) = 0$$

### 정규화 거리 (카메라 무관 거리)

픽셀 거리를 두 객체의 평균 크기로 정규화 → 카메라 거리/해상도에 무관한 의미.

$$d_{norm} = \frac{d_{pixel}}{(\bar{s}_1 + \bar{s}_2) / 2}$$

여기서 $\bar{s}_k$ = 객체 $k$ 의 평균 크기 (박스 한 변 평균 등). $d_{norm} \approx 1$ 이면 "객체 크기 1배 거리" = "거의 닿음".

### 위험도 결합 (combined_risk)

TTC 위험과 근접 위험을 가중 결합:

$$\text{combined\_risk} = \alpha \cdot \text{risk}_{TTC} + (1 - \alpha) \cdot \text{risk}_{proximity}$$

각 risk 는 0~1 로 정규화. 임계값 초과 시 `CollisionAlert` 발행.

---

## 4. 핵심 기법 한 줄 요약 (장표 카드용)

| 기법                                   | 한 줄 설명                                                                                    |
| -------------------------------------- | --------------------------------------------------------------------------------------------- |
| **YOLO**                               | 한 번의 신경망 forward 로 객체 위치+클래스를 동시에 검출하는 One-stage detector.              |
| **NMS**                                | 같은 객체에 중복으로 잡힌 박스를 IoU 기준으로 솎아내는 후처리.                                |
| **Kalman Filter**                      | 위치+속도를 확률적으로 추정 → 검출이 누락된 프레임에서도 위치 보간 가능.                      |
| **IoU 매칭**                           | 두 박스의 겹침 비율로 "같은 객체인가" 판단하는 추적기의 기본 매칭 기준.                       |
| **Hungarian Algorithm**                | 예측 박스 ↔ 검출 박스 의 1:1 최적 매칭을 한 번에 푸는 할당 알고리즘 (비용 = 1−IoU).           |
| **BoT-SORT**                           | ByteTrack 기반 + Kalman + (옵션) Re-ID·Camera Motion Compensation 을 결합한 다중객체 추적기.  |
| **2단계 Association (ByteTrack 핵심)** | First: high-conf 박스 ↔ 예측 박스. Second: 남은 트랙 ↔ low-conf 박스. 가림 상황 ID 끊김 감소. |
| **Tracklets Management**               | 매칭 결과로 트랙을 갱신/생성/Lost 전환/삭제하는 추적기의 상태 관리 블록.                      |
| **GMC (Global Motion Compensation)**   | 카메라가 움직일 때 예측 박스 좌표를 보정해 매칭 정확도 유지 (고정 CCTV 면 불필요).            |
| **신뢰도 화이트리스트**                | "한 번이라도 확실히 잡힌 ID" 만 신뢰. 오탐과 가림 복원을 동시에 해결하는 자체 로직.           |
| **등속 외삽**                          | 현재 속도로 1~2초 후 위치 직선 예측. 짧은 시간엔 단순한 게 가장 강함.                         |
| **TTC (Time-to-Collision)**            | "현재 속도 유지 시 충돌까지 몇 초?" 를 2차 방정식으로 푸는 위험 지표.                         |
| **정규화 거리**                        | 거리 임계값을 객체 크기 비율로 정의 → 카메라 거리에 무관한 위험 판단.                         |

---

## 5. 단계별 입출력 표 (장표 워크플로우용)

| 단계         | 입력                     | 사용 알고리즘                            | 출력                                   |
| ------------ | ------------------------ | ---------------------------------------- | -------------------------------------- |
| 1. 영상 입력 | RTSP URL                 | (없음)                                   | Frame (numpy ndarray)                  |
| 2. 객체 검출 | Frame                    | YOLO + NMS                               | 박스 + 클래스 + 신뢰도                 |
| 3. 객체 추적 | 박스 리스트 (매 프레임)  | Kalman + IoU 매칭 + ByteTrack 2단계 매칭 | 박스 + **track_id** + **속도(vx, vy)** |
| 4. 미래 예측 | 위치 + 속도              | 등속 직선 외삽                           | 1초/2초 후 좌표                        |
| 5. 위험 평가 | 두 객체의 위치·속도·크기 | TTC + Proximity + 정규화 거리            | risk_score (0~1) + CollisionAlert      |

---

## 6. 장표 작성자에게 (전달용 요점)

이 시스템의 핵심 메시지는 **"검출만으로는 부족하다"** 입니다.

- YOLO 만으로는 "객체가 있다" 만 알 수 있음 → 위험 판단 불가.
- 추적(BoT-SORT) 으로 **시간 축** 정보(같은 객체의 연속된 위치, 속도) 를 확보.
- 외삽 + TTC 로 **미래** 까지 내다봐야 비로소 "곧 충돌할 것 같다" 라는 _예측적_ 경고가 가능.

→ "검출 + 추적 + 예측 + 평가" 의 4단 파이프라인이 결합돼야 _예방적_ 안전 시스템이 됨.

부가 강조 포인트:

- **실시간성** — One-stage YOLO + 단순한 Kalman/외삽 조합으로 30fps 실시간 처리.
- **카메라 무관성** — 정규화 거리 덕분에 카메라 설치 위치를 바꿔도 임계값 재튜닝 불필요.
- **단순함의 미덕** — 1~2초 단기 예측에서는 LSTM 같은 무거운 모델보다 등속 외삽이 충분히 강력.

---

## 7. 참고 문서

- 상세 구현: [services/inference/tracker.py](../services/inference/tracker.py), [risk.py](../services/inference/risk.py), [extrapolation.py](../services/inference/extrapolation.py)
- 트래커 선택 ADR: [docs/proposals/08-tracker-choice.md](proposals/08-tracker-choice.md)
- TTC 알고리즘 출처: [docs/learning/22-ttc-risk-scoring.md](learning/22-ttc-risk-scoring.md)
- 전체 시스템 아키텍처: [docs/architecture.md](architecture.md)
