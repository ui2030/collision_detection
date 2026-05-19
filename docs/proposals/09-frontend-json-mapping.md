# Proposal 09 — Frontend ↔ Inference JSON 필드 매핑

> 프론트엔드 요청 필드와 현재 inference `DetectionFrame` 스키마의 매핑.
> 차이점 확인 + 추가 작업 항목 정리.

## 매핑 표

| 프론트 요청 필드                                   | inference 현재 제공                                | 상태                                                                                      |
| -------------------------------------------------- | -------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `camera_id`                                        | `cam_id` (snake_case)                              | ✅ 있음. 이름만 다름 (`camera_id` vs `cam_id`)                                            |
| `frame_idx`                                        | `frame_id`                                         | ✅ 있음 (이름만 다름)                                                                     |
| `timestamp_sec` (초)                               | `timestamp` (epoch ms)                             | ⚠ **단위 다름** — 초 vs 밀리초                                                            |
| `frame_size: { w, h }`                             | ❌ 없음                                            | ⚠ **추가 필요** — bbox 스케일링 필수                                                      |
| `objects[]`                                        | `tracks[]`                                         | ✅ 있음 (배열 이름만 다름)                                                                |
| `objects[].id`                                     | `tracks[].track_id`                                | ✅ 있음 (이름만 다름)                                                                     |
| `objects[].class`                                  | `tracks[].class_name`                              | ✅ 있음. 값 = `"forklift"` / `"person"` (소문자)                                          |
| `objects[].bbox: [x1, y1, x2, y2]`                 | `tracks[].bbox: { x, y, width, height }`           | ⚠ **포맷 다름** — xyxy 배열 vs xywh 객체                                                  |
| `objects[].conf`                                   | `tracks[].confidence`                              | ✅ 있음 (이름만 다름)                                                                     |
| `objects[].state: "active" \| "predict" \| "lost"` | ❌ 명시 필드 없음                                  | ⚠ **추가 필요**. 현재는 `confidence == 0.0` 이 Lost (암묵)                                |
| `objects[].velocity: { vx, vy }`                   | `tracks[].direction: { vx, vy }`                   | ✅ 있음. **단위 = px/frame** (px/sec 아님 주의)                                           |
| `objects[].asset_id` / `forklift_code`             | ❌ 없음                                            | ⚠ inference 는 모름. **backend 가 track_id → asset_id 매핑** 권장                         |
| `collisions[]`                                     | `alerts[]`                                         | ✅ 있음 (배열 이름만 다름)                                                                |
| `collisions[].fk_id`, `ps_id`                      | `alerts[].track_ids: [a, b]` (tuple)               | ⚠ **포맷 다름**. 현재는 클래스 정보 없이 ID 쌍만. **`track_classes` 신규 필드 추가 제안** |
| `collisions[].ttc_sec`                             | `alerts[].ttc_seconds`                             | ✅ 있음 (이름만 다름)                                                                     |
| `collisions[].collision_point: [x, y]`             | `alerts[].predicted_point: { x, y, frame_offset }` | ✅ 있음 (frame_offset 추가로 가짐)                                                        |
| `collisions[].distance_px`                         | ❌ 없음                                            | ⚠ **추가 가능** — bbox 중심 거리 계산해 채움                                              |
| `collisions[].detected_by`                         | `alerts[].reason`                                  | ✅ 있음. 값 = `"fast_approach"` / `"collision_path"` / `"sudden_stop"` / `"collision"`    |

## 범례

- ✅ 있음 — 그대로 매핑 가능 (이름/포맷만 다를 수 있음)
- ⚠ 추가/변경 필요 — 다음 PR 에서 처리

## inference 가 추가로 제공하는 필드 (요청엔 없지만 활용 가능)

요청 목록엔 없지만 현재 `DetectionFrame` 에 이미 포함되어 송출되는 필드들 — 프론트가 활용 여부 결정.

| 필드                                        | 의미                                                                                                                                                | 활용 아이디어                                                                       |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `tracks[].risk`                             | 객체 단위 위험도 (0.0 ~ 1.0). 없으면 `null`.                                                                                                        | 객체 박스 색상 변화 (안전/주의/위험), 개별 객체 상세 패널                           |
| `tracks[].predicted_path: PredictedPoint[]` | 미래 N 프레임 후 예측 좌표 리스트. 각 원소 `{x, y, frame_offset}`. forklift 만 채워짐.                                                              | **점선 화살표 / 도달 영역 시각화** — Seungbo 원본의 "reachable zone" 와 동일 데이터 |
| `alerts[].prediction_confidence`            | 예측 자체의 신뢰도 (0.0 ~ 1.0). 관측 frame 적거나 궤적 불규칙하면 낮음. `risk` 와 별개 — risk=얼마나 위험, prediction_confidence=예측이 얼마나 정확 | 충돌 배너에 "예측 신뢰도 72%" 같이 표시                                             |
| `ring_buffer: object[] \| null`             | 충돌 발생 시에만 채워지는 직전 N초 추론 결과 스냅샷 배열                                                                                            | **사고 리플레이 / DB 저장용** — 프론트 직접 렌더보다 backend 가 사용                |
| `episode_id: string \| null`                | 같은 충돌 사건 묶음 UUID (UUID4). 같은 에피소드의 모든 프레임이 동일 ID.                                                                            | "사건 단위" 알림 그룹핑 — "이 알림은 사건 #A1B2 의 5번째" 같이                      |

