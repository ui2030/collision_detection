# Pydantic 입문 — 무엇이고 왜 쓰는가

> backend / inference 의 거의 모든 데이터 모델 (`schemas.py`) 이 Pydantic. FastAPI 가 자동
> 활용해서 검증 + Swagger 문서까지 만들어줌.

## 1. 한 줄 요약

Pydantic = **타입 힌트 기반 자동 데이터 검증 + 직렬화** 라이브러리. "Python class 정의만 하면 JSON ↔ 객체 변환과 검증을 알아서 해줌".

## 2. 왜 쓰는가

### 2.1. 만약 Pydantic 이 없다면

```python
def upload_video(data: dict):
    video_id = data.get("video_id")
    status = data.get("status")
    if not isinstance(video_id, str):
        raise ValueError("video_id must be string")
    if status not in ("queued", "processing", "done", "failed"):
        raise ValueError("invalid status")
    # ... 검증 코드 매번 반복
```

### 2.2. Pydantic 이 있으면

```python
from pydantic import BaseModel
from typing import Literal

class VideoUpload(BaseModel):
    video_id: str
    status: Literal["queued", "processing", "done", "failed"]

# 사용:
data = VideoUpload(video_id="abc", status="queued")  # OK
data = VideoUpload(video_id=123, status="queued")    # ValidationError 자동 발생
data = VideoUpload(video_id="abc", status="weird")   # ValidationError 자동 발생
```

타입 정의 = 검증 로직. 중복 제거 + 휴먼 에러 줄임.

## 3. 핵심 — Pydantic 이 자동으로 해주는 것

| 자동 처리 | 설명 |
|---|---|
| **타입 검증** | int 필드에 string 들어오면 자동으로 거부 (또는 가능하면 변환) |
| **필수/옵셔널 구분** | `field: int` 는 필수, `field: int \| None = None` 는 옵셔널 |
| **JSON 직렬화** | `model.model_dump_json()` 으로 dict → JSON 한 번에 |
| **JSON 역직렬화** | `Model.model_validate_json(s)` 로 JSON → 객체 한 번에 |
| **중첩 모델** | `bbox: BBox` 가 자동으로 BBox 생성자 호출 |
| **기본값** | `value: int = 0` 으로 default |
| **검증 메시지** | 어떤 필드가 왜 잘못됐는지 자세한 에러 |

## 4. dataclass / dict 와의 차이

### 4.1. 일반 dict

```python
data = {"video_id": "abc", "status": "queued"}
# 키 / 값 타입 / 필수 여부 모두 컨벤션. IDE 자동완성 X. 검증 X.
```

### 4.2. dataclass (Python 표준)

```python
from dataclasses import dataclass

@dataclass
class VideoUpload:
    video_id: str
    status: str

VideoUpload(video_id=123, status="queued")
# OK 그대로 통과 — 타입 힌트는 검증 안 됨. 그냥 attribute 만 만듦.
```

### 4.3. Pydantic

```python
from pydantic import BaseModel

class VideoUpload(BaseModel):
    video_id: str
    status: str

VideoUpload(video_id=123, status="queued")
# Pydantic 이 int → str 자동 변환 시도 (관대 모드).
# Strict 모드면 ValidationError.
```

→ **Pydantic = dataclass + 자동 검증/직렬화**.

## 5. FastAPI 와의 통합 (핵심 이유)

FastAPI 는 Pydantic 을 **모르고는 살 수 없는 정도로** 깊이 통합돼 있다.

```python
from fastapi import FastAPI
from pydantic import BaseModel

class VideoUploadRequest(BaseModel):
    title: str
    duration_sec: int

class VideoUploadResponse(BaseModel):
    video_id: str
    status: str

app = FastAPI()

@app.post("/videos", response_model=VideoUploadResponse)
def upload(req: VideoUploadRequest) -> VideoUploadResponse:
    return VideoUploadResponse(video_id="abc", status="queued")
```

이 코드 하나로:
- ✅ 요청 본문 자동 파싱 + 검증 (잘못된 JSON → 422)
- ✅ 응답 자동 직렬화 (객체 → JSON)
- ✅ http://localhost:8080/docs (Swagger UI) 자동 생성 — 모델 모양 + 예시 다 보임
- ✅ http://localhost:8080/openapi.json (OpenAPI 스펙) 자동 생성

→ frontend 담당자가 별도 API 문서 안 봐도 /docs 만 보면 됨.

## 6. Pydantic v2 — 우리가 쓰는 버전

Pydantic v1 → v2 (2023) 메이저 버전업. 우리는 **v2** 사용. 차이점:

