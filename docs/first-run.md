# 첫 실행 가이드 (Docker)

> Python 환경 없이 **Docker 한 줄로** 전체 스택을 띄우는 방법.
> Python 셋업이 필요하면 [README.md](../README.md) 를 읽어라.

## 사전 준비

| 항목              | 확인 방법                | 최소 버전               |
| ----------------- | ------------------------ | ----------------------- |
| Docker Desktop    | `docker --version`       | 24.0 이상               |
| docker compose v2 | `docker compose version` | 2.20 이상               |
| 여유 디스크       | —                        | 3 GB 이상 (이미지 빌드) |
| 포트 여유         | 아래 포트 표 참고        | —                       |

> **Windows 팁**: Docker Desktop이 실행 중인지 확인 (트레이 아이콘). WSL2 백엔드 권장.

## 실행

```bash
# 처음 실행 — 이미지 빌드 포함 (5~10분 소요)
docker compose up --build

# 이미 빌드됐으면 (코드 수정 없이 재시작)
docker compose up
```

컨테이너 로그가 쏟아지면 정상. 다음 섹션에서 의미 있는 로그를 확인한다.

## 로그로 정상 여부 확인

다음 메시지가 보이면 각 서비스가 제대로 올라온 것:

| 메시지                                                   | 의미                                           |
| -------------------------------------------------------- | ---------------------------------------------- |
| `[cam] RTSP 연결 성공: rtsp://mock-camera:8554/test-cam` | mock 카메라가 스트림 열었고 inference가 연결됨 |
| `[cam] frame=1 risk=...` (숫자 계속 올라감)              | 프레임 읽기 루프 정상 동작                     |
| `Uvicorn running on http://0.0.0.0:8000`                 | inference FastAPI 서버 기동                    |
| `Uvicorn running on http://0.0.0.0:8080`                 | backend FastAPI 서버 기동                      |

> `[cam] 연결 실패 — 3초 후 재시도` 가 처음에 1~2회 나오는 건 정상. mock-camera가 먼저 올라오는 데 시간이 걸려서 그럼. 잠시 기다리면 자동 재연결.

## URL 확인

브라우저 또는 `curl` 로 확인:

| 서비스         | URL                                 | 기대 결과                               |
| -------------- | ----------------------------------- | --------------------------------------- |
| inference 헬스 | `http://localhost:8000/health`      | `{"status":"ok","service":"inference"}` |
| MJPEG 스트림   | `http://localhost:8000/stream.mjpg` | 브라우저에서 영상 자동재생              |
| backend 헬스   | `http://localhost:8080/health`      | `{"status":"ok","service":"backend"}`   |

```bash
# curl 로 빠르게 확인 (브라우저 없이)
curl http://localhost:8000/health
curl http://localhost:8080/health
```

## 종료

```bash
# 터미널에서 Ctrl+C → 컨테이너 정지 (삭제 안 함)

# 완전히 정리 (볼륨 보존)
docker compose down

# 볼륨까지 삭제 (초기화)
docker compose down -v
```

## 트러블슈팅

### 포트 충돌 — `bind: address already in use`

```
Error ... Bind for 0.0.0.0:8000 failed: port is already allocated
```

8000, 8080, 8554 중 하나를 다른 프로세스가 쓰고 있는 것. 확인:

```bash
# macOS / Linux
lsof -i :8000

# Windows PowerShell
netstat -ano | findstr :8000
```

해당 프로세스를 종료하거나, `docker-compose.override.yml` 에서 포트 번호를 바꿔도 됨.

### Docker Desktop 꺼져 있음

```
Cannot connect to the Docker daemon at unix:///var/run/docker.sock
```

→ Docker Desktop 앱 열고 실행 상태로 만들어라. 트레이 아이콘이 초록색이면 준비 완료.

### `[cam] 연결 실패` 가 계속 반복됨 (1분 이상)

mock-camera 컨테이너가 안 올라온 것. 별도 터미널에서:

```bash
docker compose ps          # 각 컨테이너 상태 확인
docker compose logs mock-camera   # mock-camera 로그만 보기
```

mock-camera 컨테이너가 `Exited` 면:

```bash
docker compose logs mock-camera   # 오류 메시지 확인
```

가장 흔한 원인: `infra/video/test.mp4` 파일이 없음. 해당 경로에 mp4 파일 복사 후 재시작.

### 브라우저에서 `/stream.mjpg` 가 까만 화면

inference 컨테이너는 올라왔지만 RTSP 루프가 아직 프레임을 못 받은 상태. `[cam] frame=1` 로그가 나올 때까지 기다렸다가 새로고침.

### Windows — WSL2 포트 포워딩 안 됨

`localhost:8000` 이 안 열리는 경우. Docker Desktop → Settings → General → "Use WSL 2 based engine" 활성화 확인. 그래도 안 되면 `127.0.0.1:8000` 으로 시도.

### 디스크 공간 부족 — `no space left on device`

```bash
# 안 쓰는 이미지/컨테이너 정리
docker system prune -f

# 볼륨까지 정리 (주의: 데이터 삭제됨)
docker system prune --volumes -f
```

### 컨테이너가 계속 재시작됨

```bash
docker compose ps             # Restarting 상태 확인
docker compose logs inference # 해당 서비스 에러 로그 확인
```

로그에서 `ImportError` 나 `ModuleNotFoundError` 가 보이면 → Dockerfile 이나 `pyproject.toml` deps 문제. 팀 리드(Jun)에게 공유.

---

## inference 없이 프론트엔드 + DB만 테스트하기

YOLO 추론 파이프라인이 아직 연결 안 된 상황에서 프론트엔드 UI와 PostgreSQL 적재 흐름만
검증하고 싶을 때 사용하는 더미 모드.

`docker-compose.override.yml` 의 backend 섹션에 아래 환경변수를 추가하거나:

```yaml
environment:
  - USE_DUMMY_BROADCAST=true
```

또는 실행 시 직접 주입:

```bash
USE_DUMMY_BROADCAST=true docker compose up -d backend
```

켜진 상태에서 백엔드만 재기동:

```bash
docker compose up -d --force-recreate backend
```

이 모드가 켜지면 backend 가 1초 간격으로 가짜 충돌 알림 JSON 을 WebSocket 으로 보내고,
alert 데이터는 PostgreSQL `collision_events` 테이블에 자동 적재된다.
inference 가 없어도 프론트엔드 박스 오버레이와 DB row 삽입을 동시에 확인할 수 있다.