### 권장 활용 (특히 `predicted_path`)

`predicted_path` 는 Seungbo 원본에서 OpenCV 로 점선 화살표 + GPS pulse 동심원으로 그리던 "reachable zone" 의 좌표 데이터.

```json
"predicted_path": [
  { "x": 416, "y": 192, "frame_offset": 30 },   // 30 frame 후 (30fps → 1초 후)
  { "x": 512, "y": 204, "frame_offset": 60 }    // 60 frame 후 (2초 후)
]
```

→ SVG `<path>` + `marker-end` 로 화살표 그리거나, `<circle>` 동심원으로 zone 표시 가능.
→ 정지 트랙 (`v_mag < 1.0 px/frame`) 은 `[]` 빈 배열 (예측 의미 없음).

## 다음 작업 (inference 측 추가 예정)

1. `frame_size: { w, h }` — `DetectionFrame` 에 신규 필드
2. `tracks[].state: "active" \| "predict" \| "lost"` — 명시 필드
3. `alerts[].track_classes: [str, str]` — 충돌 쌍의 클래스 명시
4. `alerts[].distance_px` — bbox 중심 거리 (옵션)

위 4개를 한 PR 로 묶어 처리 예정 (`feat(schema): frame_size + state + track_classes + distance_px`).

## 단위 / 명명 합의 필요

| 항목                         | inference 측 의견                                            |
| ---------------------------- | ------------------------------------------------------------ |
| `camera_id` vs `cam_id`      | `cam_id` 유지 (PR #55 부터 적용 중, 변경 비용 큼)            |
| `frame_idx` vs `frame_id`    | `frame_id` 유지 (정수 ID 라 idx 보다 명확)                   |
| `timestamp` 단위 (ms vs sec) | ms 유지 (epoch milliseconds 가 표준) — frontend 에서 `/1000` |
| `bbox` xyxy vs xywh          | `{x, y, width, height}` 유지 — width/height 의미 명확        |
| `tracks` vs `objects`        | `tracks` 유지 (BoT-SORT 의 "track" 용어와 일관)              |
| `direction` vs `velocity`    | `direction` 유지 (단위 px/frame 강조)                        |

→ **이름은 거의 그대로 유지** + frontend 가 adapter 함수 1개로 자기 형식 변환 권장. 양쪽 자주 바꾸는 게 더 비용.

다른 의견 있으면 알려주세요.

## 정렬 후 예상 JSON (참고)

```json
{
  "cam_id": "cam-01",
  "frame_id": 123,
  "timestamp": 1747800000123,
  "frame_size": { "w": 1280, "h": 720 },
  "tracks": [
    {
      "track_id": 7,
      "class_name": "forklift",
      "bbox": { "x": 320, "y": 180, "width": 140, "height": 180 },
      "direction": { "vx": 3.2, "vy": 0.4 },
      "confidence": 0.91,
      "state": "active",
      "risk": null,
      "predicted_path": [
        { "x": 416, "y": 192, "frame_offset": 30 },
        { "x": 512, "y": 204, "frame_offset": 60 }
      ]
    }
  ],
  "alerts": [
    {
      "track_ids": [7, 12],
      "track_classes": ["forklift", "person"],
      "risk": 0.87,
      "reason": "fast_approach",
      "ttc_seconds": 1.42,
      "predicted_point": { "x": 510, "y": 290, "frame_offset": 42 },
      "prediction_confidence": 0.72,
      "distance_px": 38.5
    }
  ],
  "ring_buffer": null,
  "episode_id": null
}
```

## 관련 파일

- [docs/communication-interfaces.md](../communication-interfaces.md) — 전체 통신 인터페이스 명세
- [services/backend/schemas.py](../../services/backend/schemas.py) — Pydantic 모델 (source of truth)
- [services/inference/schemas.py](../../services/inference/schemas.py) — inference 미러
- [services/frontend/src/types/detection.ts](../../services/frontend/src/types/detection.ts) — TypeScript 미러
