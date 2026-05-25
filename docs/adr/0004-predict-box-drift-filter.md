# ADR 0004: predict 박스 차단 — Drift 거리 기반 필터

| 항목 | 내용 |
|------|------|
| 날짜 | 2026-05-25 |
| 상태 | Accepted |
| 결정자 | 프로젝트 리드 + CV 팀 |

---

## 배경 (왜 이게 필요한가?)

BoT-SORT 는 YOLO 가 한 frame 에서 매칭에 실패한 트랙을 곧바로 버리지 않고 `lost_stracks` 에 옮겨 Kalman 외삽으로 일정 시간 위치를 추정한다. tracker.py 는 이 lost 트랙을 `state="predict"` Track 으로 변환해 frontend 에 보내며, 짧은 가림 (사람이 forklift 앞을 잠깐 지나감) 으로 끊긴 박스를 자연스럽게 복원하는 역할을 한다.

### 문제 — Kalman 외삽의 본질적 한계

Kalman 은 마지막으로 관측된 (vx, vy) 를 그대로 외삽한다. *충돌 후 forklift 가 정지* 하고 다른 객체에 의해 가려지는 시나리오에서는 다음 일이 벌어진다:

```
시간 흐름  →
t=0  forklift 이동 중 (vx=+5 px/frame), YOLO 검출 정상     ← active
t=1  충돌 발생, forklift 정지                              ← 실제 vx=0
t=1+ 가림 시작 → YOLO 검출 실패 → BoT-SORT lost_stracks 진입
t=2..N  Kalman 이 t=0 시점의 vx=+5 를 그대로 외삽
        → predict 박스가 실제 정지한 forklift 를 지나서 흘러감
        → 화면에 "유령" 박스가 충돌 위치를 떠나 표류
```

### 이전 시도 — risk 이력 기반 차단의 부작용

`server.py` 는 한 번이라도 `risk ≥ HIGH_RISK_HIDE_THRESHOLD` 넘은 track_id 를 `TrackerState.high_risk_ids: set` 에 영구 등록하고, 그 트랙의 predict 박스를 frame 단위로 필터링했다. 의도는 "충돌 트랙의 유령만 차단" 이었지만 set 이 컨테이너 lifetime 동안 누적되는 구조라 두 가지 문제가 발생:

1. **영상 반복 재생 시 영구 차단**: mock-camera 가 같은 영상을 loop 재생하는 시연 환경에서, 첫 loop 에 alert 가 발생한 forklift 는 이후 *어떤 가림 케이스에도* predict 박스가 다시 그려지지 않음. 사용자가 직접 마주친 증상.
2. **도메인 오염**: risk 평가 도메인 (충돌 위험) 이 시각화 도메인 (predict 박스 표시) 결정에 영향을 주는 구조. 두 관심사가 한 set 에 결합되어 분리 불가능.

### 핵심 질문

predict 박스를 "유령" 과 "정상 가림 복원" 으로 가르는 *본질적 시그널* 은 무엇인가?

---

## 결정한 방식

### Drift 거리 기반 필터

predict 박스가 *마지막 active 검출 위치* 에서 얼마나 흘러갔는지 (drift 거리) 를 시그널로 사용한다.

```
짧은 가림 (정상)         긴 외삽 (유령)
──────────────────       ──────────────────
active → lost 1~5 frame  active → lost 수십 frame
drift_px ≈ 0~30          drift_px = vx × age = 큼
                          → 차단
```

### 알고리즘

```
매 frame, active 분기:
    각 검출 트랙의 중심 좌표 (cx, cy) 를
    state.last_seen_xy[track_id] = (cx, cy) 로 갱신

매 frame, lost 분기:
    last = state.last_seen_xy.get(lost.track_id)
    drift_px = euclidean((lost.mean[0], lost.mean[1]), last)
    if drift_px > MAX_PREDICT_DRIFT_PX:
        skip                # 옛 속도로 흘러간 유령
    else:
        그려줌              # 짧은 가림 — 정상 복원
```

### 왜 거리인가? (다른 축과 비교)

| 후보 시그널 | 유령 차단 | 턴/짧은 가림 복원 | 정지 객체의 긴 가림 | 도메인 결합 |
|-------------|-----------|-------------------|---------------------|-------------|
| risk 이력 (이전 방식) | △ (영구 차단으로 변질) | ✓ | ✓ | ✗ risk 와 결합 |
| 시간 (lost_age) | △ (시간 누적 후에야) | ✓ | △ | 없음 |
| 속도 (\|v\|) | ✗ (반대 효과 — 흘러가는 박스 통과) | ✓ | ✗ (정지 박스도 차단) | 없음 |
| **Drift 거리** | **✓ (직접적)** | **✓** | **✓** | **없음** |

거리 축은 유령의 *물리적 정의* — "마지막 검출 위치에서 떨어진 외삽 박스" — 와 직접 대응한다. 시간/속도 축은 간접 지표라 경계 케이스 (충돌 직후 정지 + 긴 가림 = 정지 박스를 유령으로 오인) 에서 어긋난다.

### 도메인 분리

이 방식은 risk 도메인과 시각화 도메인을 끊는다:

