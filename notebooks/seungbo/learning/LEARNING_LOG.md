# 학습 로그 — 충돌 검출 시스템 단계별 실험

> 어느 정도 이해된 상태에서 **처음부터 다시 해보면서** 코드·결과로 익히는 트랙.
> 진행·발견을 짧게 누적 기록.

---

## 전체 흐름

| Step | 주제 | 상태 |
|---|---|---|
| 1 | 검출 | ⏳ |
| 2 | 추적 | — |
| 3 | 파라미터 튜닝 | — |
| 4 | 외삽 | — |
| 5 | 위험 판정 | — |
| 6 | 간결화 | — |

---

## Step 1 — 검출 (`best.pt`)

### 1-1. 모델 초기화
- `best.pt` 로드
- 클래스: `forklift`, `person` (2개)
- task: `detect`

### 1-2. 한 frame 추론
- 첫 frame: person 2 + forklift 2 검출
- 영상 해상도: 952 × 502

### 1-3. 영상 전체 처리 + mp4 저장
- 영상 전체 frame 에 추론 → 박스 그려 mp4 저장
- 1초마다 진행 상황 출력

### 1-4. 영상 보고 발견된 문제 (이슈 리스트)

| # | 발견 | 양상 | 처방 | 상태 |
|---|---|---|---|---|
| 1 | 박스/컨테이너를 forklift 로 오탐 | 직사각형 물체에 forklift 라벨 | `conf` 0.5 | ✅ 해결 |
| 2 | 지게차 박스 중복 검출 | 같은 forklift 에 박스 2개 | `iou` 0.45 (NMS 적극) | ✅ 해결 |
| 3 | 턴(회전) 시 박스 완전 사라짐 | 회전 frame 에서 검출 누락 | Step 2 트래커 또는 추가 파인튜닝 | ⏳ 유지 |
| 4 | 박스 살짝 깜빡임 | conf 진동 | 트래커(Kalman) 로 시간 축 연결 | ⏳ Step 2 에서 |

### 1-5. 최적 값 적용 결과 (`conf=0.5`, `iou=0.45`)

- 이슈 1 (false positive) ✅
- 이슈 2 (NMS 중복) ✅
- 이슈 3 (턴 시 검출 누락) → Step 2 추적 도입 후 화이트리스트+Lost 점선으로 보완 시도 예정
- 이슈 4 (깜빡임) → Step 2 에서 자연 해결될 예상

### 참고 — `iou` 가 뭐냐 (NMS · IoU 개념)

**문제**: YOLO 가 같은 객체에 박스 여러 개 잡는 경우가 있음 (이슈 2)
**해결**: **NMS (Non-Maximum Suppression)** — 겹치는 박스 중 conf 가장 높은 것만 남기고 나머지 지움

NMS 가 "이 박스들 같은 객체야?" 판단하려면 **얼마나 겹치는지** 측정해야 함:

- **IoU (Intersection over Union)** — 두 박스 겹치는 정도 (0~1)
  - 1 = 완전히 겹침
  - 0 = 안 겹침
  - 수식: 교집합 면적 / 합집합 면적

- **`iou` 임계값** — "겹침이 이 값 이상이면 같은 객체로 보고 합친다"

| `iou` 값 | 의미 |
|---|---|
| 0.45 (우리 채택) | **적극적** — 살짝만 겹쳐도 합침 → 중복 박스 잘 제거 |
| 0.7 (ultralytics 기본) | 보수적 — 꽉 겹쳐야 합침 → 중복 박스 일부 남을 수 있음 |
| 1.0 에 가까움 | 거의 안 합침 |

→ 이슈 2 (중복 박스) 해결을 위해 **`iou=0.45`** 채택.

---

---

## Step 2 — 추적 (BoT-SORT)

### 도입 배경 — 왜 트래커가 필요한가

검출(YOLO)만으로는 매 frame 독립적으로 박스를 잡음. 시간 축 연결이 없어서 한계:

| 한계 | 트래커가 해결 |
|---|---|
| 같은 객체인지 모름 (페어 짝짓기 불가) | **ID 유지** — frame 간 같은 객체 식별 |
| 속도 모름 (한 장 사진엔 정보 X) | **속도 자동 추정** — `vx, vy` 계산 (Kalman) |
| 박스 jitter (1~2 픽셀 떨림) | **Kalman 가중평균** — 검출+예측 평균으로 부드럽게 |
| 검출 누락 frame 박스 사라짐 (이슈 3) | **Lost 상태** — 예측 위치로 점선 [L] 유지 |

→ Step 1 의 이슈 3 (턴 시 검출 누락), 이슈 4 (깜빡임) 직접 보완 시도.

### 트래커 선택 — BoT-SORT

| 옵션 | 특징 |
|---|---|
| DeepSORT | 외부 라이브러리, 초기화 복잡 |
| ByteTrack | ultralytics 내장, 2-stage 매칭 |
| **BoT-SORT** ⭐ | ultralytics 내장, ByteTrack + camera motion + ReID. 운영 일관 |

→ **BoT-SORT** 채택. `model.track(tracker="botsort.yaml")` 한 줄.

### 2-1. 트래커로 영상 처리 (BoT-SORT 기본)

