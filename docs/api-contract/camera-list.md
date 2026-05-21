# 카메라 목록 + 관리 — 프론트 전달용

> 작성: 2026-05-21. `/api/cameras` 응답 보강 + 카메라 목록 / 상태 / 관리 (CRUD 후속) spec.
> 함께 보면 좋음: [today-kpi-cards.md](today-kpi-cards.md), [recent-alerts-episode-api.md](recent-alerts-episode-api.md)

## 1. 화면 목표

```
┌─ 카메라 목록 ──── 전체: 2 ─┐
│ ● CAM 01  실시간             │
│   1층 자재창고 입구           │
├─────────────────────────────┤
│ ○ CAM 02  오프라인 (연결 실패)│
│   1층 자재 구역               │
├─────────────────────────────┤
│         [카메라 관리]         │
└─────────────────────────────┘
```

- 헤더: 등록된 전체 카메라 수
- 각 항목: CAM 번호 + 위치 라벨 + 상태 (실시간/오프라인)
- 클릭 시 메인 화면에 그 카메라 영상 송출
- "카메라 관리" 버튼 → 추가/수정/삭제 팝업 (CRUD 후속 PR)

## 2. 엔드포인트 — `/api/cameras`

```
GET /api/cameras
```

### 응답 구조

```json
{
  "cameras": [
    {
      "id": "cam-01",
      "name": "CAM 01",
      "location": "1층 자재창고 입구",
      "stream_url": "/stream/cam-01.mjpg",
      "status": "online"
    },
    {
      "id": "cam-02",
      "name": "CAM 02",
      "location": "1층 자재 구역",
      "stream_url": "/stream/cam-02.mjpg",
      "status": "online"
    }
  ],
  "total": 2
}
```

### 필드별 설명

| 필드 | 타입 | 의미 / 화면 활용 |
|------|-----|----------------|
| `id` | string | 카메라 식별자. `cam_id` 와 같은 값. WS / 알림에서 라우팅 키 |
| `name` | string | UI 헤더용 짧은 이름 ("CAM 01") |
| `location` | string \| null | 카메라 설치 위치 라벨 ("1층 자재창고 입구"). null = 옛/미설정 — frontend 가 cam_id fallback |
| `stream_url` | string | **MJPEG 경로** ("/stream/cam-01.mjpg"). RTSP URL 아님 — 브라우저는 RTSP 직접 못 봐서 backend 가 MJPEG endpoint 로 통일. `<img src={stream_url}>` 그대로 사용 가능 |
| `status` | "online" \| "offline" | 백엔드 측 *등록 상태* (실제 영상 가용성 아님 — 아래 §3 참고) |
| `total` | int | 등록된 카메라 수 |

## 3. 오프라인 / 연결 실패 표시 — frontend 측 감지

⚠ backend 의 `status` 필드는 **"등록되어 있음"** 의미 — *실제 영상 가용성* 은 별도. backend 가 `status: "online"` 으로 보내도 실제 stream 이 끊겨있을 수 있음 (RTSP 미설정, mock-camera 다운 등).

→ frontend 가 **실제 영상 받을 때 가용성 감지** 해서 *"오프라인" 또는 "연결 실패"* 표시:

```tsx
function CameraItem({ cam }: { cam: CameraInfo }) {
  const [streamFailed, setStreamFailed] = useState(false)

  const realStatus = streamFailed
    ? "오프라인 (연결 실패)"
    : cam.status === "online" ? "실시간" : "오프라인"

  return (
    <div>
      <img
        src={cam.stream_url}
        alt={cam.name}
        onError={() => setStreamFailed(true)}
        onLoad={() => setStreamFailed(false)}
        style={{ display: "none" }}   // 메인 화면에 별도 큰 표시. 여기선 가용성 감지만
      />
      <div>{cam.name} — {realStatus}</div>
      <div>{cam.location ?? cam.id}</div>
    </div>
  )
}
```

또는 *WS 메시지가 30초 안 들어오면* 그 카메라 오프라인 으로 추정 (더 정확):

```typescript
// useDetectionStream 안에서 cam_id 별 마지막 메시지 시각 추적
const [lastSeen, setLastSeen] = useState<Record<string, number>>({})

// 매 5초마다 30초 이상 무소식인 cam_id 를 "오프라인" 으로
const offlineIds = useMemo(() => {
  const now = Date.now()
  return Object.entries(lastSeen)
    .filter(([_, ts]) => now - ts > 30_000)
    .map(([id]) => id)
}, [lastSeen])
```

