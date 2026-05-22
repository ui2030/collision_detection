# 통신 인터페이스 설계 — collision_detection

> CV team 프로젝트의 서비스 간 데이터 모델 / 통신 프로토콜 정의.
> 코드 (services/backend/schemas.py, services/inference/schemas.py, services/backend/db.py) 와 1:1 정합.
> 한쪽 바뀌면 양쪽 같이 갱신 — 동기화 책임은 PR 작성자.

## 시스템 개요

```
┌────────┐   RTSP   ┌──────────┐  WS internal ┌─────────┐  WS broadcast  ┌──────────┐
│ Camera │ ───────▶ │Inference │ ───────────▶ │ Backend │ ─────────────▶ │ Frontend │
└────────┘          │(YOLO+DS) │ /internal/   │(FastAPI)│  /ws/detect    │  (React) │
                    └──────────┘  ingest      └────┬────┘                └────┬─────┘
                                                   │ ORM                     │ REST
                                                   ▼                         │
                                              ┌─────────┐                    │
                                              │Postgres │ ◀──────────────────┘
                                              └─────────┘   GET /events, /stats/*, ...
```

| 흐름 | 프로토콜 | 주관 스키마 |
|---|---|---|
| Inference → Backend (실시간) | WebSocket `/internal/ingest` | `DetectionFrame` |
| Backend → Frontend (실시간) | WebSocket `/ws/detect` | `DetectionFrame` (fan-out) |
| Frontend → Backend (배치) | REST `POST /videos` | `VideoUploadResponse` |
| Backend → Frontend (배치 결과) | REST `GET /videos/{id}` | `VideoResultResponse` |
| Frontend → Backend (대시보드) | REST `GET /events`, `/stats/*` 등 | EventItem / Stats* 시리즈 |
| Backend → Postgres | SQLAlchemy ORM | `collision_events` 테이블 |

---

## 1. DetectionFrame (WebSocket — 실시간 스트림)

**대상**: Inference → Backend → Frontend
**방식**: WebSocket (단방향 push, JSON 텍스트 메시지)
**엔드포인트**:
- Inference → Backend: `ws://backend:8080/internal/ingest`
- Backend → Frontend: `ws://backend:8080/ws/detect`

**Description**: 매 프레임의 모든 검출/추적/충돌 위험 결과 스냅샷. snapshot 패턴 — delta 가 아니라 매번 전체 상태 송출. 클라이언트 재연결 시 마지막 1개 메시지만으로 상태 복원 가능.

### 1-1. DetectionFrame (최상위)

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `frame_id` | int (≥0) | Y | 영상 내 프레임 순번. 드롭 감지/`predicted_path` offset 기준 | `12345` |
| `timestamp` | int | Y | unix epoch milliseconds (절대 시각). 다중 카메라 동기화용 | `1747800000000` |
| `tracks` | Track[] | Y | 현재 프레임의 추적 객체 목록 (없으면 `[]`) | `[{...}, {...}]` |
| `alerts` | CollisionAlert[] | Y | 충돌 위험 쌍 목록 (임계값 초과 시) | `[]` 또는 `[{...}]` |
| `ring_buffer` | object[] \| null | N | 충돌 알림 발생 시에만 채워지는 직전 N초 스냅샷 | `null` |
| `episode_id` | string(UUID4) \| null | N | 같은 충돌 사건 묶음 ID. 에피소드 진행 중일 때만 값 | `"550e8400-e29b-41d4-a716-446655440000"` |

### 1-2. Track (DetectionFrame.tracks 원소)

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `track_id` | int | Y | DeepSORT 가 할당한 고유 ID (시간 흘러도 동일) | `5` |
| `class_name` | string | Y | YOLO 클래스명 | `"forklift"` / `"person"` |
| `bbox` | BBox | Y | 객체 위치/크기 (픽셀 좌표) | `{x:120, y:80, width:60, height:90}` |
| `direction` | Direction \| null | N | DeepSORT 추정 속도 벡터 (px/frame). 첫 프레임은 null | `{vx:2.5, vy:-1.0}` |
| `confidence` | float (0~1) | Y | YOLO 검출 신뢰도 | `0.92` |
| `risk` | float (0~1) \| null | N | 이 객체와 관련된 충돌 위험도 | `0.0` / `0.85` |
| `predicted_path` | PredictedPoint[] | Y | 미래 N 프레임 위치 예측 (기본 `[]`) | `[{x:200, y:150, frame_offset:15}]` |