`step02_track.py` — `model.track(persist=True, tracker="botsort.yaml")` 한 줄로 검출+트래킹.

**결과**:
| 확인 | 결과 |
|---|---|
| ID 라벨 표시 (`forklift 1`) | ✅ |
| 박스 떨림 (jitter) 줄어듦 | ✅ Kalman 효과 |
| 턴 frame 박스 사라짐 보완 | ❌ 아직 안 됨 |

**왜 보완 안 됐나** — `model.track() + result.plot()` 은 **Tracked 트랙(=검출 매칭된 것)만** 반환·그림.
검출 누락 frame 의 **Lost 상태 트랙**은 BoT-SORT 내부에 있지만 외부 API 로 노출 X.

→ 다음 단계: 내부 `lost_stracks` 직접 접근해서 점선 박스 그리기.

### 2-2. Lost 트랙 점선 그리기 (이슈 3 보완)

`step02_track.py` 에 두 함수 추가:

| 함수 | 역할 |
|---|---|
| `draw_dotted_rect()` | 점선 박스 유틸 (cv2 기본 함수에 점선 없어서 짧은 선분 여러 개) |
| `draw_lost_tracks()` | `model.predictor.trackers[0].lost_stracks` 접근 → 점선 박스 + `[L]` 라벨 |

핵심 — Lost 트랙의 `mean[0:4] = (cx, cy, w, h)` 를 bbox 로 변환:
- `x1 = cx - w/2`, `y1 = cy - h/2`, `x2 = cx + w/2`, `y2 = cy + h/2`

→ Tracked 박스 (실선, ultralytics 가 그림) + Lost 박스 (빨강 점선, 직접 그림) 같이 표시.

**기대 효과**: 검출 누락 frame 에서도 박스 사라지지 않고 점선으로 유지 → 이슈 3 보완.

### 2-3. 트래커 처리 흐름 (이해 정리)

**객체별 데이터** — 영상의 각 객체가 자기 `strack` 1개 보유:

```
strack:
  ├ track_id, cls, score, state, frame_id, …  (메타)
  ├ mean = [cx, cy, w, h, vx, vy, vw, vh]    (Kalman state 8개)
  └ covariance = (8×8 행렬)                    (불확실성)
```

**매 frame 처리 흐름**:

```
frame N 도착
   │
   ▼
[1] PREDICT — 모든 strack 의 위치 진행
    cx += vx,  cy += vy        (위치만, 다른 값은 그대로)
   │
   ▼
[2] DETECT — YOLO 검출 (conf 임계 통과한 박스)
   │
   ▼
[3] MATCH — Hungarian 알고리즘으로 트랙 ↔ 검출 짝짓기
   │
   ├─ 매칭 성공 → UPDATE
   │    mean 8개 모두 가중평균 갱신
   │    (위치·크기·속도·변화율 다 보정)
   │    state = Tracked, score = 새 conf
   │
   ├─ 트랙 매칭 실패 → Lost 유지
   │    state = Lost
   │    위치는 다음 frame predict 로 계속 진행
   │    속도·크기·변화율은 마지막 값에서 고정 (update 없으니까)
   │
   └─ 검출 매칭 실패 → 새 strack 생성 (새 ID 부여)
   │
   ▼
[4] DRAW
   Tracked → 실선 박스 (ultralytics 자동)
   Lost    → 점선 박스 (우리 draw_lost_tracks)
```

**핵심 함수 두 가지**:

| 함수 | 호출 시점 | 갱신 값 |
|---|---|---|
| `predict()` | 모든 strack, 매 frame | **위치만** (cx, cy) |
| `update(검출)` | 매칭 성공 strack, 매 frame | **8개 모두** (위치·크기·속도·변화율) |

**Lost 상태에서 mean 변화**:

| 값 | 동작 |
|---|---|
| 위치 (cx, cy) | 매 frame predict 로 계속 진행 |
| 크기 (w, h) | 고정 |
| 속도 (vx, vy) | 고정 (검출 없으니 추정 불가) |
| 변화율 (vw, vh) | 고정 |

→ Lost 가 너무 오래 가면 (`track_buffer` 초과, 기본 30 frame) 트랙 완전 삭제.

### 2-4. 트래커 메모리 구조

**한 줄 요약**: `tracker = 3개 strack 리스트 모음 + 매 frame strack 이 리스트 사이를 이동`

