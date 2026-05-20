# 첫 실행 가이드 (Docker)

> 로컬에서 Docker 로 처음 전체 스택을 띄울 때 보는 문서. 흔한 트러블슈팅 + Docker 실행에서 자주 만지는 env 도 여기 있음 (`USE_REAL_INFERENCE`, 충돌 임계값 `PROX_*_RATIO`).
>
> 다른 주제는 따로:
> - 어떤 env 가 있는지 전체 보려면 — [`.env.example`](../.env.example) 한 곳에 다 적혀 있음
> - EC2 배포 / 이미지로만 실행 — [docs/ec2-deploy.md](ec2-deploy.md)
> - Python 가상환경 셋업 (CV / backend 코드 작성) — [README.md](../README.md) Setup 섹션
> - 시스템 구조 / 데이터 흐름 / API — [docs/architecture.md](architecture.md)
> - 현재 Phase / 미결 / URL 표 — [docs/STATUS.md](STATUS.md)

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

## dummy / real 모드 토글

`docker compose up` 기본값은 **dummy 모드** (inference 가 가짜 트랙 2개 생성 → backend fan-out → frontend overlay + DB 적재). 모델 파일 없어도 즉시 동작.

**실 모드 켜기** (학습된 YOLO 모델 사용):

1. `./models/forklift_v1.pt` 에 학습된 모델 배치 (Seungbo 에게 받기)
2. 다음 셋 중 하나:

   ```bash
   # 방법 A — .env 파일 (영구, gitignored)
   echo "USE_REAL_INFERENCE=true" >> .env
   docker compose up

   # 방법 B — 인라인 (일회성)
   USE_REAL_INFERENCE=true docker compose up

   # 방법 C — shell export (현 세션 영구)
   export USE_REAL_INFERENCE=true
   docker compose up
   ```

inference 로그에 `TrackerState 초기화 완료` 가 뜨면 실 모델 로드 성공.
모델 파일이 없거나 ultralytics 미설치 시 warning + 자동 dummy fallback.

> Phase 2 시절엔 backend 자체 dummy 생성기(`USE_DUMMY_BROADCAST`) 가 별도로 있었으나
> Phase 3 통합 시 redundancy 로 제거됨. 이제 dummy/real 토글은 inference 한 곳에서.

---

### 충돌 위험 임계값 튜닝 (`PROX_DANGER_RATIO` / `PROX_WARNING_RATIO`)

실 모드로 띄우면 forklift 가 포함된 트랙 쌍에 대해 `CollisionAlert` 가 발생합니다. 임계값은 *객체 평균 크기 대비 거리 비율* (`dist / avg_bbox_size`) 로 정규화 — 카메라 거리는 자동 보정되지만 **시야/각도가 다르면 둔감하거나 과민**할 수 있습니다.

기본값 (모든 카메라 공통, `risk.py` 의 fallback). [`.env.example`](../.env.example) 에도 같은 값 + 주석 들어 있음:

| env | 값 | 의미 |
|-----|---|------|
| `PROX_DANGER_RATIO` | `1.0` | 객체 평균 크기만큼 가까우면 → risk 1.0 (거의 닿음) |
| `PROX_WARNING_RATIO` | `3.0` | 객체 크기 3배 이내 → risk 0~1 선형 보간 |

카메라마다 튜닝하려면:

```bash
# 예: 천장 카메라가 시야 넓어 같은 거리도 더 가깝게 잡힐 때
echo "PROX_DANGER_RATIO=0.8" >> .env
echo "PROX_WARNING_RATIO=2.5" >> .env
docker compose restart inference
```

⚠ 지금 값 (1.0 / 3.0) 은 baseline 이라 운영 데이터 보고 조정 OK. 다만 나중에 카메라 캘리브레이션 (호모그래피 + 미터 단위) 들어가면 위 두 env 는 *없어지고* 미터 임계 (예: 위험 0.5m, 주의 2m) 로 다시 짤 예정. 그래서 지금 임계값에 너무 정성 들이지 말고 *합리적인 baseline* 수준까지만.