### 1-3. BBox

좌표계: 좌상단 (0, 0), x 양수 = 오른쪽, y 양수 = 아래 (DOM/SVG 동일).

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `x` | float | Y | 좌상단 x 좌표 (px) | `120.0` |
| `y` | float | Y | 좌상단 y 좌표 (px) | `80.0` |
| `width` | float | Y | 박스 너비 (px) | `60.0` |
| `height` | float | Y | 박스 높이 (px) | `90.0` |

### 1-4. Direction

초당이 아닌 프레임당 속도 — 영상 fps 환경 무관하게 다루기 위함.

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `vx` | float | Y | x 방향 속도 (px/frame, 양수 = 오른쪽) | `2.5` |
| `vy` | float | Y | y 방향 속도 (px/frame, 양수 = 아래) | `-1.0` |

### 1-5. PredictedPoint

`frame_offset` 의미: 현재 `frame_id` 로부터 +N 프레임 뒤. 30fps 기준 offset=15 → 0.5초 후.

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `x` | float | Y | 예측 x 좌표 (px) | `240.0` |
| `y` | float | Y | 예측 y 좌표 (px) | `160.0` |
| `frame_offset` | int (≥1) | Y | 현재 frame 으로부터 +N 프레임 | `30` |

### 1-6. CollisionAlert (DetectionFrame.alerts 원소)

원칙: **이벤트 1건 = 위험 쌍 1쌍**. 3개 동시 위험 → 3개 alerts ((A,B), (B,C), (A,C)).

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `track_ids` | [int, int] | Y | 충돌 위험 쌍 (항상 2개) | `[5, 12]` |
| `risk` | float (0~1) | Y | 쌍의 위험도 | `0.87` |
| `reason` | string \| null | N | 위험 사유 (`fast_approach` / `collision_path` / `sudden_stop`) | `"fast_approach"` |
| `ttc_seconds` | float \| null | N | Time-to-Collision (초). 평행/멀어지면 null | `1.8` |
| `predicted_point` | PredictedPoint \| null | N | 예상 충돌 지점 | `{x:200, y:150, frame_offset:54}` |
| `prediction_confidence` | float (0~1) \| null | N | 예측 자체의 신뢰도 (risk 와 별개) | `0.72` |

### 1-7. 전체 메시지 예시

```json
{
  "frame_id": 12345,
  "timestamp": 1747800000000,
  "tracks": [
    {
      "track_id": 5,
      "class_name": "forklift",
      "bbox": {"x": 120.0, "y": 80.0, "width": 60.0, "height": 90.0},
      "direction": {"vx": 2.5, "vy": -1.0},
      "confidence": 0.92,
      "risk": 0.85,
      "predicted_path": [
        {"x": 200.0, "y": 150.0, "frame_offset": 15},
        {"x": 240.0, "y": 160.0, "frame_offset": 30}
      ]
    }
  ],
  "alerts": [
    {
      "track_ids": [5, 12],
      "risk": 0.87,
      "reason": "fast_approach",
      "ttc_seconds": 1.8,
      "predicted_point": {"x": 200.0, "y": 150.0, "frame_offset": 54},
      "prediction_confidence": 0.72
    }
  ],
  "ring_buffer": null,
  "episode_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

### 1-8. 다중 카메라 송신 정책 (메시지 묶음 vs 인터리브)

카메라 N대를 동시에 추론할 때 **어떻게 결과를 backend 로 보내는가** 의 약속. 코드: [services/inference/server.py](../services/inference/server.py).

#### 결론 한 줄

> 카메라 N대의 결과를 **하나의 WebSocket 연결** 위에 **묶지 않고 한 프레임씩 인터리브 (interleave)** 해서 보낸다. 구분자는 메시지 안의 `cam_id` 필드.

#### 메시지 단위

- **1 DetectionFrame = 1 `ws.send` 호출 = 1 메시지**
- 여러 카메라/프레임을 묶어 보내는 batch 메시지 없음
- 메시지 안에 `cam_id` 필드 (예: `"cam-01"`, `"cam-02"`) 가 박혀 있어 수신측이 라벨로 분리

#### 전체 흐름

```mermaid
sequenceDiagram
    participant CAM1 as rtsp_loop (cam-01)
    participant CAM2 as rtsp_loop (cam-02)
    participant Q as detection_queue<br/>(공용, maxsize=50)
    participant PUSH as backend_pusher
    participant ING as backend<br/>/internal/ingest
    participant MGR as ConnectionManager
    participant FE1 as Frontend client 1
    participant FE2 as Frontend client 2

    Note over CAM1,CAM2: 각 카메라당 1 asyncio task<br/>독립 slot / ring_buffer / episode state / tracker
    CAM1->>Q: put(DetectionFrame JSON, cam_id="cam-01")
    CAM2->>Q: put(DetectionFrame JSON, cam_id="cam-02")
    CAM1->>Q: put(DetectionFrame JSON, cam_id="cam-01")
    Note over Q: 카메라 구분 없이 FIFO 인터리브
    PUSH->>Q: get() → cam-01 msg
    PUSH->>ING: ws.send(msg)
    PUSH->>Q: get() → cam-02 msg
    PUSH->>ING: ws.send(msg)
    PUSH->>Q: get() → cam-01 msg
    PUSH->>ING: ws.send(msg)
    Note over ING: 파싱 안 함 — 그대로 fan-out
    ING->>MGR: broadcast(msg)
    MGR->>FE1: ws.send(msg)
    MGR->>FE2: ws.send(msg)
    Note over FE1,FE2: msg.cam_id 로 분배해서<br/>각 카메라 영상 위 SVG 에 박스 렌더
