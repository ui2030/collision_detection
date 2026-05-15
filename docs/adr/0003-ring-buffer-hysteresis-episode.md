# ADR 0003: 충돌 이벤트 저장 — Ring Buffer + Hysteresis + Episode Merging

| 항목 | 내용 |
|------|------|
| 날짜 | 2026-05-15 |
| 상태 | Accepted |
| 결정자 | Jun (infra/backend), CV 팀 |

---

## 배경 (왜 이게 필요한가?)

YOLO+DeepSORT 추론 결과는 매 프레임 나온다. 그런데 DB에 모든 프레임을 저장하면:

- 30fps × 10시간 = 1,080,000 프레임 → DB가 버티지 못함
- 사고와 무관한 "안전한 프레임"이 99%를 차지 → 비용·공간 낭비

반대로 사고 직전 데이터 없이 사고 순간만 저장하면:

- "왜 충돌했는가?"를 분석할 수 없음
- 감속 없이 갑자기 충돌한 건지, 점진적으로 가까워진 건지 알 수 없음

**핵심 질문**: 어떤 데이터를, 언제, 얼마나 저장할 것인가?

---

## 결정한 방식

### 1. Ring Buffer (순환 버퍼)

**무엇인가?**

`collections.deque(maxlen=N)`을 사용한 메모리 내 슬라이딩 윈도우.
항상 최신 N초치 추론 결과(YOLO 트랙 정보)만 유지한다.

```
시간 흐름 →
[프레임1, 프레임2, 프레임3, ... 프레임50]  ← maxlen=50 (10초 × 5프레임/초)
                                          ↑ 새 프레임 들어오면 가장 오래된 것 자동 제거
```

**왜 Ring Buffer인가?**

| 방식 | 장점 | 단점 |
|------|------|------|
| 모든 프레임 저장 | 완전한 기록 | DB 폭발, 비용 불감당 |
| 사고 시점만 저장 | 가벼움 | 원인 분석 불가 |
| **Ring Buffer** | 사고 직전 N초 보존, 항상 O(1) | 메모리에만 존재 (서버 재시작 시 초기화) |

**저장 내용**: 각 프레임의 `{frame_id, timestamp, tracks: [{track_id, class_name, bbox, vx, vy, risk}]}`

**저장소**: PostgreSQL의 JSONB 컬럼 (`collision_events.ring_buffer`).
한 충돌 이벤트당 약 50프레임 × 5KB = 250KB → JSONB로 충분히 처리 가능.

---

### 2. Hysteresis (이력 현상)

**문제**: 단일 임계값(예: risk > 0.5)만 쓰면?

```
risk: 0.49 → 0.51 → 0.49 → 0.51 → ...
          ON    OFF    ON    OFF    ← 1초에 수십 번 ON/OFF 반복 (chattering)
```

**해결**: ON 임계값과 OFF 임계값을 분리

```
ALERT_THRESHOLD_ON  = 0.6  ← 이 값 이상이면 "위험" 시작
ALERT_THRESHOLD_OFF = 0.3  ← 이 값 미만이어야 "위험" 종료
```

```
risk: 0.7 → 0.55 → 0.4 → 0.2
       ON    유지   유지   OFF  ← 한 번만 ON, 한 번만 OFF
```

risk 가 0.3 ~ 0.6 사이에서 흔들려도 에피소드는 끝나지 않는다.

---

### 3. Episode Merging (에피소드 병합)

**문제**: 사고 중에 잠깐 위험도가 낮아졌다가 다시 올라가면?

```
risk: 0.7 → 0.2 → 0.7 (3초 후)
      ON    OFF   ON    ← 두 번 저장되어야 하나? 같은 사고인데.
```

**해결**: 에피소드가 끝난 후 `EPISODE_MERGE_GAP_SEC`(기본 5초) 이내에 risk 가 다시 올라오면 새 에피소드로 취급하지 않는다.

```
risk: 0.7 → 0.2  (3초)  → 0.7 → 0.1
      ON    OFF  merge gap  재활성   → 이 에피소드 종료 시 저장 1번
```