```python
# ─── 트래커 메모리 전체 구조 (BOTSORT 객체 1개) ──────────────────────
tracker = {
    # ━━━ 트래커 자체 메타 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "frame_id": 105,                # 현재 처리 중인 frame 번호 (매 frame +1)
    "max_time_lost": 30,            # Lost 상태 최대 유지 frame (= track_buffer)
                                    # 이 값 초과하면 lost → removed 이동
    "kalman_filter": <KalmanFilter>,# 공용 인스턴스 — 모든 strack 이 같이 씀
                                    # (predict / update 계산 엔진)

    # ━━━ ① Tracked — 현재 활성 트랙들 ━━━━━━━━━━━━━━━━━━━━━━━━━
    "tracked_stracks": [
        {
            # 식별·메타
            "track_id":    1,           # 객체 고유 ID (1, 2, 3, …)
            "cls":         0,           # 클래스 id (0=forklift, 1=person)
            "score":       0.95,        # 마지막 매칭의 검출 conf
            "state":       "Tracked",   # 현재 상태 (state enum)
            "is_activated": True,       # 활성 여부

            # 시간 메타
            "frame_id":    105,         # 마지막 처리된 frame
            "start_frame": 50,          # 이 트랙 처음 등장한 frame
            "end_frame":   105,         # 마지막 매칭 성공 frame
            "tracklet_len": 55,         # 추적 지속 frame 수 (= end - start)

            # Kalman state (핵심 데이터)
            "mean": [320, 200, 80, 60,  # [cx, cy, w, h]   위치·크기
                     3.0, 0.1, 0.0, 0.0],# [vx, vy, vw, vh] 속도·변화율
            "covariance": <8×8 행렬>,    # Kalman 불확실성 (자동 관리)
        },
        # … (다른 활성 트랙들)
    ],

    # ━━━ ② Lost — 검출 누락 중 (track_buffer 안) ━━━━━━━━━━━━━━━━
    "lost_stracks": [
        {
            "track_id":  3,
            "cls":       0,
            "score":     0.0,           # 검출 없으니 0 (마지막 매칭 시점 conf)
            "state":     "Lost",        # ← 상태 변경됨
            "frame_id":  105,           # 현재 frame
            "end_frame": 95,            # 10 frame 전이 마지막 매칭 (105-95)
            "mean": [...],              # 마지막 매칭 시점 mean + 그 후 predict 진행값
                                        # (위치는 vx 로 계속 진행, 나머지 고정)
            "covariance": <확실성 ↓>,   # 시간 갈수록 불확실성 ↑
            # … 나머지 메타
        },
        # …
    ],

    # ━━━ ③ Removed — 완전 삭제됨 (track_buffer 초과) ━━━━━━━━━━━━
    "removed_stracks": [
        {
            "track_id":  4,
            "state":     "Removed",     # 완전 삭제
            "end_frame": 60,            # 45 frame 전이 마지막 (105-60 = 45 > max_time_lost 30)
            # … (참고용으로만 남음, 매칭 후보 X)
        },
        # …
    ],
}
```

**state 관리** — strack 객체가 리스트 간 이동:

```
새 객체
   │
   ▼
tracked_stracks  (Tracked)
   │
   ├─ 매칭 성공      → 유지 (mean update)
   ├─ Lost 였다 매칭  → tracked 로 복귀
   │
   └─ 매칭 실패
        │
        ▼
   lost_stracks  (Lost)
        │
        ├─ 재검출+매칭  → tracked 로 복귀
        │
        └─ track_buffer (30 frame) 초과
             │
             ▼
        removed_stracks  (Removed, 완전 삭제)
```

**우리 코드 접근**:
```python
tracker = model.predictor.trackers[0]
tracker.tracked_stracks    # 실선 박스 (Tracked)
tracker.lost_stracks       # 점선 박스 (Lost) ← draw_lost_tracks 가 사용
```

---

## Step 4 — 외삽 (1~2초 후 위치 예측)

**Step 3 (파라미터 튜닝) 은 일단 스킵** — 기본값으로 충분히 동작. 필요 시 추후.

### 도입 배경

트래커가 추정한 **`vx, vy` 속도** 를 시간으로 늘려서 미래 위치 계산:

```
미래 위치 cx = 현재 cx + vx × N
미래 위치 cy = 현재 cy + vy × N

N = fps      → 1초 후
N = fps × 2  → 2초 후
```

- 트래커의 Kalman 이 **속도를 자동 추정** → 직접 계산할 필요 X
- 같은 식 `cx + vx·N` 이지만 N 만 다름 — BoT-SORT 는 N=1 (다음 frame 매칭), 우리는 N=30/60 (1·2초)

### 4-1. CV 외삽 — 직선 점선 화살표

`step04_extrapolation.py`:
- `draw_extrapolation()` — `tracker.tracked_stracks + lost_stracks` 의 mean 에서 (cx, cy, vx, vy)
- 시작 → 1초 위치: 🟡 노랑 점선
- 1초 → 2초 위치: 🔴 빨강 점선 + 화살촉
- 정지 (vx, vy ≈ 0) 는 스킵

### 4-1b. CTRV 외삽 — 곡선

`draw_extrapolation_ctrv()` — CV 와 한 영상에 같이 표시 (비교):
- 시작 → 1초 위치: 🔵 파랑 곡선
- 1초 → 2초 위치: 🟣 보라 곡선 + 화살촉

CTRV 의 각속도 ω 추정 — BoT-SORT mean 에 없어서 외부에 누적:
```python
_DIRECTION_HISTORY: dict[track_id, deque[theta]]   # maxlen=10
# 매 frame:
theta_now = atan2(vy, vx)
history.append(theta_now)
ω ≈ 평균(theta_{i+1} - theta_i)   # wrap-around 처리
```

수식:
- `ω ≈ 0` → CV 와 같음 (직선)
- `ω ≠ 0` → sin/cos 곡선:
  ```
  v = sqrt(vx² + vy²)
  theta = atan2(vy, vx)
  x(t) = cx + (v/ω) × (sin(theta + ω·t) - sin(theta))
  y(t) = cy + (v/ω) × (cos(theta) - cos(theta + ω·t))
  ```