```

#### ASCII 요약 (시스템 개요 스타일)

```
cam-01 rtsp_loop ─┐
                  │  put(JSON with cam_id="cam-01")
                  ├─▶ detection_queue ─▶ ws.send (1 msg = 1 frame, cam_id 라벨)
cam-02 rtsp_loop ─┘  put(JSON with cam_id="cam-02")    │
                                                       ▼
                                          backend /internal/ingest
                                                       │
                                                       ├─▶ manager.broadcast → frontend N명
                                                       └─▶ DB 저장 (cam_id, episode_id 별)
```

#### 카메라별 격리 자료구조

inference 컨테이너 안에서 카메라마다 1세트씩 독립으로 보유 (한 카메라의 상태가 다른 카메라를 오염시키지 않음):

| 자료구조 | 키 | 용도 |
|---|---|---|
| `CAMERA_SLOTS` | `cam_id` | 최신 JPEG 프레임 슬롯 (MJPEG 송출용) |
| `CAMERA_RING_BUFFERS` | `cam_id` | 최근 N초치 추론 결과 deque (에피소드 종료 시 저장) |
| `CAMERA_EPISODE_STATES` | `cam_id` | hysteresis / merge-gap 상태 머신 |
| `CAMERA_TRACKERS` | `cam_id` | YOLO+BoT-SORT TrackerState (lazy init) |

→ track_id 도 **카메라 안에서만 의미** 있음. cam-01 의 `track_id=1` 과 cam-02 의 `track_id=1` 은 완전 별개 객체.

#### 왜 묶지 않는가 (설계 의도)

1. **카메라마다 fps / 추론 시간이 다름** — 강제로 묶으면 빠른 쪽이 느린 쪽을 기다려야 함. 라이브 스트리밍 latency 손해.
2. **라이브 스트리밍 정책 — 한 프레임 늦거나 drop 돼도 다음 프레임이 곧 옴**. 묶음 단위 atomic 보장 불필요. *최신 정보 > 완전한 정보*.
3. **frontend 분배 단순화** — `msg.cam_id` 로 라우팅만 하면 끝. 묶음 풀고 다시 분배하는 로직 불필요.
4. **단일 producer 가정과 잘 맞음** — backend `/internal/ingest` 는 inference 컨테이너 1개 연결을 가정. 메시지 1개 단위로 들어와야 fan-out + DB 저장 처리가 단순.

#### 단점 / 주의사항

- **공용 queue 가 가득 차면 카메라 구분 없이 drop**. cam-02 가 빠르게 채우면 cam-01 프레임도 같이 손해. 현재 `DETECTION_QUEUE_MAXSIZE=50` 으로 여유 있지만, 카메라 수 늘리면 카메라별 큐 분리 검토 (예: dict[cam_id, asyncio.Queue]).
- **WebSocket 연결 단일 SPOF** — backend 와 끊기면 모든 카메라가 같이 영향. 재연결 로직은 [server.py:646~](../services/inference/server.py#L646) `backend_pusher` 에서 처리.
- **순서 보장은 카메라 단위만** — 같은 cam_id 의 frame_id 는 단조 증가 보장. 카메라 간 순서는 보장 안 함 (인터리브 특성).
- **카메라 간 시각 동기화는 `timestamp` 필드로** — frame_id 가 아니라 unix epoch ms 기준. frame_id 는 카메라마다 독립 카운터.

#### 미래 확장 시 검토 포인트

- 카메라 10대 이상 → 카메라별 queue 분리 + 카메라별 backend WS 연결 (multiplexing)
- 카메라별 다른 모델 / 파라미터 → `CAMERA_TRACKERS` 키 확장
- 한 카메라가 backend 와 분리된 추론 경로 (예: GPU 노드 분산) → 메시지 envelope 에 routing key 추가

---

## 2. Video Upload / Result (REST — 배치 분석)

**대상**: Frontend ↔ Backend
**방식**: REST (HTTP/JSON)

### 2-1. POST `/videos` — 업로드

**Request**: `multipart/form-data` (mp4 파일)

**Response: VideoUploadResponse**

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `video_id` | string (UUID4) | Y | 분석 작업 식별자. 이후 GET 폴링에 사용 | `"550e8400-e29b-41d4-a716"` |
| `status` | enum | Y | `queued` \| `processing` \| `done` \| `failed` | `"queued"` |

### 2-2. GET `/videos/{video_id}` — 결과 조회

**Response: VideoResultResponse**

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `video_id` | string | Y | 요청한 작업 ID | `"550e8400-..."` |
| `status` | enum | Y | 현재 상태 | `"done"` |
| `events` | CollisionEvent[] | Y | 감지된 이벤트 목록 (처리 중이면 `[]`) | `[{...}]` |
| `total_frames` | int | Y | 영상 전체 프레임 수 (완료 후 채워짐) | `450` |
| `fps` | float | Y | 영상 원본 fps | `15.0` |

### 2-3. CollisionEvent (배치 — events[] 원소)

스트리밍의 `CollisionAlert` 와 비슷하나 시간 표현이 다름 (`timestamp_sec` = 영상 내 발생 시점, 초).

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `timestamp_sec` | float | Y | 영상 내 발생 시점 (초) | `3.2` |
| `track_ids` | [int, int] | Y | 충돌 위험 쌍 | `[5, 12]` |
| `bbox_a` | [int, int, int, int] | Y | 첫 객체 bbox (x, y, w, h) px | `[120, 80, 60, 90]` |
| `bbox_b` | [int, int, int, int] | Y | 두 번째 객체 bbox | `[170, 85, 55, 88]` |
| `risk_score` | float (0~1) | Y | 위험도 (임계값 이상만 기록) | `0.87` |

---

## 3. Dashboard REST (Backend → Frontend)

대시보드 UI 가 호출하는 조회 API. 모두 **GET** 요청, JSON 응답.

### 3-1. GET `/events` — 이벤트 목록

**Query params**: `limit` (기본 50), `offset`, `risk_min`, `risk_max`, `from`, `to` 등.

**Response: EventsResponse**

| 컬럼명 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `items` | EventItem[] | Y | 페이지 결과 |
| `total` | int | Y | 필터 조건 포함 전체 건수 |
| `limit` | int | Y | 페이지 크기 |
| `offset` | int | Y | 페이지 오프셋 |

**EventItem**

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `id` | int | Y | DB 자동 증가 PK | `1024` |
| `created_at` | datetime (ISO 8601, UTC) | Y | DB 저장 시각 | `"2026-05-18T14:30:25Z"` |
| `frame_id` | int | Y | 알림이 발생한 프레임 | `12345` |
| `track_ids` | int[] | Y | 위험 쌍 (보통 2개) | `[5, 12]` |
| `risk` | float (0~1) | Y | 위험도 | `0.87` |
| `level` | enum | Y | `주의` \| `경고` \| `위험` (risk에서 파생) | `"위험"` |
| `reason` | string \| null | N | 위험 사유 | `"fast_approach"` |
| `ttc_seconds` | float \| null | N | 충돌까지 남은 초 | `1.8` |
| `tracks_snapshot` | object[] \| null | N | 알림 시점 트랙들의 bbox/속도 | `[{track_id:5, ...}]` |
| `ring_buffer` | object[] \| null | N | 직전 N초 추론 결과 배열 | `[{frame_id:12340, ...}]` |
| `episode_id` | string \| null | N | 충돌 에피소드 UUID | `"550e8400-..."` |

**위험 등급 (level) 기준** — `services/backend/main.py` 의 `RISK_THRESHOLDS` 와 동기화 필요:

| level | risk 범위 |
|---|---|
| `주의` | 0.3 ≤ risk < 0.6 |
| `경고` | 0.6 ≤ risk < 0.8 |
| `위험` | 0.8 ≤ risk |

### 3-2. GET `/stats/summary` — 대시보드 KPI

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `today_total` | int | Y | 오늘 0시 UTC 이후 총 이벤트 수 | `42` |
| `by_level` | object | Y | `{주의:int, 경고:int, 위험:int}` | `{주의:20, 경고:15, 위험:7}` |
| `latest_risk` | float \| null | N | 가장 최근 이벤트 risk | `0.87` |

### 3-3. GET `/stats/hourly` — 시간대별 집계

**Query**: `hours` (과거 N시간, 기본 24)

| 컬럼명 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `buckets` | HourlyBucket[] | Y | 이벤트 있는 시간대만 (프론트에서 0 채움) |
| `hours` | int | Y | 조회 범위 |

**HourlyBucket**

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `hour` | datetime (UTC, 분/초=0) | Y | 시간대 시작 | `"2026-05-18T14:00:00Z"` |
| `count` | int | Y | 이벤트 수 | `5` |

### 3-4. GET `/stats/risk-type` — 위험 유형별 도넛 차트

`reason` 필드 → 한국어 레이블 매핑:
- `fast_approach` → 접근
- `collision_path` → 교차
- `sudden_stop` → 추월
- `collision` → 충돌
- 그 외 / null → 기타

| 컬럼명 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `접근` / `교차` / `추월` / `충돌` / `기타` | int | Y | 각 유형별 건수 |
| `total` | int | Y | 전체 합계 |

### 3-5. GET `/stats/risk-history` — 라인 차트

**Query**: `minutes` (과거 N분)

**RiskHistoryPoint**

| 컬럼명 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `timestamp` | datetime (UTC) | Y | 이벤트 발생 시각 |
| `risk` | float (0~1) | Y | 위험도 점수 |

### 3-6. GET `/cameras` — 카메라 목록

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `id` | string | Y | 카메라 식별자 | `"cam-01"` |
| `name` | string | Y | 표시명 | `"입구 카메라"` |
| `stream_url` | string | Y | RTSP 주소 | `"rtsp://..."` |
| `status` | enum | Y | `online` \| `offline` | `"online"` |

### 3-7. GET `/zones` — 구역별 위험 상태

`level` 기준 (해당 구역 최근 N분 이벤트의 최대 risk):
- max_risk < 0.3 → `정상`
- 0.3 ~ 0.6 → `주의`
- 0.6 ~ 0.8 → `위험`
- 0.8 이상 → `긴급`

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `id` | string | Y | 구역 ID | `"zone-01"` |
| `name` | string | Y | 표시명 | `"하역장 A"` |
| `level` | enum | Y | `정상` \| `주의` \| `위험` \| `긴급` | `"위험"` |
| `event_count` | int | Y | 최근 N분 이벤트 수 | `3` |

### 3-8. GET `/heatmap` — 충돌 좌표 히트맵

`predicted_point` 가 있는 이벤트만 집계.

**HeatmapPoint**

| 컬럼명 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `x`, `y` | float | Y | 픽셀 좌표 |
| `weight` | int | Y | 해당 근방 이벤트 수 |

### 3-9. GET `/system/status` — 시스템 상태

| 컬럼명 | 타입 | 필수 | 설명 | 데이터 값 예시 |
|---|---|---|---|---|
| `uptime_seconds` | int | Y | backend 프로세스 시작 후 경과 초 | `86400` |
| `camera_count` | int | Y | 등록된 카메라 수 | `1` |

### 3-10. POST `/admin/cleanup` — 데이터 보존 정책 실행

| 컬럼명 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `deleted` | int | Y | 삭제된 이벤트 수 |
| `retention_days` | int | Y | 적용된 보존 기간 |
| `cutoff` | datetime (UTC) | Y | 이 시각 이전 이벤트가 삭제됨 |

---

## 4. PostgreSQL — collision_events 테이블

**대상**: Backend → PostgreSQL
**방식**: SQLAlchemy ORM (asyncpg driver)
**테이블명**: `collision_events`

**Description**: 충돌 위험 이벤트 영구 저장. 스트리밍 알림 중 임계값 초과한 것만 DB 에 저장. 영상 클립은 NVR 이 담당 — 여기엔 메타데이터만.

| 컬럼명 | 타입 | 필수 | PK | 인덱스 | 설명 |
|---|---|---|---|---|---|
| `id` | INTEGER | Y | ✓ (autoincr) | | DB 자동 증가 PK |
| `created_at` | TIMESTAMPTZ | Y | | `ix_collision_events_created_at` | DB 저장 시각 (서버 now()) |
| `frame_id` | INTEGER | Y | | | 알림 발생 프레임 번호 |
| `message_ts_ms` | BIGINT | Y | | | 원본 메시지 timestamp (epoch ms) |
| `track_ids` | JSONB | Y | | | `[int, int]` 또는 향후 `[int, int, int]` 확장 |
| `risk` | FLOAT | Y | | `ix_collision_events_risk` | 위험도 (0~1) |
| `reason` | VARCHAR(64) | N | | | 위험 사유 |
| `ttc_seconds` | FLOAT | N | | | 충돌까지 남은 초 |
| `predicted_point` | JSONB | N | | | `{x, y, frame_offset}` |
| `tracks_snapshot` | JSONB | N | | | 알림 시점 트랙 스냅샷 배열 |
| `ring_buffer` | JSONB | N | | | 직전 N초 추론 결과 스냅샷 배열 |
| `episode_id` | VARCHAR(36) | N | | | 충돌 에피소드 UUID4 (같은 사건 묶음) |

**인덱스 설계 이유**:
- `created_at` — `GET /events` 의 `ORDER BY created_at DESC` 패턴
- `risk` — risk 범위 필터링 (`risk_min`, `risk_max`)
- PostgreSQL optimizer 가 두 단일 인덱스를 조합 사용

**확장성 메모**:
- `track_ids` 가 JSONB 인 이유: 향후 "3개 이상 객체가 한 위험 군집" 표현 가능
- `image_url` 컬럼은 2026-05-15 제거 — NVR 이 영상 저장 담당

### SQL DDL (참고)

```sql
CREATE TABLE collision_events (
    id              SERIAL PRIMARY KEY,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    frame_id        INTEGER NOT NULL,
    message_ts_ms   BIGINT NOT NULL,
    track_ids       JSONB NOT NULL,
    risk            FLOAT NOT NULL,
    reason          VARCHAR(64),
    ttc_seconds     FLOAT,
    predicted_point JSONB,
    tracks_snapshot JSONB,
    ring_buffer     JSONB,
    episode_id      VARCHAR(36)
);

