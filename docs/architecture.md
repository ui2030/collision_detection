# Architecture

> 마지막 업데이트: 2026-05-18
> 실제 동작 중인 서비스 기준. Phase 3(실추론) 연결 전까지는 inference 가 더미 데이터를 생성.

## 다이어그램 (Mermaid)

> GitHub / VS Code (Mermaid 확장) 에서 자동 렌더링. mermaid.live 에 붙여 PNG/SVG 추출 가능.

### 전체 시스템

```mermaid
flowchart TB
    User([사용자 브라우저])

    subgraph Docker["Docker network: cd-net"]
        Mock["mock-camera<br/>(mediamtx)<br/>:8554"]
        Infer["inference<br/>FastAPI + OpenCV<br/>(Phase 3: + YOLO + DeepSORT)<br/>:8000"]
        Backend["backend<br/>FastAPI<br/>:8080"]
        Frontend["frontend<br/>Nginx + React<br/>:80"]
        Postgres[("postgres:16<br/>collision_events<br/>:5432")]
    end

    subgraph Volumes["Host volumes"]
        DataDir["./data"]
        ModelsDir["./models"]
        PgVol["pg_data (named)"]
    end

    User -- "HTTP/WS<br/>host :8501" --> Frontend
    Frontend -- "/api/* (REST)<br/>/ws/detect (WS)" --> Backend
    Mock -. "RTSP stream<br/>rtsp://mock-camera:8554/test-cam" .-> Infer
    Infer -- "WS push<br/>/internal/ingest<br/>DetectionFrame JSON" --> Backend
    Infer -. "/stream/{cam_id}.mjpg<br/>(MJPEG)" .-> Frontend
    Backend -- "broadcast<br/>/ws/detect" --> Frontend
    Backend -- "asyncpg + SQLAlchemy<br/>INSERT alerts" --> Postgres

    Postgres --- PgVol
    Backend -. "/app/data" .- DataDir
    Infer -. "/app/data" .- DataDir
    Infer -. "/app/models" .- ModelsDir

    classDef container fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#000
    classDef db fill:#fff3e0,stroke:#e65100,stroke-width:2px,color:#000
    classDef volume fill:#f3e5f5,stroke:#6a1b9a,stroke-width:1px,color:#000
    classDef user fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#000
    class Mock,Infer,Backend,Frontend container
    class Postgres db
    class DataDir,ModelsDir,PgVol volume
    class User user
```

### 데이터 흐름 (시나리오별)

```mermaid
sequenceDiagram
    autonumber
    participant U as 사용자 브라우저
    participant F as Frontend (React)
    participant B as Backend (FastAPI)
    participant I as Inference (YOLO+DeepSORT)
    participant C as Camera (RTSP)
    participant P as PostgreSQL

    Note over C,I: 실시간 스트림 (상시)
    C->>I: RTSP frames
    I->>I: YOLO 검출 → DeepSORT 추적<br/>→ TTC risk 계산
    I->>B: WS push /internal/ingest<br/>(DetectionFrame, N프레임마다 1회)
    B->>F: WS broadcast /ws/detect
    B->>P: alerts INSERT<br/>(risk ≥ 임계값)

    Note over U,P: 대시보드 조회
    U->>F: 페이지 열기
    F->>B: GET /events, /stats/*, /cameras
    B->>P: SELECT
    P-->>B: rows
    B-->>F: JSON
    F-->>U: 화면 렌더링

    Note over U,P: 배치 영상 업로드
    U->>F: mp4 업로드
    F->>B: POST /videos
    B->>I: 분석 요청 (background)
    B-->>F: { video_id, status: "queued" }
    F->>B: GET /videos/{id} (폴링)
    B-->>F: events 결과
```

## 서비스 구성 (5개 컨테이너)