→ 영상에서 같은 forklift 가 직선 이동 시 CV·CTRV 거의 같음. 회전 시 CTRV 가 더 정확.

---

## 🛠 전체 문제 ↔ 해결 flow (정리)

학습 트랙에서 발견된 문제 4가지 — 각자 **다른 단계의 다른 메커니즘**으로 잡아야 함.

### 파이프라인 단계별 책임

```
[검출 (YOLO)]
   ├─ conf 임계          → 약한 검출 거름
   ├─ NMS iou 임계       → 같은 객체 중복 박스 합치기
   ▼
[트래커 (BoT-SORT)]
   ├─ match_thresh        → 트랙 ↔ 검출 매칭 임계
   ├─ fuse_score          → 매칭 점수 (위치만 vs 위치 × conf)
   ├─ proximity_thresh    → 위치 차이 허용 (충돌 시 ID 유지)
   ├─ track_buffer        → Lost 트랙 유지 frame
   ▼
[후처리 (우리 코드)]
   ├─ 화이트리스트         → 신뢰할 객체만 (한 번이라도 conf ≥ 0.5)
   ├─ dedup_same_class    → 트래커도 못 잡은 잔존 중복 박스 합치기
   ▼
[최종 출력]
```

### 문제 ↔ 해결 매트릭스

| # | 문제 (정식 명칭) | 해결 단계 | 메커니즘 |
|---|---|---|---|
| 1 | 오탐 (false positive) — 상자·컨테이너를 forklift 로 | 검출 | `conf` 임계 ↑ (예: 0.5) |
| 2 | Duplicate detection — 같은 객체에 박스 여러 개 | 검출 | NMS `iou` 임계 ↓ (예: 0.45) |
| 3 | **ID switch / Track fragmentation** — 같은 객체에 다른 ID 분열 | 트래커 | `match_thresh`, `fuse_score`, `proximity_thresh` |
| 4 | 도메인 다양성 — 영상마다 검출률 달라서 단일 conf 불가 | 검출 + 후처리 | conf 낮춤 + **화이트리스트** |
| (4+) | 위 단계로도 남은 잔존 중복 | 후처리 | **dedup_same_class** (IoU > 0.4) |

### 사용자 직관 정리

```
1. conf      → 오탐 해결
2. iou       → 검출 중복 해결
3. 트래커    → 같은 객체 다른 ID 처럼 보이는 거 (ID switch) 해결
4. 화이트리스트 → conf 낮춰야 하는 도메인 보완 + 가짜 차단
5. dedup     → 그래도 남은 중복 청소
```

### 학습 트랙 현재 상태

| 메커니즘 | 적용 여부 | 위치 |
|---|---|---|
| conf 임계 | ✅ 0.5 (또는 0.2 실험) | Step 1 |
| iou (NMS) | ✅ 0.45 | Step 1 |
| 트래커 파라미터 | ⏳ ultralytics 기본값 사용 중 (Step 3 스킵) |
| 화이트리스트 | ⏳ 미적용 |
| dedup | ⏳ 미적용 |

→ **남은 작업** : Step 3 (트래커 튜닝) + 화이트리스트 + dedup. ID switch / 도메인 다양성 문제가 이 단계에서 해결.

---

## 🔄 검출 → 트래킹 전체 실질 flow

매 frame 동작을 단계·차원별로 정리.

```
[검출 단계 — YOLO]
   │
   │ conf 임계 (예: 0.1)  → 이 미만 박스 자체 X
   │ NMS iou 임계 (0.45)  → 같은 클래스 중복 박스 합치기 (class-aware)
   ▼
박스들 (xyxy, cls, conf)
   │
   ▼
[트래커 단계 — BoT-SORT]
   │
   ▼ ① 박스 conf 분류
   │   ┌──────────────────────────────────────────────────┐
   │   │ conf ≥ track_high_thresh (0.3): "신뢰"  → 1차    │
   │   │ track_low_thresh (0.01) ≤ conf < high : "약함" → 2차 │
   │   │ conf < track_low_thresh                : 무시    │
   │   └──────────────────────────────────────────────────┘
   │
   ▼ ② 1차 매칭 (신뢰 박스 ↔ Tracked + Lost)  ← ★ Lost 도 같이!
   │   Hungarian cost matrix (cost = 1 - IoU, fuse_score 옵션)
   │   - proximity_thresh (1.0): 거리 멀면 후보 제외
   │   - match_thresh (0.8):    cost 이 이하면 매칭 성공
   │
   ├─ 매칭 성공 → Kalman update (mean 8개 가중평균, score 갱신)
   │   - Lost 매칭 시 → Tracked 복귀, ID 유지 ★
   │
   └─ Tracked 매칭 안 된 것 (Lost 는 빠짐)
        │
        ▼ ③ 2차 매칭 (약한 박스 ↔ 1차 잔여 Tracked **만**)  ← Lost X
        │   같은 cost matrix 방식 (낮은 conf 박스 활용)
        │   왜 Lost 빠지나: 약한 conf × 부정확한 Lost 위치 = 잘못된 매칭 위험
        │
        ├─ 매칭 성공 → Kalman update
        └─ 매칭 실패 → 다음
             ├─ Tracked → Lost 이동 (state 변경)
             └─ Lost 가 track_buffer (60) 초과 → Removed
   │
   ▼ ④ 매칭 안 된 신뢰 박스 → 새 트랙 등록
   │   - new_track_thresh (0.4) 이상 → 임시 트랙 후보 (is_activated=False)
   │   - 다음 frame 또 매칭되면 → 활성화 (ID 부여, 외부 노출)
   │   - 활성화 못 함 → 후보 삭제
   │
   ▼ ⑤ Kalman predict (모든 strack 다음 frame 준비)
   │   - 위치 (cx, cy) 진행: cx += vx, cy += vy
   │   - 속도·크기·변화율 그대로
   │
   ▼ 다음 frame 으로
```