| | v1 | v2 |
|---|---|---|
| 직렬화 | `.dict()` / `.json()` | `.model_dump()` / `.model_dump_json()` |
| 역직렬화 | `parse_obj()` | `model_validate()` |
| 검증자 | `@validator` | `@field_validator` / `@model_validator` |
| 속도 | 순수 Python | Rust 코어 (10-50배 빠름) |
| 설정 | `class Config:` | `model_config = ConfigDict(...)` |

→ 인터넷 예제가 v1 일 수 있으니 **v2 기준 문법 확인** 필요. 공식 docs 항상 v2.

## 7. 자주 쓰는 패턴

### 7.1. Field — 추가 검증 / 메타데이터

```python
from pydantic import BaseModel, Field

class Track(BaseModel):
    risk: float = Field(..., ge=0.0, le=1.0)  # 0.0 ≤ risk ≤ 1.0 강제
    # ge=0.0: greater-equal
    # le=1.0: less-equal
    # ...    : 필수 (default 없음)
```

### 7.2. Optional / Nullable

```python
class Track(BaseModel):
    risk: float | None = None    # None 허용 (옵셔널)
    name: str = "anonymous"      # default 있음 (생략 가능)
```

### 7.3. 중첩 모델

```python
class BBox(BaseModel):
    x: float
    y: float

class Track(BaseModel):
    track_id: int
    bbox: BBox    # 중첩 — JSON {"bbox": {"x":1, "y":2}} 자동 변환

# 사용:
t = Track(track_id=5, bbox={"x":1, "y":2})  # dict 도 자동 변환됨
t = Track(track_id=5, bbox=BBox(x=1, y=2))  # 명시적 객체 생성도 OK
```

### 7.4. JSON 직렬화 옵션

```python
model.model_dump()                   # dict 반환
model.model_dump_json()              # JSON 문자열 반환
model.model_dump_json(exclude_none=True)  # None 필드 제외 (우리 streaming 에서 사용)
model.model_dump_json(indent=2)      # 사람이 읽기 좋게
```

## 8. 우리 프로젝트에서의 사용

`services/backend/schemas.py` — 모든 데이터 형태 정의. 두 가지 흐름:

```python
# Streaming (실시간 WebSocket)
class DetectionFrame(BaseModel):
    frame_id: int
    timestamp: int
    tracks: list[Track]
    alerts: list[CollisionAlert]

# Batch (REST API)
class CollisionEvent(BaseModel):
    timestamp_sec: float
    track_ids: tuple[int, int]
    risk_score: float
```

`services/backend/main.py`:
```python
@app.post("/videos", response_model=VideoUploadResponse)  # 응답 검증
def upload() -> VideoUploadResponse: ...
```

`services/backend/streaming.py`:
```python
await ws.send_text(frame.model_dump_json(exclude_none=True))
```

## 9. 자주 막히는 부분

### 9.1. `model_dump_json()` 의 None 처리

기본은 None 을 JSON `null` 로 직렬화. frontend 가 `?:` 옵셔널 (undefined 의미) 로 받으면 `null != undefined` 라 버그.
→ `exclude_none=True` 옵션으로 해결. 자세한 배경: [16-typescript-primer.md](16-typescript-primer.md).

### 9.2. v1 / v2 혼동

`from pydantic.v1 import ...` 같은 import 가 인터넷 예제에 자주 등장. **v2 만 사용**. 그냥 `from pydantic import BaseModel`.

### 9.3. 너무 엄격 / 너무 느슨

```python
class Strict(BaseModel):
    model_config = {"strict": True}    # 문자열 "5" → int 5 변환도 거부
    age: int

class Loose(BaseModel):
    age: int    # default — "5" → 5 자동 변환됨
```

API 입력 검증에는 strict 가 안전. 우리는 default (관대) 사용 중.

## 10. 결정 요약

```
필요: API 요청/응답 + WebSocket 메시지의 검증 + 직렬화 + 자동 문서화
공급: Pydantic — FastAPI 표준, v2 빠름, 모든 게 type-hint 기반
→ FastAPI 쓰는 이상 거의 강제. dataclass 와 비교 무의미.
```

## 관련 파일

- [`services/backend/schemas.py`](../../services/backend/schemas.py) — 우리 모든 Pydantic 모델
- [`services/backend/main.py`](../../services/backend/main.py) — `response_model=` 사용 예
- [`services/backend/streaming.py`](../../services/backend/streaming.py) — `model_dump_json(exclude_none=True)` 사용
- 공식: https://docs.pydantic.dev/latest/