```
[risk 평가 도메인]        [트랙 시각화 도메인]
  evaluate_pair()           run_tracking() 의 drift 필터
  alerts                    predict 박스 출력
  Episode (ADR 0003)        last_seen_xy 캐시
         ↑                          ↑
         └─── 서로 모름 ────────────┘
```

각 도메인이 독립적으로 진화 가능해진다. risk 임계값을 바꿔도 predict 박스 표시는 영향을 받지 않는다.

---

## 데이터 흐름

```
tracker.py — run_tracking(frame, state)

  [1] active 분기 (result.boxes)
      각 검출에 대해:
        - Track(state="active", ...) 생성
        - state.last_seen_xy[track_id] = (cx, cy)   ← 매 frame 갱신

  [2] lost 분기 (tracker.lost_stracks)
      각 lost 트랙에 대해:
        - confirmed_ids 게이트 (기존)
        - last = state.last_seen_xy.get(track_id)
        - drift_px = euclidean(lost.mean[:2], last)
        - if drift_px > MAX_PREDICT_DRIFT_PX: continue   ← 유령 차단
        - Track(state="predict", ...) 생성

  → list[Track] 반환

server.py — _build_real_detection_frame()
  (predict 박스 차단 로직 제거됨)
  - run_tracking() 결과를 그대로 DetectionFrame.tracks 에 포함
  - risk 평가, alerts 생성, episode 처리는 동일 (ADR 0003)
```

---

## 환경변수로 조정 가능한 값

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `MAX_PREDICT_DRIFT_PX` | 100 | predict 박스가 마지막 active 위치에서 이 픽셀 이상 멀어지면 차단. 0 = 필터 비활성. 1920×1080 영상 기준 평균 박스 width 의 ~50% 가량. |

### 튜닝 가이드

- **너무 작게** (예: 20): 정상적인 가림 복원도 차단된다. turn 중 잠깐 끊긴 박스가 안 그려짐.
- **너무 크게** (예: 500): 유령 박스 차단 효과가 약해진다. 충돌 후 박스가 화면을 가로지름.
- **카메라 해상도/거리 의존**: 가까이서 찍은 영상은 박스가 커서 100px 도 작게 느껴짐. 멀리서 찍은 영상은 반대. 시연 영상마다 한 번 확인 필요.

---

## 고려했지만 선택하지 않은 방식

| 방식 | 이유 |
|------|------|
| risk 이력 기반 (이전 방식 유지) | 영상 반복 시 영구 차단, risk/시각화 도메인 결합. |
| risk 이력 + timeout (set → dict) | 잘못된 축 (risk) 을 유지한 채 누그러뜨릴 뿐. 충돌 직후 N초 안에 turn 하면 여전히 못 그림. |
| 시간 (lost_age) 단독 | 시간 누적 후에야 판정 가능 — 첫 lost frame 부터 즉시 잡지 못함. 정지 객체의 정당한 긴 가림도 차단. |
| 속도 (\|v\|) 단독 | 유령이 *움직이는* 박스라 정반대 효과. 정지된 객체의 정상 lost 박스를 차단함. |
| Episode (ADR 0003) 와 결합 | episode 가 active 인 동안 차단 — risk 와 시각화 결합 문제 재현. episode 는 alert 그룹화 용도로만 유지. |
| BoT-SORT 내부 lost.end_frame 등 직접 사용 | ultralytics 버전 의존성 ↑. 우리 코드에서 last_seen_xy 를 직접 캐싱하는 게 안정적. |

---

## 알려진 한계

1. **카메라 줌/시점 변화에 임계값이 부적합해질 수 있음**: `MAX_PREDICT_DRIFT_PX` 는 픽셀 단위 절대값이라 카메라마다 의미가 다르다. 박스 width 비율로 정규화하면 더 robust 하지만 (`drift_px / bbox_width > 0.5`) 1차 도입에서는 단순한 픽셀 임계값으로 시작. 카메라가 늘어나면 yaml 의 카메라별 설정으로 분리 가능.

2. **last_seen_xy 캐시 누적**: confirmed_ids 와 동일하게 컨테이너 lifetime 동안 dict 가 증가한다. 24시간 운영 시 수천 entry 수준이라 메모리 영향은 무시 가능하지만, 깔끔하게는 `tracked_stracks ∪ lost_stracks` 에 없는 track_id 를 주기적으로 제거하는 GC 가 필요. 현재 범위에서는 미적용.

3. **카메라 자체 흔들림 / 캘리브레이션 변화**: 카메라가 흔들리면 마지막 위치 기준 자체가 움직여서 drift 가 과대 측정될 수 있다. botsort.yaml `gmc_method: none` 가정 (고정 CCTV) 에서만 유효.

4. **충돌 직후 매우 천천히 미끄러지는 객체**: vx 가 작아도 lost 가 충분히 길어지면 누적 drift 가 임계값을 넘는다. 이 경우 차단되지만, 시연 영상 기준 실무 영향은 작다.

5. **새 클래스 진입 직후의 lost**: 트랙이 한 번도 active 였던 적이 없으면 `last_seen_xy` 에 entry 가 없어 비교가 불가능. 현재 코드는 이 경우 drift 필터를 건너뛰고 confirmed_ids 게이트만 적용한다 — confirmed 안 된 신규 트랙의 lost 는 어차피 그리지 않음.