### 각 임계의 차원 (다 다름)

| 임계 | 차원 | 역할 |
|---|---|---|
| YOLO `conf` | conf | 검출 단계 게이트 (트래커가 아예 못 봄) |
| NMS `iou` | 박스 겹침 | 같은 클래스 중복 박스 합치기 |
| `track_high_thresh` | conf | 신뢰 검출 분류 (1차 매칭 대상) |
| `track_low_thresh` | conf | 약한 검출 분류 (2차 매칭 대상) |
| `new_track_thresh` | conf | 신규 트랙 등록 게이트 |
| `match_thresh` | 종합 매칭 점수 | Hungarian cost (낮을수록 매칭) |
| `proximity_thresh` | 위치 거리 | 멀면 매칭 후보 제외 |
| `fuse_score` | 점수 계산 방식 | cost = IoU vs IoU × conf |
| `track_buffer` | 시간 (frame) | Lost 유지 max frame |
| `appearance_thresh` / `with_reid` | 외형 | ReID 임베딩 거리 (사용 시) |
| `gmc_method` | 카메라 모션 | 카메라 흔들림 보정 방식 |

### 응용 단 (트래커 외부) — 트래커가 못 하는 영역

| 메커니즘 | 역할 |
|---|---|
| 화이트리스트 (`confirmed_ids: set`) | "한 번이라도 conf ≥ X 잡힌 ID 만 알람" — 트랙 평생 이력 검증 |
| `dedup_same_class` | 트래커도 못 잡은 잔존 중복 박스 IoU > 0.4 합치기 |
| `is_driver` | forklift 안의 person bbox containment 80%+ → 운전자 제외 |
| Hysteresis (ON/OFF) | 알람 깜빡임 방지 — ON 0.6, OFF 0.3 다르게 |
| Episode merge gap | 5초 이내 재발 = 동일 사고로 묶음 |
| TTC 등급화 | 충돌 시각 기반 경고/위험/충돌임박 분류 |

### 한눈에 — 단계별 게이트

```
검출 게이트 (YOLO)        : conf, NMS iou
↓
트래커 분류 게이트         : track_high/low_thresh
↓
트래커 매칭 게이트         : match_thresh, proximity_thresh, fuse_score
↓
트래커 등록 게이트         : new_track_thresh, 활성화 (2 frame)
↓
트래커 시간 게이트         : track_buffer (Lost 유지)
↓
응용 단 추가 게이트        : 화이트리스트, dedup, hysteresis (안전 critical)
```

→ 한 검출이 알람으로 가려면 **여러 게이트** 통과. 각자 다른 차원의 검증.

### 4-2. 통합본 인퍼런스 파일 — `inference.py`

프론트 송출용 JSON 빌드. 시각화 X, 필수 함수만:

| 함수 | 역할 |
|---|---|
| `init_model()` | 모델 1회 로드 (backend 시작 시) |
| `init_state()` | stream 시작 시 frame 카운터 |
| `process_frame(frame, model, state, fps)` | 매 frame → JSON dict 반환 |
| `_extract_objects()` | tracked + lost 트랙 → 객체 dict 리스트 |

**출력 JSON 구조**:
```json
{
  "frame_idx": 123,
  "timestamp_sec": 4.10,
  "frame_size": { "w": 1022, "h": 502 },
  "objects": [
    {
      "id": 1,
      "class": "forklift",
      "state": "tracked",
      "bbox": [320, 180, 460, 360],
      "velocity": { "vx": 3.0, "vy": 0.1 },
      "predicted": {
        "t1s": [410, 183],     // 1초 후 위치
        "t2s": [500, 186]      // 2초 후 위치
      }
    }
  ]
}
```

**용도**:
- backend (FastAPI/WebSocket) 안에서 매 frame 호출 → `websocket.send_json(data)`
- 또는 데모: `python inference.py` → stdout ndjson

---

## 📌 frame 별 상세 동작 (첫 frame / 이후 frame)

`🔄 검출 → 트래킹 전체 실질 flow` 섹션의 단계별 동작을 **frame 시간순**으로 풀어쓴 정리.

### [첫 frame] strack 메모리 비어있음

