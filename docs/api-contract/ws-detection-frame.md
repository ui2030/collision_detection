# WebSocket `/ws/detect` 메시지 형식 — 프론트 전달용

> 작성: 2026-05-21. 프론트 형 요청 #4 (WebSocket DetectionFrame 필드 + 형식 확인) 대응.
> 함께 보면 좋음: [camera-list.md](camera-list.md), [recent-alerts-episode-api.md](recent-alerts-episode-api.md), [today-kpi-cards.md](today-kpi-cards.md)

## 1. 배경

`/ws/detect` 는 frontend 가 *실시간 화면* 그리기 위해 받는 가장 중요한 stream. 매 프레임마다 *snapshot* (한 메시지 = 한 프레임 전체 상태) 으로 흘러옴.

이 doc 의 목적: **프론트 형이 예시한 형식 vs *실제 backend 가 보내는* 형식 차이 명확화** + frontend 사용 가이드.

## 2. 엔드포인트

```
WS  /ws/detect
```

(Vite proxy: `/ws/* → ws://backend:8080/ws/*`)

frontend 가 연결 후 별도 subscribe 메시지 없음 — 연결만 하면 매 프레임 broadcast 수신.

## 3. 메시지 구조 — 실제 *예시* JSON (반드시 이 형식)

```json
{
  "cam_id": "cam-01",
  "frame_id": 12345,
  "timestamp": 1779261195919,
  "frame_size": {
    "w": 1022,
    "h": 502
  },
  "tracks": [
    {
      "track_id": 7,
      "class_name": "forklift",
      "bbox": {
        "x": 694.21,
        "y": 0.16,
        "width": 193.89,
        "height": 187.24
      },
      "direction": {
        "vx": -3.91,
        "vy": 0.73
      },
      "confidence": 0.699,
      "risk": 0.42,
      "predicted_path": [
        { "x": 673.86, "y": 115.68, "frame_offset": 30 },
        { "x": 556.56, "y": 137.58, "frame_offset": 60 }
      ],
      "state": "active"
    },
    {
      "track_id": 23,
      "class_name": "person",
      "bbox": {
        "x": 839.35,
        "y": 125.61,
        "width": 41.65,
        "height": 68.98
      },
      "direction": null,
      "confidence": 0.79,
      "risk": null,
      "predicted_path": [],
      "state": "active"
    }
  ],
  "alerts": [
    {
      "track_ids": [7, 23],
      "track_classes": ["forklift", "person"],
      "risk": 0.92,
      "reason": "imminent",
      "ttc_seconds": 1.2,
      "predicted_point": {
        "x": 765.4,
        "y": 75.6,
        "frame_offset": 36
      },
      "prediction_confidence": null,
      "distance_px": 184.3
    }
  ],
  "episode_id": "5f9d8e2a-3c4b-4d5e-9f6a-1b2c3d4e5f6a",
  "ring_buffer": null
}
```

> 💡 `episode_id` 와 `ring_buffer` 는 *충돌 에피소드 활성 중이거나 종료 프레임* 에만 채워짐. 평상시엔 둘 다 `null` / 응답에서 누락 (`exclude_none=True`). §4 의 표 + §7 의 에피소드 그룹핑 설명 참고.

## 4. 필드별 *실제 형식* 명확화 — 프론트 형 예시와 차이

| 필드 | 프론트 형 예시 (참고) | **실제 backend 형식** | 차이 |
|------|------------------|------------------|------|
| `frame_size` | `{width, height}` | **`{w, h}`** | 키 이름 짧음 |
| `tracks[].bbox` | `[100, 200, 300, 400]` (배열) | **`{x, y, width, height}` (객체)** | 객체 형식. `width/height` 는 *크기*, 끝점이 아님 |
| `tracks[].direction` | `{vx, vy}` | ✓ 동일 | 첫 frame 은 `null` |
| `tracks[].class_name` | `"forklift"` | ✓ 동일 | — |
| `alerts[].track_ids` | `[7, 23]` | ✓ 동일 | — |
| `cam_id` | `"cam-01"` | ✓ 동일 | — |
| `episode_id` | (없었음) | **`string \| null`** — 에피소드 활성 중에만 채워짐. 같은 UUID = 같은 사고 | 사건 그룹핑용 신규 필드 |
| `ring_buffer` | (없었음) | **`list[dict] \| null`** — 에피소드 *종료* 프레임에만 채워짐. 직전 N초 스냅샷 배열 | 사후 리플레이용 신규 필드 |

→ **현재 형식 유지** 입니다 (3-way schema mirror 비용 + 의미 명확성 보존). 프론트 형 코드는 *작은 어댑터 함수* 로 변환 가능 (§5).

## 5. 변환 어댑터 (필요 시)

만약 frontend 코드가 *배열 bbox* 또는 *width/height 키* 로 통일하고 싶으면 한 줄 어댑터:

```typescript
import type { Track, BBox } from "@/types/detection"

// bbox 객체 → [x1, y1, x2, y2] 배열
function bboxToArray(b: BBox): [number, number, number, number] {
  return [b.x, b.y, b.x + b.width, b.y + b.height]
}

// frame_size 키 길이 변환
function frameSizeAlias(fs: { w: number; h: number }) {
  return { width: fs.w, height: fs.h }
}
```

→ 어디든 *받는 부분 한 곳* 에서 변환하면 내부 코드는 원하는 형식 사용 가능.

## 6. 안정성 보장 — 3-way schema mirror

이 형식은 **세 곳에서 일치** 보장:

```
services/inference/schemas.py    ← producer (실제 메시지 생성)
services/backend/schemas.py      ← backend (그대로 forward)
services/frontend/src/types/detection.ts  ← frontend TypeScript 미러
```