```
risk: 0.7 → 0.1  (10초 대기) → 0.8 → 0.1
      ON    OFF                 새 에피소드   → 각각 종료 시 저장 1번씩
```

---

### 4. 언제 저장하나? (에피소드 종료 시)

ring_buffer 는 **에피소드가 끝날 때** 저장한다.

```
에피소드 시작 시 저장 vs. 에피소드 종료 시 저장

시작 시 저장:  [직전 10초 데이터]  ← 충돌 순간 이후 데이터 없음
종료 시 저장:  [직전 10초 + 충돌 + 충돌 후 잠깐]  ← 더 완전한 그림
```

종료 시점에 저장하면 ring_buffer 안에 다음이 모두 담긴다:
1. 충돌 **직전** N초: 두 객체가 어떻게 접근했는지
2. 충돌 **순간**: 가장 높은 risk 점수를 기록한 프레임들
3. 충돌 **직후**: 멈췄는지, 방향을 바꿨는지

---

## 데이터 흐름

```
inference 컨테이너
  rtsp_loop()
    ├── 매 6프레임마다 DetectionFrame 생성
    ├── ring_buf.append(현재 프레임 스냅샷)   ← 항상 롤링
    ├── max_risk = max(alert.risk for alert in frame.alerts)
    └── Hysteresis 상태 머신
          ├── 에피소드 시작: is_active = True
          ├── 에피소드 유지: last_alert_ts 갱신
          └── 에피소드 종료: ring_buffer_payload = list(ring_buf)
                              DetectionFrame.ring_buffer = ring_buffer_payload
                              → WebSocket으로 backend 전송

backend 컨테이너
  /internal/ingest (WebSocket)
    ├── DetectionFrame 수신
    ├── alerts 있으면 → CollisionEvent DB 저장
    └── frame.ring_buffer 있으면 → 첫 번째 CollisionEvent 에 ring_buffer 첨부 저장

PostgreSQL
  collision_events 테이블
    ├── id, created_at, frame_id, risk, reason, ttc_seconds
    ├── track_ids, tracks_snapshot   ← 충돌 시점 트랙 정보
    └── ring_buffer (JSONB)          ← 직전 N초 추론 결과 배열
```

---

## 환경변수로 조정 가능한 값

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `RING_BUFFER_SEC` | 10 | ring_buffer 에 몇 초치를 보관할지 |
| `ALERT_THRESHOLD_ON` | 0.6 | 에피소드 시작 임계값 |
| `ALERT_THRESHOLD_OFF` | 0.3 | 에피소드 종료 임계값 |
| `EPISODE_MERGE_GAP_SEC` | 5.0 | 같은 사고로 간주하는 재발 간격 (초) |

---

## 고려했지만 선택하지 않은 방식

| 방식 | 이유 |
|------|------|
| Redis Stream | 추가 인프라 필요, 이 규모에서 과도함 |
| MinIO(이미지 저장) | NVR이 영상 저장 담당, 중복 불필요 |
| 별도 ring_buffer 테이블 | collision_events와 1:1이라 JSONB로 충분 |
| 에피소드 시작 시 저장 | 충돌 후 데이터가 빠짐 |

---

## 알려진 한계

1. **서버 재시작 시 ring_buf 초기화**: 메모리 내 구조라 컨테이너 재시작 시 데이터 소실.
   재시작 직전 진행 중이던 에피소드는 저장되지 않는다.

2. **에피소드 종료 프레임에 alerts 가 없는 경우**: risk 가 갑자기 0으로 떨어지면
   ring_buffer 가 DetectionFrame 에 첨부되지만 alerts 가 없어 CollisionEvent 가 생성되지 않아
   ring_buffer 도 저장되지 않는다. 현실에서는 risk 가 점진적으로 낮아지므로 드문 케이스.

3. **포크리프트가 충돌 후 사람을 밀고 계속 이동하는 경우**: TTC 기반 risk 는 상대속도가
   0에 가까워지면 자연스럽게 낮아지므로 에피소드가 종료되고 ring_buffer 가 저장된다.
   "밀고 이동" 구간의 데이터가 일부 포함될 수 있지만 충돌 이후의 거동은 분석 우선순위가 낮다.