```
① 기존 strack 없음 → predict() 할 대상 X (skip)

② YOLO 검출 (conf ≥ 0.1 박스 들어옴)

③ 박스 분류  ← ★ track_high/low_thresh
   ├─ conf ≥ track_high (0.3)       → 신뢰 박스
   ├─ track_low ≤ conf < high       → 약한 박스
   └─ conf < track_low (0.01)       → 무시

④ 매칭 시도 → 기존 strack 없음 → 모두 매칭 실패

⑤ 신뢰 박스 → new_track_thresh (0.4) 검사  ← ★ 신규 게이트
   ├─ 통과 → strack 후보 생성 (is_activated=False, 활성화 대기)
   └─ 미통과 → 버림  ← ★ 가짜 차단

⑥ 약한 박스 → 매칭 대상 없음 → 무조건 버림 (신규 등록 X)

→ frame 종료. strack 후보들만 메모리에 (ID 미부여, 화면 안 보임)
```

### [두 번째 frame ~] 활성화 검증 + 정상 매칭

```
① predict() — 모든 strack (후보 + Tracked + Lost) 위치 진행
   cx += vx, cy += vy  (속도 0 이면 위치 그대로)

② YOLO 검출

③ 박스 분류 (첫 frame 과 동일)

④ 1차 매칭 (신뢰 박스 ↔ Tracked + Lost)  ← ★ Lost 도 같이!
   ├─ Tracked 매칭 → update()  (mean 갱신, ID 유지)
   ├─ Lost 매칭   → Tracked 복귀, ID 유지 ★
   └─ 실패 → 다음

⑤ 2차 매칭 (약한 박스 ↔ 1차 잔여 Tracked **만**)  ← Lost X
   왜 Lost 빠지나: 약한 conf × 부정확한 Lost 위치 = 잘못된 매칭 위험
   ├─ 성공 → update()
   └─ 실패 → 다음

⑥ 활성화 매칭 (남은 신뢰 박스 ↔ 활성화 대기 후보)
   ├─ 매칭 성공 → ★ 활성화! ID 부여 (Tracked 가 됨)
   └─ 실패 → 다음

⑦ 매칭 실패한 신뢰 박스 → new_track_thresh 검사
   ├─ 통과 → 새 strack 후보 (다음 frame 활성화 대기)
   └─ 미통과 → 버림  ← ★ 가짜 차단

⑧ 매칭 실패한 약한 박스 → 무조건 버림 (신규 등록 X)

⑨ 활성화 못 한 후보 (이전 frame 후보 + 이번도 매칭 X)
   → 후보 삭제 (영영 사라짐)  ← ★ 1 frame 짜리 가짜 차단

⑩ 매칭 안 된 Tracked → state = Lost
   기존 Lost > track_buffer (60) → state = Removed
```

### ★ Lost 가 어디에 들어가나 — 1차 vs 2차 비교

| 매칭 단계 | 박스 종류 | 매칭 대상 | Lost 포함? |
|---|---|---|---|
| **1차** | 신뢰 박스 (conf ≥ 0.3) | Tracked **+ Lost** | ✅ |
| **2차** | 약한 박스 (0.01~0.3) | 1차 잔여 Tracked **만** | ❌ |

**왜 2차에 Lost 안 들어감**:
- Lost = predict 만 계속, 위치 부정확 (시간 지날수록 오차 ↑)
- 약한 박스 = conf 낮음, 위치 신뢰도 ↓
- **부정확 × 부정확 = 잘못된 매칭 위험 큼** → 격리

→ Lost 재매칭은 **강한 박스 (1차) 가 시도**. 약한 박스 (2차) 는 안전한 Tracked 잔여 와만.

### 트래커별 매칭 단계 비교 (참고)

| 단계 | ByteTrack (원본) | BoT-SORT (ultralytics) |
|---|---|---|
| 1차 | 강한 박스 ↔ Tracked 만 | 강한 박스 ↔ **Tracked + Lost** |
| 2차 | 약한 박스 ↔ 1차 잔여 Tracked | 약한 박스 ↔ 1차 잔여 Tracked |
| Lost 재매칭 | **별도 3단계** (강한 박스 ↔ Lost) | 1차에 통합 |
| 새 트랙 | high 박스 중 모두 매칭 안 된 것 | 동일 |

→ **ByteTrack 은 Lost 별도 단계, BoT-SORT 는 1차에 통합**. 다만 둘 다 **2차에 Lost 안 들어감** 은 공통.

### 트랙 라이프사이클

```
[YOLO 검출]
    │ conf ≥ track_high 통과 + 매칭 실패
    ▼
[새 strack 후보 (is_activated=False)]
    │
    ├─ 다음 frame 매칭 성공 → [Tracked]  ★ 활성화, ID 부여
    │                            │
    │                            ├─ 매칭 성공 → Tracked 유지 (update)
    │                            └─ 매칭 실패 → [Lost]
    │                                            ├─ 재매칭 → Tracked 복귀
    │                                            └─ track_buffer 초과 → [Removed]
    │
    └─ 매칭 실패 → 후보 삭제 (영영 사라짐)
```

### 가짜 차단 4 단계 게이트

```
가짜 검출
   │
   ▼ ① YOLO conf (0.1)
   │     미만 → 박스 자체 X (트래커 못 봄)
   │
   ▼ ② track_high_thresh (0.3)
   │     미만 → 약한 박스 → 매칭 실패 시 그냥 버림
   │
   ▼ ③ new_track_thresh (0.4)
   │     미만 → 신규 strack 등록 X
   │
   ▼ ④ 활성화 (다음 frame 매칭)
   │     실패 → 후보 삭제
   │
   ⑤ (응용 단) 화이트리스트 STRICT_CONF (0.5)
         미만 → confirmed_ids 미등록 → 알람 X
```