한 곳에서 필드 추가/변경 시 세 곳 모두 수정 (= "3-way mirror"). 한쪽만 바꾸면 다른 쪽이 *unknown field 무시* 해서 데이터 손실. 자세한 정책: [PR #72 commit message](https://github.com/leon4study/collision_detection/pull/72).

> ⚠ Pydantic v2 의 `model_copy(update={...})` 는 **모델에 정의돼 있지 않은 필드를 silently 버립니다.** server.py 가 `update={"episode_id": ..., "ring_buffer": ...}` 로 추가해도 schemas.py 의 DetectionFrame 에 두 필드가 *없으면* WS payload 에서 누락. 이 spec 의 모든 필드는 *반드시 inference/schemas.py 에 먼저 선언* 되어 있어야 함.

## 7. 에피소드 그룹핑 + ring_buffer 사용 가이드

`episode_id` 와 `ring_buffer` 는 *충돌 에피소드 (hysteresis 머신 기반)* 의 시각화/저장 인터페이스.

### 7.1 에피소드 라이프사이클

inference 의 server.py 가 매 프레임 risk 를 보고 다음 머신 동작:

```
risk < 0.3  →  에피소드 없음. episode_id / ring_buffer 둘 다 null.
risk ≥ 0.6  →  에피소드 시작 (또는 활성 유지). episode_id = UUID4 생성/유지.
                 매 프레임에 episode_id 실어 보냄. ring_buffer 는 아직 null.
risk < 0.3  →  에피소드 종료 프레임. episode_id + ring_buffer (10초치) 같이 실어 보냄.
                 그 다음 프레임부터 다시 null.
```

→ frontend 는 같은 `episode_id` 의 프레임들을 *하나의 사고* 로 묶어서 알림 배너 표시 (같은 사고가 끝나기 전엔 새 알림 안 띄움 등).

### 7.2 ring_buffer 형식

에피소드 종료 프레임에만 1번 첨부. 직전 ~10초 (`RING_BUFFER_SECONDS` env) 의 추론 결과 snapshot 배열:

```json
"ring_buffer": [
  {
    "frame_id": 12330,
    "timestamp": 1779261195419,
    "tracks": [
      { "track_id": 7, "class_name": "forklift", "bbox": {...}, "risk": 0.78, "vx": -3.2, "vy": 0.5 }
    ]
  },
  ...
]
```

용도:
- 사후 리플레이 (사고 직전 N초 무엇이 일어났는지 시각 분석)
- 학습 데이터 수집
- backend 가 DB 의 collision_events.ring_buffer JSONB 컬럼에 저장 (별도 endpoint `/events/{id}/ring_buffer` 통해 조회 가능)

### 7.3 frontend 사용 패턴

```typescript
const seenEpisodes = new Set<string>()

ws.onmessage = (e) => {
  const frame: DetectionFrame = JSON.parse(e.data)

  // 같은 에피소드 첫 등장 시에만 배너 표시
  if (frame.episode_id && !seenEpisodes.has(frame.episode_id)) {
    seenEpisodes.add(frame.episode_id)
    showCollisionBanner({ episode: frame.episode_id, ... })
  }

  // 에피소드 종료 프레임 (ring_buffer 채워짐) → 사후 모달 띄울 수도
  if (frame.ring_buffer) {
    queueReplayModal(frame.episode_id!, frame.ring_buffer)
  }
}
```

## 8. frontend 사용 예시 (TypeScript)

```typescript
import type { DetectionFrame } from "@/types/detection"

const ws = new WebSocket(`ws://${location.host}/ws/detect`)

ws.onmessage = (e) => {
  const frame: DetectionFrame = JSON.parse(e.data)

  // 1. 카메라 필터
  if (frame.cam_id !== selectedCamId) return

  // 2. frame_size 로 SVG viewBox 설정 (영상 좌표계와 일치)
  setViewBox(`0 0 ${frame.frame_size.w} ${frame.frame_size.h}`)

  // 3. 트랙 박스 그리기
  for (const track of frame.tracks) {
    drawBox({
      x: track.bbox.x,
      y: track.bbox.y,
      width: track.bbox.width,
      height: track.bbox.height,
      label: `${track.class_name} #${track.track_id}`,
      style: track.state === "predict" ? "dashed" : "solid",
    })

    // 4. 방향 화살표 (direction 있을 때만)
    if (track.direction) {
      drawArrow({
        from: { x: track.bbox.x + track.bbox.width / 2, y: track.bbox.y + track.bbox.height / 2 },
        vx: track.direction.vx,
        vy: track.direction.vy,
      })
    }
  }

  // 5. 충돌 알림 (있을 때만)
  for (const alert of frame.alerts) {
    showCollisionWarning({
      pair: alert.track_classes,   // ["forklift", "person"]
      risk: alert.risk,             // 0~1
      ttc: alert.ttc_seconds,
      at: alert.predicted_point,
    })
  }
}
```

## 9. 메시지 빈도 / 부하

- 보통 30 fps (mock-camera 기준) → 매 ~33ms 마다 1 메시지
- backend 의 `PUSH_EVERY_N_FRAMES` (`.env`, 기본 `2`) → 실제 frontend 가 받는 빈도 ~15 메시지/초
- 한 메시지 크기: 트랙 수에 비례. forklift 2 + person 2 = ~1KB JSON. 트랙 10개 = ~3KB

frontend 가 *매 메시지 React state 업데이트* 하면 부담 큼 → throttle / requestAnimationFrame 사용 권장.

## 10. 변경/추가 요청

이 형식 변경, 필드 추가, 직렬화 방식 변경 등 frontend 요구는 PR 댓글로. *3-way mirror* 비용 큰 변경은 backend/inference 협의 후 결정.
