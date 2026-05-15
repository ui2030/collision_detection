# 06. 충돌 이벤트 자동 레이블링 + 사전 버퍼 캡처 파이프라인

> 상태: **부분 구현 완료** (2026-05-15)
> - ✅ Ring Buffer 구현 (`inference/server.py` — `CAMERA_RING_BUFFERS`, `EpisodeState`)
> - ✅ Hysteresis + Episode Merging 적용 (ON=0.6 / OFF=0.3 / merge_gap=5s)
> - ✅ DB 저장 (`collision_events.ring_buffer` JSONB, 에피소드 종료 시 1회 저장)
> - 🔲 사후 자동 레이블링 (충돌/지나침/부딪힘 판별) — 미착수
> - 🔲 before/after 별도 클립 테이블 — 현재 단일 ring_buffer JSONB로 단순화
> - 🔲 MinIO 영상 클립 저장 — 결정 보류 (NVR이 영상 저장 담당)
>
> 설계 결정 상세: [docs/adr/0003-ring-buffer-hysteresis-episode.md](../adr/0003-ring-buffer-hysteresis-episode.md)
> 작성: 2026-05-12 (Jun) / 업데이트: 2026-05-15

---

## 배경 / 왜 필요한가

현재 충돌 위험도(risk score)는 임계값을 넘으면 alert 를 발행하고 DB 에 저장하는 것으로 끝난다.
그런데 **"예측이 실제로 맞았는가"** 를 사후에 검증하거나 모델을 재학습하려면 두 가지가 더 필요하다:

1. **임계값 돌파 직전 데이터** — 위험 이벤트가 발생하기 N초 전의 추론 결과를 함께 저장해야
   TTC(충돌 예상 시간) 계산이 실제 상황과 맞는지 검증할 수 있다.
2. **사후 결과 레이블** — 위험 이벤트 이후 객체가 실제로 어떻게 됐는지 (충돌/부딪힘/지나침)를
   자동으로 판별해서 붙여야 재학습 데이터로 쓸 수 있다.

---

## 구현 목표

### 1. 선형 충돌 예측 (TTC 계산)

- 두 객체의 현재 위치 (x, y) + 이전 프레임 위치로 속도 벡터(vx, vy) 계산
- 선형 외삽(linear extrapolation): 각자 현재 속도로 계속 이동한다고 가정 시 언제 교차하는지
- `ttc_seconds`: 예측 교차 시점까지 남은 초. threshold 이하로 내려오면 alert 발행.
- 정확도 한계를 알고 쓰는 것: 선형 예측은 방향 전환에 취약하므로 낮은 TTC 임계값 사용.

### 2. 임계값 기반 이벤트 감지 + 사전 버퍼

```
[inference] 매 프레임 추론 → ring buffer(최근 N초 데이터 유지)
                ↓ risk >= threshold
[backend]   이벤트 감지 → ring buffer 내용 + 이후 M초 데이터를 함께 저장
```

- **ring buffer**: 메모리 내 고정 크기 큐 (예: 최근 5초치 프레임). 임계값 넘지 않으면 계속 덮어씀.
- 임계값 돌파 시: 버퍼 내용(before) + 이후 M초(after) 를 하나의 **이벤트 클립** 으로 저장.
- 저장 대상: 각 프레임의 `frame_id`, `timestamp`, 객체별 `(track_id, x, y, vx, vy)`, `risk`, `ttc_seconds`.

### 3. 사후 자동 레이블링

이벤트 클립의 **after 구간** 에서 객체 속도 변화를 분석해 결과 레이블을 자동으로 붙인다:

| 레이블 | 판별 기준 |
| ------ | --------- |
| `near_miss` (지나침) | 위험 구간 이후 두 객체가 모두 유사 속도로 계속 이동. bbox 겹침 없음. |
| `impact` (부딪힘) | bbox 겹침 발생 + 이후 한쪽 또는 양쪽 속도 급감 + 다시 이동 재개. |
| `collision` (충돌/정지) | bbox 겹침 발생 + 이후 한쪽 또는 양쪽 속도가 거의 0으로 수렴하고 유지. |
| `unknown` | after 구간 내에서 판별 불가 (객체 소실, 영상 끊김 등). |

