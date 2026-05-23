# 첫 실행 가이드 (Docker)

> 로컬에서 Docker 로 처음 전체 스택을 띄울 때 보는 문서. 흔한 *첫 실행* 트러블슈팅 + Docker 실행에서 자주 만지는 env 도 여기 있음 (`USE_REAL_INFERENCE`, 충돌 임계값 `PROX_*_RATIO`).
>
> 다른 주제는 따로:
> - 어떤 env 가 있는지 전체 보려면 — [`.env.example`](../.env.example) 한 곳에 다 적혀 있음
> - **운영 중 발생하는 진단 흐름 (502/404/ECONNREFUSED, MJPEG vs WS 채널, mock-camera DNS 실패 등)** — [docs/troubleshooting.md](troubleshooting.md)
> - **Docker Desktop 자체 손상 / 디스크 정리** — [docs/docker-cleanup.md](docker-cleanup.md)
> - EC2 배포 / 이미지로만 실행 — [docs/ec2-deploy.md](ec2-deploy.md)
> - Python 가상환경 셋업 (CV / backend 코드 작성) — [README.md](../README.md) Setup 섹션
> - 시스템 구조 / 데이터 흐름 / API — [docs/architecture.md](architecture.md)
> - 현재 Phase / 미결 / URL 표 — [docs/STATUS.md](STATUS.md)

## 사전 준비

### 1. Docker 환경

| 항목              | 확인 방법                | 최소 버전               |
| ----------------- | ------------------------ | ----------------------- |
| Docker Desktop    | `docker --version`       | 24.0 이상               |
| docker compose v2 | `docker compose version` | 2.20 이상               |
| 여유 디스크       | —                        | 3 GB 이상 (이미지 빌드) |
| 포트 여유         | 아래 포트 표 참고        | —                       |

> **Windows 팁**: Docker Desktop이 실행 중인지 확인 (트레이 아이콘). WSL2 백엔드 권장.

### 2. 프로젝트 파일 체크리스트 (클론 직후 — *이거 안 두면 안 돔*)

repo 클론한 직후, 메인 폴더에 다음 파일/디렉토리가 준비되어야 합니다.

> 디렉토리 (`models/`, `data/video/`) 자체는 clone 시 자동 생성됨 (`.gitkeep` 으로 빈 폴더 추적).
> 안 보이면 `ls -la` 로 확인 — 숨김 파일 (`.gitkeep`) 까지 보여야 정상.

| 항목 | 경로 | 어떻게 받나 | 안 두면 |
|------|-----|----------|--------|
| **`.env`** | 메인 폴더 `/` `.env` | `cp .env.example .env` (필요 시 `USE_REAL_INFERENCE=true` 추가) | 환경변수 기본값 — 실 모델 안 켜짐 |
| **`models/forklift_v1.pt`** | `models/forklift_v1.pt` (~5.5 MB) | **팀 공유** (Seungbo 에게 받기 / 팀 클라우드) — Unity 학습 모델, 자체 학습이라 자동 다운로드 X | **cam-01** inference 가 dummy 모드 자동 fallback (warning 로그) |
| **`models/yolo11n.pt`** | `models/yolo11n.pt` (~5.5 MB) | **자동 다운로드** — `cd models && python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')"` 1회 실행 (ultralytics 가 자동으로 받음) | **cam-02** inference 가 dummy 모드 자동 fallback |
| **mock 영상** | `data/video/test5.mp4`, `data/video/test6.mp4` | **git 에 이미 포함** — `git clone` 직후 자동으로 있음. 없으면 `git log -- data/video/` 로 확인. | mock-camera 가 RTSP stream 못 만듦 |

확인 명령 (메인 폴더에서):

```bash
ls .env                                            # 있어야 함
ls -lh models/forklift_v1.pt                       # ~5.5MB 보여야 (팀 공유)
ls -lh models/yolo11n.pt                           # ~5.5MB 보여야 (자동 다운로드)
ls -lh data/video/test5.mp4 data/video/test6.mp4   # 둘 다 있어야 (git 따라옴)
```

#### yolo11n.pt 한 번에 받기 (가장 흔한 함정)