CREATE INDEX ix_collision_events_created_at ON collision_events (created_at);
CREATE INDEX ix_collision_events_risk       ON collision_events (risk);
```

---

## 5. 스키마 동기화 규칙 (중요)

`DetectionFrame` 관련 타입은 **세 곳** 에 동시에 정의돼 있고, 한쪽 바꾸면 **반드시** 다른 곳도 같이 바꿔야 한다. CI/lint 가 잡지 못하므로 PR 리뷰에서 확인 필요.

| 위치 | 언어 | 역할 |
|---|---|---|
| `services/backend/schemas.py` | Python (Pydantic) | source of truth |
| `services/inference/schemas.py` | Python (Pydantic) | backend 미러 (inference 컨테이너용) |
| `services/frontend/src/types/detection.ts` | TypeScript | 프론트엔드 미러 |

**스키마 변경 PR 체크리스트**:
- [ ] 세 파일 모두 수정?
- [ ] 신규 필드는 backwards-compatible? (Optional / 기본값)
- [ ] `services/backend/db.py` 의 DB 컬럼 영향 없음? 있다면 마이그레이션 추가
- [ ] 이 문서 (docs/communication-interfaces.md) 갱신?

---

## 관련 파일

- [services/backend/schemas.py](../services/backend/schemas.py) — Pydantic 원본
- [services/inference/schemas.py](../services/inference/schemas.py) — inference 미러
- [services/frontend/src/types/detection.ts](../services/frontend/src/types/detection.ts) — TS 미러
- [services/backend/db.py](../services/backend/db.py) — DB 스키마
- [services/backend/main.py](../services/backend/main.py) — REST 엔드포인트 구현
- [docs/architecture.md](architecture.md) — 전체 아키텍처