### 진짜 vs 가짜 시나리오 비교

```
진짜 객체 (한 번이라도 conf ≥ 0.4)
   첫 frame:   new_track_thresh 통과 → 후보 생성
   둘째 frame: 매칭 성공 → 활성화 (ID 부여)
   이후:       Tracked / Lost 사이 이동 (ID 유지)
   ✅ 화면·알람 정상

가짜 박스 (conf 0.4 까지만)
   첫 frame:   new_track_thresh (0.4) 못 넘음 → 버림
   영원히 strack 없음
   ❌ 화면·알람 안 나타남
```

→ **첫 frame 부터 4 단계 게이트 작동**. 가짜는 단계 중 어딘가에서 차단.

---

## 💡 학습으로 얻은 핵심 통찰

### 5 가지 결론

| # | 통찰 | 이유 |
|---|---|---|
| 1 | **YOLO conf 는 낮게** 설정이 필수 | 너무 높으면 트래커 임계들 묻힘 (BYTE, 활성화 게이트 의미 X) |
| 2 | **track_high_thresh** 는 YOLO conf 보다 높고, 신뢰할만한 임계 (0.3~0.5) | 너무 낮으면 가짜도 1차 매칭 / 너무 높으면 진짜 약한 검출 못 받음 |
| 3 | **track_low_thresh** 는 크게 중요 X — 안전한 낮은 값 (0.01) | YOLO conf 가 더 엄격이면 묻힘 |
| 4 | **new_track_thresh** = 오탐 차단의 핵심 — 가짜 conf 보다 살짝 위 | 진짜 객체가 한 번이라도 임계 넘어야 등록됨. 평생 약하면 파인튜닝 필요 |
| 5 | **plot 안 쓰고** 트래커 관리 ID 만 그리기·송출 | 자동으로 게이트 통과한 것만 보임. 운영 통합의 정석 |

### 권장 임계 패턴

```
YOLO conf  <  track_low_thresh  <  track_high_thresh  <  new_track_thresh
   0.1         0.01 (안전값)         0.3                    오탐 conf + 0.05
   ↓               ↓                       ↓                       ↓
"받아주기"       "최저선"             "신뢰 분류"            "오탐 차단 게이트"
```

### 발견의 본질 — 역할 분리

```
YOLO conf      → "받아주는" 역할 (게이트 X)
                  ↓
트래커 안 임계  → 진짜 게이트 (BYTE 2-stage + 활성화)
                  ↓
new_track_thresh → 오탐 차단의 핵심
                  ↓
시각화/송출    → 트래커 관리 ID 만 (plot 우회 X)
                  ↓
응용 단 (선택)  → 화이트리스트 (평생 conf 검증), dedup, hysteresis
```

### 가짜 차단 = 다중 게이트 패턴

```
가짜 검출
   ↓ ① YOLO conf (0.1)         → 매우 약한 가짜 차단
   ↓ ② track_high_thresh (0.3) → 약한 박스 1차 매칭 자격 차단
   ↓ ③ new_track_thresh (0.4)  → ★ 신규 등록 차단
   ↓ ④ 활성화 (2 frame 매칭)    → 1 frame 짜리 가짜 차단
   ⑤ (응용) 화이트리스트       → 지속 가짜도 차단

   각 단계가 다른 차원의 가짜 차단
   → 단일 임계로 못 푸는 도메인 다양성 해결
```

### 발표 어필 한 줄

> **"검출은 받아주고 (낮은 YOLO conf), 트래커 안 다중 게이트로 진짜 객체만 ID 등록, plot 우회 없이 트래커 관리 객체만 송출. 단일 임계가 아닌 4 단계 게이트가 도메인 다양성과 오탐을 동시에 해결."**

---

## 🔁 Kalman predict / update 사이클 & Lost 생존

### 매 frame 사이클

```
1. predict()  ── 모든 트랙 (Tracked + Lost) mean 외삽
                  mean[0] += vx, mean[1] += vy ...
                  covariance += Q  (불확실성 ↑)

2. 매칭 시도 (1차 high conf → 2차 low conf BYTE)
   ├─ 성공 → update(검출)
   │           mean = Kalman gain 으로 예측↔검출 가중평균 (보정)
   │           covariance ↓
   │           state → Tracked
   │
   └─ 실패 → update X
              state → Lost (state 만 변경)
              mean 은 predict 결과 그대로 유지
```

### predict vs update — 둘 다 mean 메모리 수정

| | 호출 시점 | 하는 일 |
|---|---|---|
| `predict()` | **매 frame 무조건** | 속도로 외삽 (`mean += velocity`) |
| `update()` | **매칭 성공 시만** | 검출 위치로 보정 (Kalman gain) |

→ Lost 박스가 매 frame 움직이는 이유: **predict 가 mean 을 계속 갱신**. update 메서드 호출은 안 됐어도 메모리값은 변함.

### Lost 상태 전이