```bash
# .venv 활성화 상태에서 (또는 ultralytics 설치된 환경)
cd models
python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')"
# → 현재 디렉토리에 yolo11n.pt 다운로드 (~5MB, 10초)
cd ..
ls -lh models/yolo11n.pt   # 확인
```

⚠ `ultralytics` 패키지가 호스트에 안 깔려 있으면 (`.venv` 활성화 안 함) 에러. 두 가지 방법:
1. `.venv` 활성화 — `source .venv/bin/activate` 후 위 명령
2. **컨테이너 안에서 받기** (호스트 ./models 가 bind-mount 라 자동 호스트 반영):
   ```bash
   docker compose exec inference python -c "from ultralytics import YOLO; YOLO('/app/models/yolo11n.pt')"
   ```

> 카메라별 어떤 모델을 쓰는지: [services/inference/inference_cameras.yaml](../services/inference/inference_cameras.yaml) 의 `model_path`. 모델 추가/변경 시 거기와 `models/` 둘 다 같이.

> `.env.example` 의 변수 설명은 그 파일 안에 있음. 새 변수 (`PROX_DANGER_RATIO` / `DB_ALERT_THROTTLE_SEC` 등) 추가 시 거기 먼저 적기.

### 3. 흔한 함정 — *컨테이너 재생성*

`.env` 를 *나중에 수정* 한 경우, **`docker compose restart` 만으로는 env 가 다시 안 읽힘**. *재생성* 필요:

```bash
docker compose up -d --force-recreate
```

→ `restart` 는 *옛 env 그대로 유지*. `up --force-recreate` 가 *새 컨테이너* 만들어서 `.env` 다시 적용.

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

가장 흔한 원인: `data/video/test5.mp4` 같은 mp4 파일이 없음. 해당 경로에 mp4 파일 복사 후 재시작.