## 4. 카메라 선택 → 메인 화면 송출

```typescript
const [selectedCamId, setSelectedCamId] = useState("cam-01")

// 카메라 목록 클릭 시
<CameraItem
  cam={cam}
  onClick={() => setSelectedCamId(cam.id)}
  isSelected={selectedCamId === cam.id}
/>

// 메인 VideoPanel
const selectedCam = cameras.find(c => c.id === selectedCamId)
<img src={selectedCam?.stream_url} />
```

WS 메시지 필터링도 `selectedCamId` 기준:
```typescript
ws.onmessage = (e) => {
  const frame = JSON.parse(e.data)
  if (frame.cam_id !== selectedCamId) return    // 선택 안 한 카메라 무시
  // ... 화면 갱신
}
```

## 5. "카메라 관리" 버튼 — CRUD (후속 PR)

현재 *frontend 만 더미 UI*. backend 측 endpoint 는 후속 PR 예정 (HANDOFF.md 의 "보류" 항목).

### 5.1 화면 (팝업)

```
┌── 카메라 관리 ──────────────────────────────────────────┐
│ 카메라 ID  카메라명(위치)         현재상태  스트림(주소)  │
├──────────────────────────────────────────────────────┤
│ cam-01     1층 자재창고 입구       실시간   /stream/...  │
│ cam-02     1층 자재 구역           오프라인  /stream/...  │
├──────────────────────────────────────────────────────┤
│   [추가]   [수정]   [삭제]                              │
└──────────────────────────────────────────────────────┘
```

### 5.2 동작 (현 단계 — frontend 더미)

```typescript
// 더미 — backend endpoint 생기면 fetch 로 교체.
const [localCameras, setLocalCameras] = useState<CameraInfo[]>([])

function addCamera(name: string, location: string, stream_url: string) {
  const id = `cam-${String(localCameras.length + 1).padStart(2, "0")}`
  setLocalCameras([...localCameras, {
    id, name, location, stream_url, status: "online",
  }])
}

function deleteCamera(id: string) {
  setLocalCameras(localCameras.filter(c => c.id !== id))
}
```

### 5.3 후속 backend endpoint (예고)

```
POST   /api/cameras
PUT    /api/cameras/{cam_id}
DELETE /api/cameras/{cam_id}
```

**입력 (POST/PUT)**:
```json
{
  "name": "CAM 03",
  "location": "2층 출하 구역",
  "stream_url": "rtsp://...",        // RTSP 원본 입력
  "status": "online"
}
```

backend 가 RTSP → MJPEG 경로 매핑은 자체 처리 (등록 시 inference 측 RTSP_URLS env 갱신 + 컨테이너 재시작 필요할 수도).

## 6. 데이터 정합성 — `/cameras` ↔ inference 실제 스트림

⚠ 현재 known issue:
- `/api/cameras` 응답: `cam-01`, `cam-02` 둘 다 반환
- `docker-compose.yml` 의 `RTSP_URLS` 기본값: **`cam-01` 만** (cam-02 라인은 주석)

→ frontend 가 cam-02 의 stream_url 을 요청해도 404 / 연결 실패 가능. 운영 시:
- (a) docker-compose 의 `RTSP_URLS` 에 cam-02 추가 (주석 해제)
- (b) frontend 가 *실제 가용성 감지* 로 "오프라인" 표시 (위 §3)

현 단계는 (b) 채택. `/api/cameras` 는 *등록된 모든 카메라* 보여주고, *실제 가용성* 은 frontend 가 onError 로 처리.

## 7. backend 가 못 채우는 정보 (현 시점)

| 정보 | 현재 처리 | 후속 |
|------|--------|------|
| 카메라 추가/수정/삭제 (CRUD) | frontend 더미 UI | 후속 PR — POST/PUT/DELETE endpoint + DB 테이블 |
| 실제 stream 가용성 (`status` 신뢰성) | frontend 측 `<img onError>` 감지 | backend health check (periodic) |
| 카메라 위치 라벨 (지금 backend 가 채움) | ✓ 채워짐 | — |

## 8. 변경/추가 요청

이 spec 의견 있으면 PR 댓글로. CRUD 우선순위, 가용성 감지 방식 등 frontend 측 요구 우선 반영.