> `cd-net` 은 `docker-compose.yml` 의 top-level `networks:` 블록에 선언된 **Compose 가 자동 생성하는 bridge 네트워크**. 같은 네트워크 안 컨테이너끼리는 `http://backend:8080` 처럼 서비스명을 hostname 으로 호출. 자동 생성 메커니즘 / 라이프사이클 / `external: true` 차이는 [learning/17-docker-port-mapping.md §5](learning/17-docker-port-mapping.md#5-더-나은-패턴--docker-network--서비스명-통신) 참고.

```
┌─────────────────────────────────────────────────────────────┐
│                        cd-net (Docker bridge)               │
│                                                             │
│  ┌──────────────┐    RTSP     ┌──────────────────────────┐  │
│  │ mock-camera  │ ──────────▶ │      inference :8000      │  │
│  │ (mediamtx)   │ :8554       │  FastAPI + OpenCV         │  │
│  │ mp4 루프 재생 │             │  - rtsp_loop (bg task)    │  │
│  └──────────────┘             │  - FrameSlot (단일 슬롯)  │  │
│                               │  - backend_pusher (bg)    │  │
│                               └────────┬─────────┬────────┘  │
│                                        │ WS      │ MJPEG     │
│                            /internal/ingest  /stream/*.mjpg  │
│                                        ▼         │           │
│                               ┌────────────────┐ │           │
│                               │  backend :8080 │ │           │
│                               │  FastAPI       │ │           │
│                               │  - REST 13종   │ │           │
│                               │  - WS /ws/detect│ │           │
│                               └───────┬────────┘ │           │
│                                       │ SQL       │           │
│                                       ▼           │           │
│                               ┌────────────────┐ │           │
│                               │  postgres :5432│ │           │
│                               │  collision_    │ │           │
│                               │  events 테이블 │ │           │
│                               └────────────────┘ │           │
│                                                   │           │
│                               ┌────────────────◀─┘           │
│                               │  frontend :8501│              │
│                               │  (Nginx / Vite)│              │
│                               │  React + TS    │              │
│                               └────────────────┘              │
└─────────────────────────────────────────────────────────────┘
```

## 데이터 흐름

### 흐름 1: 영상 스트림 (MJPEG)

```
mp4 파일 → mediamtx (RTSP) → inference rtsp_loop → FrameSlot (최신 jpeg)
                                                         │
                                                 /stream/{cam_id}.mjpg
                                                         │
                                              frontend VideoPanel <img src>
```

- FrameSlot 은 "단일 슬롯" 패턴. 큐가 아니라 최신 프레임 1개만 유지 → 느린 소비자가 있어도 메모리 폭발 없음.
- 브라우저가 `multipart/x-mixed-replace` 응답을 받아 `<img>` 태그 안에서 자동 갱신.

### 흐름 2: 실시간 감지 이벤트 (WebSocket)

```
inference rtsp_loop → DetectionFrame 생성 → detection_queue
                                                  │ (N프레임마다 1회, PUSH_EVERY_N_FRAMES=6)
                                         backend_pusher (WS client)
                                                  │ ws://backend:8080/internal/ingest
                                                  ▼
                                         backend /internal/ingest
                                                  │
                               ┌──────────────────┤
                               │                  │
                        DB 저장                WS broadcast
                  collision_events           /ws/detect 구독자들
                                                  │
                                          frontend useDetectionStream hook
                                          (track overlay, risk badge)
```

### 흐름 3: REST API (KPI / 차트 데이터)

```
frontend 컴포넌트 (useStats, useEvents 등)
        │ HTTP GET
        ▼
backend REST 13종 엔드포인트
        │ SQL
        ▼
PostgreSQL collision_events
```

## 서비스별 역할

| 서비스 | 이미지 | 역할 | 주요 파일 |
|--------|--------|------|-----------|
| mock-camera | mediamtx (자체 빌드) | mp4 파일을 RTSP 스트림으로 루프 재생 | `infra/mediamtx/mediamtx.yml` |
| inference | Python 3.11 slim | RTSP 수신 → FrameSlot 저장 → backend push | `services/inference/server.py` |
| backend | Python 3.11 slim | REST API + WS 브로커 + DB 저장 | `services/backend/main.py` |
| postgres | postgres:16-alpine | 충돌 이벤트 영구 저장 | — |
| frontend | Node → Nginx | React 대시보드 빌드 후 static serve | `services/frontend/` |

## backend REST API 목록

| 엔드포인트 | 용도 |
|-----------|------|
| `GET /health` | 헬스체크 |
| `WS /ws/detect` | 실시간 DetectionFrame 구독 |
| `POST /internal/ingest` | inference → backend 프레임 수신 (WS) |
| `GET /events` | 알림 이력 (페이지네이션) |
| `GET /stats/summary` | KPI 카드 (오늘 건수, 단계별) |
| `GET /stats/hourly` | 시간대별 막대 차트용 집계 |
| `GET /stats/risk-type` | 위험 유형 파이 차트용 |
| `GET /stats/risk-history` | 위험도 추세 라인 차트용 |
| `GET /cameras` | 카메라 목록 + 상태 |
| `GET /system/status` | 업타임, 카메라 수 |
| `GET /heatmap` | predicted_point 좌표 집계 |
| `GET /zones` | 구역별 위험 현황 |
| `POST /admin/cleanup` | 보존 기간 초과 이벤트 삭제 |

## 핵심 설계 결정

| 결정 | 내용 |
|------|------|
| FrameSlot 단일 슬롯 | 큐 대신 최신 프레임 1개만 유지. 소비자 느려도 메모리 폭발 없음. |
| asyncio 단일 루프 | rtsp_loop + backend_pusher + HTTP 핸들러가 같은 이벤트 루프. `asyncio.sleep(0)` 으로 양보. |
| asyncpg (async PostgreSQL) | FastAPI async 패턴과 일관성. `SQLAlchemy[asyncio]` + `asyncpg` 드라이버. |
| inference ↔ backend WS | REST POST 대신 WebSocket. 연결 끊기면 backend_pusher 가 자동 재연결 (RECONNECT_DELAY=3s). |
| PUSH_EVERY_N_FRAMES=6 | 30fps RTSP에서 5 메시지/초만 backend 로 전달. frontend 부담 줄이고 DB 쓰기 속도 제어. |
| 다중 카메라 | `RTSP_URLS` 환경변수(쉼표 구분) → cam_id별 FrameSlot + `/stream/{cam_id}.mjpg` 자동 생성. |
| 더미 DetectionFrame | Phase 3 이전까지 지게차·사람 트랙 2개가 왕복하다 중앙 수렴 시 CollisionAlert 자동 발생. 전체 파이프라인 E2E 검증용. |

## Phase 3 이후 변경 예정

- `inference/server.py` 의 `_build_dummy_detection_frame` → YOLO 검출 + DeepSORT 트래킹 + 위험도 계산 결과로 교체.
- `ENABLE_MODEL_LOAD` 환경변수로 모델 로드 분기 (현재 플래그만 있음).
- `/infer` (batch 분석) 엔드포인트 실구현 — 현재 stub.

## 파일 구조 (서비스 관련)

```
collision_detection/
├── src/collision_detection/       ← 공통 라이브러리 (config, cli)
├── services/
│   ├── backend/
│   │   ├── main.py                REST API + WS 브로커
│   │   ├── streaming.py           WS /internal/ingest 수신 + /ws/detect broadcast
│   │   ├── db.py                  ORM 모델 + DB 초기화
│   │   ├── governance.py          보존 기간 정책
│   │   └── schemas.py             Pydantic 모델 (backend/inference 공유 스키마)
│   ├── inference/
│   │   └── server.py              RTSP 루프 + MJPEG + backend push
│   └── frontend/
│       └── src/
│           ├── hooks/             useDetectionStream, useEvents, useStats, useSystem
│           ├── types/             detection.ts, api.ts (backend 스키마 TypeScript 미러)
│           └── components/        UI 컴포넌트 (VideoPanel, KpiPanel, CameraListPanel 등)
├── infra/mediamtx/                mock-camera Dockerfile + mediamtx.yml
├── docker-compose.yml             5개 서비스 정의
└── docker-compose.override.yml    dev 전용 bind-mount (코드 저장 → 자동 재시작)
```

## ADR / 제안서

| 문서 | 내용 |
|------|------|
| `docs/proposals/01-edge-load-reduction.md` | Hot/Cold path 분리 + 모션 트리거 추론 설계 |
| `docs/proposals/05-realtime-cv-infrastructure.md` | 실시간 CV 파이프라인 설계 |
| `docs/proposals/06-collision-event-labeling.md` | 이벤트 레이블링 + ring buffer |
| `docs/proposals/02-cicd-setup.md` | Jenkins CI/CD 설계 |
| `docs/data-governance.md` | 이벤트 보존 기간 정책 |