만약 inference 로그에 `Failed to resolve hostname mock-camera` 가 보이면 mock-camera 가 *같은 네트워크* 에 없는 것 → [docs/troubleshooting.md §1.D](troubleshooting.md#d-inference-로그에-failed-to-resolve-hostname-mock-camera) 참고.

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

### 인퍼런스(추론) 가 안 켜져요 — 단계별 진단

증상: `.env` 에 `USE_REAL_INFERENCE=true` 넣고 띄웠는데도 *실 모델이 안 도는 것 같음* (화면에 사람/지게차 박스 안 보임, 또는 dummy 두 개만 보임).

순서대로 4 단계 점검 — 막힌 단계에서 즉시 멈추고 해당 줄 해결:

#### 1단계 — 호스트의 `.env` 와 모델 파일 확인

```bash
# Mac / Linux / Windows (PowerShell, WSL2) 공통
cat .env | grep USE_REAL_INFERENCE      # Mac / Linux / WSL2
cat .env | findstr USE_REAL_INFERENCE   # Windows

# 모델 파일 — 카메라마다 다른 모델 사용 (feat/per-camera-config 이후)
ls -lh models/forklift_v1.pt            # cam-01 용 (~5.5MB, 팀 공유)
ls -lh models/yolo11n.pt                # cam-02 용 (~5.5MB, 자동 다운로드)
```

- `USE_REAL_INFERENCE=true` 안 보이면 → `.env` 끝에 추가
- `models/forklift_v1.pt` *없으면* → 팀에서 받아서 위치에 두기 (Seungbo 또는 팀 클라우드)
- `models/yolo11n.pt` *없으면* → `cd models && python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')"` 또는 `docker compose exec inference python -c "from ultralytics import YOLO; YOLO('/app/models/yolo11n.pt')"`

> ⚠ **두 모델 중 하나만 없어도 그 카메라만 dummy fallback** (다른 카메라는 정상). 화면에 cam-01 박스만 보이고 cam-02 박스 안 보이면 → `models/yolo11n.pt` 누락 가능성. 위 명령으로 받기.

#### 2단계 — 컨테이너 *환경변수 진짜 들어갔는지*

```bash
docker compose exec inference env | grep USE_REAL_INFERENCE   # Mac / Linux / WSL2
docker compose exec inference env | findstr USE_REAL_INFERENCE  # Windows PowerShell
```

- `USE_REAL_INFERENCE=true` 보이면 OK → 3 단계로
- *안 보이거나 false* → `.env` 변경 후 *재생성 안 함*. 해결:

```bash
docker compose up -d --force-recreate
```

> 다시: `docker compose restart` 는 *옛 env 그대로*. `--force-recreate` 필수.

#### 3단계 — inference 로그에서 *모델 로드 성공* 확인

**Mac / Linux / WSL2**:
```bash
docker compose logs inference 2>&1 | grep -iE "TrackerState|dummy|모델" | tail -10
```

**Windows PowerShell**:
```powershell
docker compose logs inference 2>&1 | Select-String -Pattern "TrackerState|dummy|모델" | Select-Object -Last 10
```

**OS 무관 — 안전한 fallback** (출력 직접 봄):
```bash
docker compose logs --tail 50 inference
```

기대 출력 (카메라 2대 모두 정상):
```
inference-1  | [cam cam-01] source=rtsp://... model=/app/models/forklift_v1.pt classes={0: 'forklift', 1: 'person'}
inference-1  | [cam cam-02] source=rtsp://... model=/app/models/yolo11n.pt classes={7: 'forklift', 0: 'person'}
inference-1  | ACTIVE_CAM_ID = cam-01 (cam-01 만 추론)
inference-1  | YOLO 모델 로드: /app/models/forklift_v1.pt
inference-1  | [cam cam-01] TrackerState 초기화 완료 (model=/app/models/forklift_v1.pt, classes={0: 'forklift', 1: 'person'})
```

만약 `[cam cam-XX] tracker 초기화 실패 (FileNotFoundError: ...) — dummy 로 fallback` 메시지 → **그 카메라 모델 파일 없음**. 1단계의 해당 모델 파일 다시 확인 + 받기 + `docker compose up -d --force-recreate inference`.

> ACTIVE_CAM_ID 가 `cam-01` 이면 cam-02 의 tracker 는 **첫 호출 전엔 lazy init 이라 로그 안 나옴**. cam-02 로 전환 (`curl -X PUT http://localhost:8000/api/active-cam/cam-02`) 직후 로그 다시 보면 cam-02 의 TrackerState 초기화 줄이 나옴 — 거기서 성공/실패 확인.

#### 4단계 — WS 메시지가 frontend 까지 오는지

3단계까지 OK 인데 화면에 박스 안 보이면 WS / frontend 문제:

1. 브라우저 (http://localhost:5173) 열기 → F12 → Network → WS 필터
2. `ws/detect` 클릭 → Messages 탭
3. 매 0.1초마다 메시지 흐르면 OK. 안 흐르면 backend 또는 frontend 문제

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

### GPU 활용 (NVIDIA Container Toolkit 필요)

> ⚠ **컨테이너 GPU 가속은 NVIDIA 만**. "GPU 있으니까 다 빨라지겠지" 가 아닙니다.

| GPU 종류 | 컨테이너 GPU 가속? | 어떻게 하나 |
|---------|------------------|-----------|
| **NVIDIA** (GeForce / Quadro / T4 등) | ✅ 됨 | 아래 절차 |
| **AMD** (Radeon) | ❌ ROCm 별도 스택 — 미지원 | CPU 모드 |
| **Intel iGPU / Arc** (HD 시리즈 등 통합칩 포함) | ❌ OpenVINO 별도 스택 — 미지원 | CPU 모드 |
| **Apple Silicon** (M1/M2/M3) | ❌ Docker GPU passthrough 안 됨 | Docker = CPU. 호스트 venv 직접 실행 시에만 MPS 가능 |
| **GPU 없음** | — | CPU 모드 (정상) |

CPU 모드는 시연 영상 정도 (1~2 카메라 30fps) 는 충분히 동작합니다. 아래는 *NVIDIA 환경* 에 한정한 절차.

기본 `docker compose up` 은 컨테이너가 CPU 만 씁니다. GPU 활용은 옵트인 — override 파일을 추가로 얹어서 실행:

```bash
docker compose \
    -f docker-compose.yml -f docker-compose.gpu.yml \
    up --build
```

이렇게 하면 inference 컨테이너가 [`services/inference/Dockerfile.gpu`](../services/inference/Dockerfile.gpu) (CUDA 12.1 + torch cu121) 로 빌드되고 NVIDIA GPU 가 컨테이너에 노출됩니다.

**호스트 사전 조건** (한 번만):

| 항목 | 확인 |
|------|-----|
| NVIDIA GPU + 드라이버 | `nvidia-smi` 출력 보여야 (Windows 면 *WSL2 안에서* 도 동일하게 보여야) |
| NVIDIA Container Toolkit | [공식 설치 가이드](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html). `docker info \| grep -i runtime` 에 `nvidia` 가 보여야 |
| OS | Linux 네이티브 / **Windows+WSL2** / EC2 G·P 인스턴스. macOS / Windows 네이티브 Hyper-V 는 불가 |
| 디스크 | CUDA 베이스 + torch CUDA 휠 ~3 GB 추가 |

#### Windows 데스크탑에서 (WSL2 절차)

Windows 호스트에 NVIDIA GPU 가 있어도 *반드시 WSL2 백엔드* 를 거쳐야 docker GPU passthrough 동작합니다.

1. **Windows 호스트**: 최신 [NVIDIA 드라이버](https://www.nvidia.com/Download/index.aspx) 설치 (CUDA 11+ 지원 버전 자동 포함)
2. **WSL2 활성화** (PowerShell 관리자):
   ```powershell
   wsl --install -d Ubuntu-22.04
   ```
3. **Docker Desktop** 설치 → Settings → General → "Use WSL 2 based engine" 켜기. Settings → Resources → WSL Integration 에서 Ubuntu 통합 켜기.
4. **WSL2 Ubuntu 터미널** 에서 `nvidia-smi` 실행 → Windows 호스트의 GPU 가 그대로 보여야 함 (Docker Desktop 이 자동으로 NVIDIA 라이브러리를 WSL2 안에 노출).
5. **WSL2 Ubuntu 터미널** 에서 NVIDIA Container Toolkit 설치:
   ```bash
   curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
   curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
     sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
     sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
   sudo apt update && sudo apt install -y nvidia-container-toolkit
   sudo nvidia-ctk runtime configure --runtime=docker
   ```
6. **WSL2 Ubuntu 터미널** 에서 repo clone + 빌드 (절대 Windows PowerShell 의 docker 가 아니라 *WSL2 터미널 안* 의 docker 명령 사용):
   ```bash
   git clone https://github.com/leon4study/collision_detection
   cd collision_detection
   git checkout feat/docker-gpu-support
   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
   ```

> ⚠ **반드시 WSL2 터미널 안에서 docker 실행**. Windows PowerShell 의 docker 는 같은 Docker Desktop 데몬을 쓰지만 GPU 노출 경로가 WSL2 통합을 거치지 않아 못 봅니다.

#### EC2 G·P 인스턴스에서

g4dn.xlarge ($0.526/hr 수준, 가장 싼 NVIDIA T4) 이상. 셋업은 Linux 와 동일 — Deep Learning AMI 사용하면 드라이버 + Container Toolkit 이 기본 설치되어 있어 6번 명령부터 바로 실행 가능.

**검증**:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml \
    run --rm inference \
    python -c "import torch; print('cuda:', torch.cuda.is_available()); \
               print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else '—')"
```

`cuda: True` + GPU 이름 (예: `NVIDIA GeForce RTX 4090`) 나오면 정상.

**트러블슈팅**:

| 증상 | 원인 / 해결 |
|------|-----------|
| `cuda: False` | passthrough 안 됨 — `docker info \| grep nvidia` 확인, Container Toolkit 재설치 + `sudo systemctl restart docker` |
| `could not select device driver "nvidia"` | Container Toolkit 미설치 |
| `CUDA out of memory` | GPU 메모리 부족 — 더 작은 YOLO 모델 (`yolov8n.pt`) 사용 또는 batch size ↓ |
| 빌드 매우 오래 걸림 | CUDA 베이스 + torch cu121 합쳐 처음 빌드 ~3 GB 다운로드 (정상) |

**기본 (CPU) 으로 돌아가려면** 그냥 `-f docker-compose.gpu.yml` 빼고 실행. 두 모드가 *완전히 별개* 라 충돌 없음.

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
