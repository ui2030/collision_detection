# 운영 트러블슈팅 — 진단 흐름

> **이 문서가 다루는 범위**: 컨테이너는 *떠 있는* 상태에서 화면이 비거나, 어디까지 통신이 됐는지 모를 때 — 즉 *런타임 중* 의 진단 흐름. 증상 (502 / 404 / ECONNREFUSED / MJPEG vs WS 채널 / mock-camera DNS 실패) → 어느 hop 에서 끊겼나 좁히기.
>
> **이 문서가 다루지 않는 범위**:
> - **첫 실행 / setup 단계 함정** (포트 충돌, 모델 파일 누락, `.env` 미생성, mp4 파일 누락, `force-recreate` 안 함 등) → [docs/first-run.md](first-run.md). 같은 증상 (예: 포트 충돌) 이 두 문서에 보일 수 있는데, *왜 발생했나* 의 맥락이 다름 — 클론 직후면 first-run, 한참 잘 돌다 발생하면 여기.
> - **디스크 / 용량 / Docker Desktop 자체 손상** → [docs/docker-cleanup.md](docker-cleanup.md)
> - **GPU passthrough / CUDA OOM** → [docs/first-run.md §GPU 트러블슈팅](first-run.md#gpu-트러블슈팅)
>
> 이 문서는 **증상 → 어디서 끊겼나** 까지 좁히기 위한 결정 흐름입니다.

## 0. 요청 경로 개요

이 시스템은 **브라우저 → Vite (5173) → 컨테이너** 2 hop 입니다. 어디서 끊겼는지 알아야 진단이 됩니다.

```
브라우저 (Chrome, F12 → Network)
   │
   │ http://localhost:5173/api/...      → REST
   │ ws://localhost:5173/ws/detect      → WebSocket (검출 정보)
   │ http://localhost:5173/stream/X.mjpg → MJPEG (영상 픽셀)
   ▼
Vite dev server (5173, services/frontend/vite.config.ts)
   │ proxy 규칙:
   │   /api/* → http://backend:8080/...     (rewrite: /api 제거)
   │   /ws/*  → ws://backend:8080/...
   │   /stream/*, /stream.mjpg → http://inference:8000/...
   ▼
backend (8080, uvicorn)  /  inference (8000, uvicorn)  /  postgres (5432)
```

- `localhost:5173` 은 Vite. *백엔드가 아님*.
- `backend`, `inference` 는 **Docker 내부 DNS 이름** — Vite 가 *컨테이너 안에서* 띄워져야만 해석됩니다 (dev override 기본 동작).
- 호스트에서 직접 `npm run dev` 띄운 경우엔 위 hostname 들이 안 풀리니 `vite.config.ts` 의 target 을 `http://localhost:8080` 같이 바꿔야 함.

---

## 1. 증상 → 원인 결정 트리

### A. 브라우저 콘솔에 `502 Bad Gateway` + Vite 로그에 `ECONNREFUSED`

```
[vite] http proxy error: /cameras
AggregateError [ECONNREFUSED]
```

= **Vite 가 backend 컨테이너에 TCP 연결 못 함**.

원인 가능성:
| 가능성 | 확인 명령 |
|--------|---------|
| backend 컨테이너 죽음 | `docker compose ps` — `Up` 인지 |
| backend `Restarting` 반복 | `docker compose logs backend --tail 100` |
| 8080 포트 listen 안 함 | `docker compose exec backend ss -tlnp` (있으면) / 또는 호스트에서 `lsof -i :8080` |
| 다른 네트워크에 있음 | `docker network inspect collision_detection_cd-net` — backend 가 Containers 에 있어야 |

해결책 (대부분 통함):
```bash
docker compose down
docker compose up -d         # base + override.yml 자동 로드
```

### B. 브라우저 콘솔에 `404 Not Found` (502 아님)

```
GET http://localhost:5173/api/stats/detection-counts 404
```

= **TCP 연결은 됨, backend 가 그런 endpoint 없다고 응답**.

→ backend 는 정상. **frontend 코드가 잘못된 path 호출**. 백엔드에 어떤 endpoint 가 있는지 확인:

```bash
curl http://localhost:8080/openapi.json | python -m json.tool | grep '"/'
```

또는 Swagger 페이지: `http://localhost:8080/docs`

### C. 영상 `<img src="/stream/cam-XX.mjpg">` 안 뜸

먼저 **영상과 검출 정보가 다른 채널** 임을 기억:

```
영상:    HTTP MJPEG  →  Vite proxy → inference:8000  (브라우저 <img> 자동 재생)
검출:    WebSocket   →  Vite proxy → backend:8080    (별도 채널, 영상과 무관)
```

영상만 안 보이면 **MJPEG 쪽** 문제:

1. 브라우저 새 탭에 직접 → `http://localhost:5173/stream/cam-01.mjpg`
   - 영상 뜨면 React 컴포넌트 / `selectedCam` 값 문제
   - 안 뜨면 다음
2. inference 컨테이너 직접 (Vite 우회) → `http://localhost:8000/stream/cam-01.mjpg`
   - 뜨면 Vite proxy 문제
   - 안 뜨면 inference 가 RTSP frame 을 못 받는 상태 — `docker compose logs inference --tail 100`
3. inference 로그에 `Failed to resolve hostname mock-camera` 보이면 → §D

### D. inference 로그에 `Failed to resolve hostname mock-camera`

```
[cam] connect failed — retry in 3s: rtsp://mock-camera:8554/test-cam
[tcp @ ...] Failed to resolve hostname mock-camera: Name or service not known
```

= **mock-camera 컨테이너가 같은 네트워크에 없음**. 가장 흔한 원인:

| 원인 | 해결 |
|------|------|
| dev override 무시하고 띄움 (`-f docker-compose.yml` 만 사용) | `docker compose up -d` 만 — base + override 자동 로드 |
| `docker-compose.prod.yml` 로 띄웠는데 mock-camera 이미지 (`leo4study/collision-mock-camera`) pull 실패 | dev 면 prod 파일 사용 X. 그냥 `docker compose up -d` |
| mock-camera 만 죽었음 | `docker compose ps` 확인 후 `docker compose up -d mock-camera` |

확인:
```bash
docker compose exec inference getent hosts mock-camera   # IP 한 줄 나와야 정상
docker network inspect collision_detection_cd-net        # mock-camera, inference 둘 다 있어야
```

mock-camera 만 다시 띄우고 inference 재연결:
```bash
docker compose up -d mock-camera
docker compose restart inference
```

### E. WebSocket "closed before connection established" 만 뜨고 그 외 정상

```
WebSocket connection to 'ws://localhost:5173/ws/detect' failed:
WebSocket is closed before the connection is established.
```

다른 REST 가 200 으로 잘 오면 → React 18 **StrictMode 의 dev 전용 double-mount**. useEffect 가 두 번 실행되며 첫 연결을 즉시 닫음. 두 번째 연결이 정상 동작.

운영 빌드에선 안 나옴. 무시 OK. 진짜 거슬리면 `useDetectionStream.ts` 의 cleanup 에서 `readyState === CONNECTING` 일 때 닫지 말고 onopen 에서 닫도록 처리.

### F. `mock-camera` 로그에 `reader is too slow, discarding XX frames`

```
WAR [RTSP] [session xxx] reader is too slow, discarding 150 frames
```

= **inference 가 mock-camera 가 보내는 속도를 못 따라잡음**. frame drop 일어나지만 영상 자체는 계속 흐름.

원인: Windows Docker Desktop 의 가상화 오버헤드 / CPU 부족 / inference 가 무거운 작업 중. 시연엔 무방. 운영 시연이라면 호스트 사양 보강 또는 inference 처리 최적화 필요.

---

## 2. 호스트 `.env` 와 컨테이너 env (전파 함정)

흔한 오해: "`.env` 에 변수 적었으니 컨테이너가 알겠지" — **틀림**.

```
호스트의 .env 파일
   │
   │ (1) docker-compose.yml 의 ${VAR} 치환에만 사용됨
   ▼
docker-compose.yml 의 environment 블록
   │
   │ (2) 이 블록에 있는 변수만 컨테이너에 주입됨
   ▼
컨테이너 안의 프로세스 (os.environ.get(...))
```

### 자주 발생하는 환경변수 누락 케이스

| .env 에 적은 변수 | docker-compose.yml `environment:` 에 있나? | 결과 |
|--------------------|--------------------------------------------|------|
| `USE_REAL_INFERENCE=true` | 있음 (`USE_REAL_INFERENCE=${USE_REAL_INFERENCE:-false}`) | ✅ 통함 |
| `ENABLE_RTSP_LOOP=false` (예전) | base compose 의 inference environment 에 없음 | ❌ 컨테이너 안에선 코드 기본값 사용 |
| `DATA_PATH=/tmp/...` | compose 에 `${DATA_PATH}` 참조 없음 | ❌ 완전 무시 |

### 결론

- 새 env 변수 추가 시: **(1) `.env.example` 에 적기 + (2) `docker-compose.yml` 의 해당 서비스 `environment:` 에 `VAR_NAME=${VAR_NAME:-기본값}` 추가** — 두 곳 모두 손대야 함.
- `.env` 수정 후엔 `docker compose restart` 가 아니라 **`docker compose up -d --force-recreate`** — restart 는 옛 env 그대로.

---

## 3. 진단 명령 cheat sheet (Mac / Linux / Windows)

### 포트 점유 확인
| OS | 명령 |
|----|------|
| Mac / Linux | `lsof -i :8080` |
| Windows PowerShell | `netstat -ano \| findstr :8080` |

### 컨테이너 환경변수 확인
```bash
# 공통
docker compose exec backend env | grep DATABASE_URL          # Mac/Linux
docker compose exec backend env | findstr DATABASE_URL       # Windows PowerShell
```

### 컨테이너 내부에서 다른 서비스 핑
```bash
docker compose exec inference getent hosts mock-camera   # DNS 해석
docker compose exec inference wget -qO- http://backend:8080/health   # backend health
```

### 로그 필터링
```bash
# Mac / Linux / WSL2
docker compose logs inference --tail 100 | grep -iE "rtsp|cam|model"

# Windows PowerShell
docker compose logs inference --tail 100 | Select-String -Pattern "rtsp|cam|model"
```

### 컨테이너 / 네트워크 / 볼륨 한눈에
```bash
docker compose ps                    # 우리 stack 만
docker network inspect collision_detection_cd-net | grep -A3 Containers
docker volume ls
```

---

## 4. 빠른 복구 매뉴얼

증상 → 명령:

| 증상 | 명령 |
|------|------|
| backend 만 죽음 | `docker compose up -d backend` |
| mock-camera 만 죽음 | `docker compose up -d mock-camera && docker compose restart inference` |
| `.env` 수정했는데 반영 안 됨 | `docker compose up -d --force-recreate` |
| 컨테이너 다 정상인데 데이터 이상함 | `docker compose down -v && docker compose up -d --build` (⚠ DB 초기화 — pg_data 볼륨 통째로 삭제) |
| **collision_events 만 비우고 싶다 (스키마/볼륨 유지)** | `docker compose exec postgres psql -U collision -d collision -c "TRUNCATE collision_events RESTART IDENTITY;"` <br/> → init_db ALTER 재실행 안 거치고 alert 데이터만 깔끔하게 0. `RESTART IDENTITY` 가 auto-id 시퀀스도 리셋. |
| 이미지 빌드 실패 / 깨진 캐시 | `docker compose build --no-cache` + 단일 서비스 지정 가능 |
| Docker Desktop 자체 에러 (`input/output error` 등) | [docs/docker-cleanup.md](docker-cleanup.md) §Docker Desktop 손상 복구 |

---

## 5. 변경/추가 제안

이 문서 자체 의견은 PR 댓글로. 새로 만난 케이스가 *재발 가능* 하면 §1 에 항목 추가 부탁드립니다.