판별 로직:
- `speed(t) = sqrt(vx² + vy²)` 로 각 프레임 속도 계산
- `impact_detected`: 두 bbox 의 IoU(Intersection over Union) > threshold
- `stopped`: 속도가 일정 프레임 이상 `< epsilon` 유지
- 순서: impact_detected → stopped 확인 → 레이블 결정

### 4. 저장 구조

이벤트 클립 하나 = DB row 1개 + 연결된 프레임 데이터:

```
collision_event_clips            -- 이벤트 메타
  id, event_ts, label, ttc_predicted_s, risk_peak
  pre_buffer_start_ts, post_buffer_end_ts

collision_event_frames           -- 클립에 속한 프레임별 데이터 (before + after)
  id, clip_id(FK), frame_id, ts_ms
  track_id, x, y, vx, vy, risk
```

> 현재 `collision_events` 테이블과 별개로 관리. 기존 테이블은 단순 alert row, 이건 상세 이벤트 클립.

영상 클립은 MinIO/S3 에 `clips/{clip_id}.mp4` 형태로 저장 (MinIO skeleton PR 이후 연결).

---

## 구현 순서

- [x] `inference/server.py` 에 ring buffer 추가 (최근 N초 프레임 유지) — **완료 2026-05-15**
- [x] Hysteresis ON/OFF 임계값 + Episode Merging 상태 머신 — **완료 2026-05-15**
- [x] DB 저장: `collision_events.ring_buffer` JSONB (에피소드 종료 시 1회) — **완료 2026-05-15**
- [ ] 속도 벡터 계산 (`vx`, `vy`) — 현재 dummy frame 에서는 hardcode, Phase 3 YOLO 연결 후 구현
- [ ] 선형 TTC 계산 함수 — dummy frame 에 간이 버전 있음, 실제 추론과 통합 필요
- [ ] 사후 레이블링 로직 (IoU + speed 분석) — 미착수
- [ ] 프론트엔드: 이벤트 상세 페이지에서 ring_buffer 타임라인 재생 UI
- [ ] `/api/events/{id}/ring-buffer` — ring_buffer 별도 조회 API (GET /events 응답이 너무 크면)

### 원래 계획과 달라진 점 (2026-05-15 업데이트)

| 원래 계획 | 실제 구현 | 이유 |
|-----------|-----------|------|
| `collision_event_clips` + `collision_event_frames` 별도 테이블 | `collision_events.ring_buffer` JSONB 컬럼 | MVP 단계에서 스키마 복잡도 줄임. 데이터 양(~250KB/이벤트)이 JSONB로 충분 |
| MinIO 영상 클립 저장 | 미구현, 결정 보류 | NVR이 영상 저장 담당. `image_url` 필드 자체를 제거. |
| after M초 캡처 (충돌 후 데이터) | ring_buf 롤링 — 에피소드 종료 시점 스냅샷 | 에피소드 종료 시점 ring_buf에는 충돌 직후 데이터가 자연스럽게 포함됨 |

### 메모리 관리 현황

- [x] ring buffer 크기 상한: `RING_BUFFER_SEC=10` (환경변수), 약 50프레임 × ~5KB = 250KB/카메라
- [x] 카메라별 독립 deque — `CAMERA_RING_BUFFERS[cam_id]` per-camera 분리
- [ ] 장시간 운영 시 누수 확인 — `tracemalloc` 또는 컨테이너 RSS 모니터링
- [ ] `detection_queue` maxsize 튜닝 — 현재 50개 고정, 처리 속도 대비 적정값 재검토

---

## 관련 파일

- [`services/inference/server.py`](../../services/inference/server.py) — 추론 루프 (ring buffer 넣을 위치)
- [`services/backend/db.py`](../../services/backend/db.py) — DB 엔진 + 저장 헬퍼
- [`services/backend/schemas.py`](../../services/backend/schemas.py) — `CollisionAlert` 스키마 (TTC, predicted_point 이미 있음)
- [`docs/proposals/05-realtime-cv-infrastructure.md`](05-realtime-cv-infrastructure.md) — 전체 인프라 로드맵