```
Tracked
  ↓ 매칭 실패
mark_lost()  ── state 만 Lost. mean / track_id / features 보존
  ↓ 매 frame predict 계속 (외삽 누적)
  ↓ 매칭 시도 계속 (lost_stracks 도 strack_pool 에 포함)
  │
  ├─ 매칭 성공 → re_activate() → 같은 ID 로 Tracked 복귀
  │
  └─ frame - end_frame > track_buffer → mark_removed()
                                          → 새 검출은 새 ID 부여 (ID switch)
```

### `track_buffer` = Lost 생존 frame 수

```python
self.max_frames_lost = args.track_buffer   # fps 변환 없음
if self.frame_id - track.end_frame > self.max_frames_lost:
    track.mark_removed()
```

24fps 기준 환산:
| `track_buffer` | 실시간 |
|---|---|
| 20 (현재) | ≈ 0.83초 |
| 30 (기본) | ≈ 1.25초 |
| 90 | ≈ 3.75초 |

### Lost 박스가 실제와 어긋나는 이유

1. **vx, vy 고정** — 마지막 매칭 시점 속도로 외삽. 사람이 멈추거나 방향 바꿔도 모름
2. **외삽 시간 누적** — frame N+k 면 `mean += [vx*k, vy*k]`. k 클수록 오차 ↑
3. **CV 가정 (등속 직선)** — 비선형 움직임 (회전, 정지) 못 잡음
4. **covariance 증가** — 불확실성 자체가 시간에 비례

---

## 🧮 매칭 임계 파라미터 정리

### `match_thresh` — 매칭 거리 임계

[byte_tracker.py:327](viz.py) `linear_assignment(dists, thresh=match_thresh)`

- `dists = 1 − IoU` (IoU 거리, 작을수록 가까움)
- 거리 ≤ `match_thresh` 면 매칭 성공
- `match_thresh: 0.8` → IoU ≥ **0.2** 면 매칭

| 값 | 효과 |
|---|---|
| 작게 (0.7) | 엄격 — 잘 겹쳐야 매칭 → 새 ID 부여 ↑ |
| **0.9 (현재)** | 관대 — 덜 겹쳐도 매칭 → ID 유지 ↑, ID swap 위험 ↓ |

### `proximity_thresh` — ReID 적용 범위 (위치 IoU 게이트)

[bot_sort.py:214](viz.py) `dists_mask = dists > (1 - proximity_thresh)`

- "위치 IoU 거리 > 1 − proximity_thresh" 인 쌍에는 ReID 무시
- 즉 **가까운 쌍에만 ReID (외형 매칭) 적용**

| 값 | 효과 |
|---|---|
| 0.3 | 매우 가까운 쌍에만 ReID (좁음) |
| **0.5 (기본)** | 표준 |
| **0.8 (현재)** | 더 떨어진 쌍에도 ReID (관대) |
| ≥ 1.0 | 수식 깨짐 → **ReID 무력화 ⚠** |

### `appearance_thresh` — ReID 외형 임계

- ReID 임베딩 거리가 이 값 이하면 같은 객체
- 작을수록 엄격, 클수록 관대
- 현재 `0.1` = 매우 엄격 (외형 거의 일치해야 매칭)

### `with_reid: True + model: auto`

[track.py](viz.py) — YOLO detect 모델이면 backbone 의 Detect layer input 을 hook 으로 가로채 ReID feature 로 사용. **외부 ReID 모델 다운로드 X**.

---

## 🧷 NMS / IoU 와 박스 묶임 (under-segmentation)

### `model.track(iou=X)` — NMS 임계

- 같은 클래스 박스 두 개의 IoU 가 X 이상이면 conf 낮은 거 제거
- X 가 클수록 NMS 관대 → 약한 박스 살아남기 어려움 → 두 객체가 한 박스로 잘못 잡힐 위험
- X 가 작을수록 NMS 엄격 → 두 박스 분리 유지

### 가까이 붙은 두 forklift 한 박스로 묶이는 현상

YOLO 가 두 객체를 큰 박스 하나로 잘못 검출 (under-segmentation). NMS 가 그 큰 박스 + 작은 박스 사이 IoU 가 크면 작은 박스 제거.

해결:
- `iou` 낮춤 (0.4 → 0.2 → 0.03) — 두 박스 겹쳐도 둘 다 유지
- conf 높임 — 약한 큰 박스 자동 제거 (가능성)
- 근본: 학습 데이터에 두 객체 가까이 있는 케이스 추가

---

## 🧹 시각 dedup 하지 말기 (현업 관점)

`filter_lost_duplicates` 같은 시각 후처리는:

1. **트래커 자체가 이미 함** — `remove_duplicate_stracks` 매 frame 자동 호출
2. **데이터 흐름과 시각이 어긋남** — 화면엔 1개, JSON 송출엔 2개 → 충돌 판정 흔들림
3. **본질이 ID switch** — 시각 dedup 은 증상 가림. 진짜 해결은 트래커 튜닝 / ReID / 화이트리스트 (데이터 레이어 통합)

→ 학습 트랙 시각도 트래커 결과 그대로 노출하는 게 정직. 한계 (ID switch, 박스 묶임) 가 보여야 어떻게 해결할지 판단 가능.
