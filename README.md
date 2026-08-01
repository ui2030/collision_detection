# collision_detection

> YOLO + DeepSORT 기반 지게차 충돌 위험 감지 (CV 팀 프로젝트).
> 현재 Phase 2 완료 (PostgreSQL + REST API 13종 + React 대시보드) — Phase 3 (실추론 연결) 대기 중.
> 
>**팀 프로젝트 안내** — 이 레포는 KDT 휴먼AI교육센터 5인 팀 프로젝트 "충돌주의보"(AMR Safety Platform, 2026.05.07 ~ 05.26)의 공동 저장소입니다. **KDT 최종 프로젝트 평가 최우수상.**
>
> **본인 담당** : Computer Vision·Modeling — 학습 데이터 소싱 3안 비교 검증(실사고 영상·AI 생성 영상은 라벨링 불가·물리 붕괴로 탈락 → Unity 시뮬레이션 확정)과 데이터 생성 주도, Roboflow 라벨링, YOLO11n 파인튜닝, TTC 기반 위험도 가중 공식 설계(TTC 60%·거리 25%·방향 15% — `docs/proposals/12-risk-score-weighted-formula.md`의 기반 공식)
>
> **핵심 결과** : 파인튜닝 후 보행자 F1 0.98 · 지게차 F1 0.94 · 재현율 1.00 (검증 1,050객체, 위험 상황 누락 0건)
---

## 라우팅 (작업별 진입점)

| 내가 하려는 일 | 어디 보면 됨 |
|--------------|------------|
| 처음 로컬에서 띄워보기 | 아래 **빠른 시작 → 개발 환경** |
| EC2 배포 / 이미지만 풀해서 실행 | 아래 **빠른 시작 → 운영 환경** + [docs/ec2-deploy.md](docs/ec2-deploy.md) |
| **NVIDIA GPU 활용** (Linux 또는 Windows+WSL2, EC2 G/P 인스턴스) | 아래 **빠른 시작 → GPU 활용** (명령·검증·사전조건) → 추가 셋업이 필요하면 [docs/first-run.md §GPU](docs/first-run.md#gpu-활용-nvidia-container-toolkit-필요) (Windows WSL2 절차 / EC2 / 트러블슈팅) |
| **GPU 변형 파일** (override 가 뭘 바꾸나) | [docker-compose.gpu.yml](docker-compose.gpu.yml) 헤더 + [docs/configs-overview.md §GPU](docs/configs-overview.md#gpu-환경-설정-위치) |
| Python 코드 작성 (CV / backend) | 아래 **Setup** |
| `.env` 에 어떤 변수가 있나 | **[.env.example](.env.example)** — env 는 여기 한 곳에서 관리 |
| 처음 띄울 때 포트 충돌 / 빌드 오류 | [docs/first-run.md](docs/first-run.md) 트러블슈팅 |
| **운영 중 502 / 404 / 영상 안 나옴 / mock-camera DNS 실패** | [docs/troubleshooting.md](docs/troubleshooting.md) |
| **Docker Desktop 자체 손상** (`input/output error` 등) | [docs/docker-cleanup.md §Docker Desktop 손상 복구](docs/docker-cleanup.md) |
| 시스템 구조 / API 목록 | [docs/architecture.md](docs/architecture.md) |
| 현재 Phase / 미결 / URL 표 | [docs/STATUS.md](docs/STATUS.md) |
| 데이터 보존 정책 (90일 등) | [docs/data-governance.md](docs/data-governance.md) |
| **카메라 설정 / yaml 4종 한 표** (어디서 뭘 만지지?) | [docs/configs-overview.md](docs/configs-overview.md) |
| **inference CPU 부족 / 화면 깨짐 튜닝** | [docs/learning/31-inference-performance-tuning.md](docs/learning/31-inference-performance-tuning.md) |

> env 변수 추가/변경하려면 [`.env.example`](.env.example) 부터 손대세요. 다른 문서엔 "왜/언제 쓰는지" 만 적고, 어떤 값이 있는지는 `.env.example` 만 봐도 다 보이게.

---

## 빠른 시작

> 팀원은 여기부터 읽으세요. 로컬 실행 → 브라우저 확인까지 10분 안에 됩니다.

### 개발 환경 (로컬, Docker)

사전 준비: **Docker Desktop** 설치 · 실행 확인 (`docker --version`)

```bash
git clone https://github.com/leon4study/collision_detection
cd collision_detection
cp .env.example .env       # 본인 환경에 맞게 값 수정 (선택)
docker compose up --build
```

처음 빌드는 5~10분 소요. 이후 코드 수정 시 `--build` 없이 `docker compose up` 만 하면 됩니다.

완료되면 아래 URL로 확인:

| 항목 | URL |
|------|-----|
| 대시보드 (Vite dev) | http://localhost:5173 |
| Swagger (API 문서) | http://localhost:8080/docs |
| 카메라 스트림 | http://localhost:8000/stream.mjpg |
| DB 직접 접속 | `localhost:5432` (user/pw: `collision`) |

- 파일 저장 → 서버 자동 재시작 (hot-reload). 재빌드 불필요.
- 기본은 inference 의 dummy DetectionFrame 이 `/ws/detect` 로 broadcast + DB 적재. 실 모델 쓰려면 `.env` 에 `USE_REAL_INFERENCE=true` 추가 + 아래 모델 파일 둘 다 준비.
- ⚠ 충돌 위험 임계값 (`PROX_DANGER_RATIO=1.0`, `PROX_WARNING_RATIO=3.0`) 은 **모든 카메라 공통 baseline** — 시야/각도 다르면 *둔감/과민* 할 수 있어 **카메라마다 `.env` 에서 튜닝** 필요. 캘리브레이션 도입 시 미터 단위로 재설계 예정 (값 변경/이름 변경/제거 예정).

**실 모델 켜기 — 모델 파일 2개 준비 필수** (clone 직후엔 `models/` 가 비어있음):

```bash
# cam-01 — forklift_v1.pt (팀 자체 학습, Unity 영상): 팀 공유 받기
# 팀 클라우드에서 받아서 다음 경로에:
#   models/forklift_v1.pt   (~5.5MB)

# cam-02 — yolo11n.pt (COCO 사전학습): 명령 1줄로 자동 다운로드
cd models
python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')"   # ~5MB, 10초
cd ..

# 둘 다 있는지 확인
ls -lh models/forklift_v1.pt models/yolo11n.pt
```

⚠ `ultralytics` 가 호스트 .venv 에 없으면 위 python 명령 에러. 대신 컨테이너 안에서:
```bash
docker compose exec inference python -c "from ultralytics import YOLO; YOLO('/app/models/yolo11n.pt')"
```
(`./models` 가 컨테이너 `/app/models` 로 bind-mount 라 호스트에 자동 반영)

> 모델 / 영상 / 카메라 매핑은 [services/inference/inference_cameras.yaml](services/inference/inference_cameras.yaml) 한 곳. 모델 추가/교체 시 거기와 `models/` 둘 다 같이.
> 진단 / 함정은 [docs/first-run.md §2 프로젝트 파일 체크리스트](docs/first-run.md) 참고.
- DB 조회: `docker exec -it collision_detection-postgres-1 psql -U collision -d collision`

**특정 서비스만 재빌드할 때:**

```bash
docker compose up --build backend    # backend만
docker compose up --build inference  # inference만
```

**완전 초기화 (DB 포함):**

```bash
docker compose down -v   # 볼륨까지 삭제 → DB 초기화
docker compose up --build
```

**mock-camera 영상 교체 (한 곳만 만지면 됨):**

dev 환경은 `data/video/` 가 컨테이너 `/video/` 로 bind-mount 됨 → mp4 교체 시 **rebuild 불필요**.

```bash
# 1) 호스트 data/video/ 에 mp4 두기 (덮어쓰기 OK)
cp ~/Downloads/새영상.mp4 data/video/test5.mp4

# 2) mock-camera 만 재시작 — 다른 컨테이너 영향 없음
docker compose restart mock-camera
```

어느 mp4 가 어느 카메라에 매핑되는지 바꾸려면 [infra/mediamtx/mediamtx.yml](infra/mediamtx/mediamtx.yml) 의 `runOnInit` 의 `-i /video/XXX.mp4` 만 수정 (Dockerfile 안 만짐).

**카메라 설정 (영상 source / YOLO 모델 / class 매핑):** 한 곳에서 관리 — [services/inference/inference_cameras.yaml](services/inference/inference_cameras.yaml).

```yaml
# inference_cameras.yaml 발췌
cameras:
  - cam_id: cam-01
    source: rtsp://mock-camera:8554/test-cam   # RTSP 또는 "/video/test5.mp4" (mp4 직접)
    model_path: /app/models/forklift_v1.pt
    class_map: { 0: forklift, 1: person }       # 모델 native idx → 표준 라벨

  - cam_id: cam-02
    source: rtsp://mock-camera:8554/test-cam2
    model_path: /app/models/yolo11n.pt
    class_map: { 7: forklift, 0: person }       # COCO truck(7) → forklift 매핑

active_cam_id: cam-01   # CPU 절감 — 한 번에 한 카메라만 추론 (null = 모두 추론)
```

수정 후 `docker compose restart inference` 로 반영. 카메라 추가/제거, mp4 ↔ rtsp 전환, 모델 갈아치우기 모두 이 yaml 한 곳.

**시연 중 active 카메라 전환** (CPU 절감 — 카메라 N대 동시 추론은 Mac 4코어로 못 따라감):

```bash
curl -X PUT http://localhost:8000/api/active-cam/cam-02   # cam-02 로 전환
curl http://localhost:8000/api/active-cam                  # 현재 active 조회
curl -X DELETE http://localhost:8000/api/active-cam        # 해제 (모두 추론, 디버그용)
```

**포트 충돌 / 기타 오류** → [docs/first-run.md](docs/first-run.md) 트러블슈팅 섹션 참고

---

### 운영 환경 (EC2, prod)

빌드 없이 Docker Hub 이미지를 pull해서 실행합니다.

```bash
# EC2 접속 후 — Compose 파일 한 번만 내려받기
curl -O https://raw.githubusercontent.com/leon4study/collision_detection/main/docker-compose.prod.yml

# 실행
docker compose -f docker-compose.prod.yml up -d

# 상태 확인
docker compose -f docker-compose.prod.yml ps

# 실시간 로그
docker compose -f docker-compose.prod.yml logs -f
```

브라우저: `http://<EC2_IP>:8501`

**이미지 최신 버전으로 업데이트:**

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

EC2 설정 (Docker 설치, 보안그룹, Docker Hub push) → [docs/ec2-deploy.md](docs/ec2-deploy.md)

---

### GPU 활용 (NVIDIA 한정 — 다른 GPU 는 CPU 모드로)

> CPU 모드도 시연 영상 (1~2 카메라 30fps) 은 충분히 동작합니다. NVIDIA GPU 가 있으면 빨라지지만 *필수* 아님.

**컨테이너 GPU 가속은 NVIDIA 만 가능** — AMD / Intel iGPU / Apple Silicon 은 *GPU 가 있어도* 컨테이너 안에서 못 씁니다. (Apple Silicon 의 MPS 는 호스트 venv 직접 실행 시에만, 아래 Setup §4.)

NVIDIA GPU 가 있으면 **override 파일 한 줄 추가**해서 띄웁니다. 이 파일은 프로젝트 루트의 [`docker-compose.gpu.yml`](docker-compose.gpu.yml) — 기본 `docker-compose.yml` 위에 *얹어서* inference 컨테이너를 CUDA 베이스로 빌드 + GPU passthrough 추가:

```bash
docker compose \
    -f docker-compose.yml -f docker-compose.gpu.yml \
    up --build
```

`docker-compose.gpu.yml` 헤더 (40줄) 에 *override 가 정확히 뭘 바꾸는지* + 사용법 / 사전조건 / 검증 / 트러블이 다 적혀 있음 — 명령만 복붙하지 말고 한 번 열어보면 디버깅이 훨씬 빠릅니다. ([docs/configs-overview.md §GPU](docs/configs-overview.md#gpu-환경-설정-위치) 에도 요약.)

**사전 조건** (한 번만 호스트 셋업):

- NVIDIA GPU + 호환 드라이버 (`nvidia-smi` 출력 보여야)
- [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html) 설치 — Linux / WSL2 안에서 `sudo nvidia-ctk runtime configure --runtime=docker` 까지.
- OS 지원: ✅ Linux 네이티브 / ✅ Windows + WSL2 + Docker Desktop / ✅ EC2 G·P 인스턴스 / ❌ macOS / ❌ Windows 네이티브 Hyper-V

> **Windows 사용자**: 반드시 *WSL2 터미널 안에서* docker 명령 실행 (PowerShell 의 docker 는 GPU 못 봄). 단계별 절차 → [docs/first-run.md §Windows 데스크탑 (WSL2 절차)](docs/first-run.md#windows-데스크탑-wsl2-절차).
>
> **EC2 G·P 인스턴스**: Deep Learning AMI 쓰면 드라이버 + Container Toolkit 기본 설치. 자세히는 → [docs/first-run.md §EC2 G·P 인스턴스](docs/first-run.md#ec2-gp-인스턴스).

**검증**:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml \
    run --rm inference \
    python -c "import torch; print('cuda:', torch.cuda.is_available())"
# → cuda: True 면 정상
```

자세한 트러블슈팅 (passthrough 안 됨, CUDA OOM 등) → [docs/first-run.md §GPU 트러블슈팅](docs/first-run.md#gpu-트러블슈팅)

---

### 테스트 / 코드 검사

Python 가상환경 활성화 후:

```bash
make test       # pytest (coverage 포함)
make lint       # ruff + mypy 전체 검사
make format     # black + ruff --fix 자동 수정
```

단일 테스트:

```bash
pytest tests/test_smoke.py::test_version
```

커밋 전 전체 pre-commit 검사:

```bash
pre-commit run --all-files
```

---

**문서 바로가기**

| 목적 | 파일 |
|------|------|
| 현재 Phase / 미결 항목 | [docs/STATUS.md](docs/STATUS.md) |
| 시스템 구조 / 데이터 흐름 | [docs/architecture.md](docs/architecture.md) |
| 로컬 Docker 첫 실행 가이드 | [docs/first-run.md](docs/first-run.md) |
| 운영 트러블슈팅 (502/404, 영상, DNS) | [docs/troubleshooting.md](docs/troubleshooting.md) |
| Docker 용량 / Desktop 손상 복구 | [docs/docker-cleanup.md](docs/docker-cleanup.md) |
| EC2 배포 상세 | [docs/ec2-deploy.md](docs/ec2-deploy.md) |
| 데이터 보존 정책 | [docs/data-governance.md](docs/data-governance.md) |

---

## Requirements

- **Python 3.11 이상 필수** (3.10 이하 불가)
- Git
- (선택) NVIDIA GPU + CUDA 12.1 — 학습/대규모 추론 시

## Setup

### 1. Clone & Python 확인

```bash
git clone <repo-URL>
cd collision_detection
python3 --version    # 3.11+ 인지 확인
```

3.11 미만이면 [pyenv](https://github.com/pyenv/pyenv) 또는 [python.org 설치](https://www.python.org/downloads/) 후 진행.

### 2. 가상환경 생성 + 활성화

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
```

프롬프트에 `(.venv)` 가 보이면 활성화 성공.

### 3. 내 역할에 맞는 의존성 그룹 확인

> **`pyproject.toml` 이 뭔가요?**
> Python 프로젝트의 "설정 파일"입니다. 어떤 라이브러리가 필요한지, Python 버전, 코드 검사 도구(ruff, black 등) 설정을 모아둔 텍스트 파일이에요.

`pyproject.toml` 을 직접 편집할 필요 없습니다. 라이브러리는 역할별 그룹으로 미리 나눠져 있습니다:

| 그룹 | 포함 라이브러리 | 누가 쓰나 |
|---|---|---|
| `inference` | torch, ultralytics (YOLO), opencv, deep-sort-realtime | 추론 담당 |
| `app` | fastapi, uvicorn, redis, pandas | 백엔드 (FastAPI) 담당 |
| `dev` | pytest, ruff, black, mypy, pre-commit | 모든 Python 개발자 |

> 프론트엔드(React)는 Python 의존성이 아니라 **Node 기반**입니다. `services/frontend/` 안에서 `npm install` 로 따로 셋업합니다 — README "로컬 개발 시" 섹션 참고.

→ 5번 설치 단계에서 내 역할에 맞는 그룹을 골라 설치합니다.

### 4. PyTorch 설치 (OS별)

torch 는 OS/GPU 별로 휠(=배포 파일)이 달라서 **`pyproject.toml` 에 넣지 않고 따로 설치하는 게 안전**합니다. 본인 환경에 맞는 명령어 한 줄 실행:

| 환경 | 명령어 |
|---|---|
| **macOS (Apple Silicon, MPS)** | `pip install torch torchvision` |
| **Windows / Linux + NVIDIA GPU (CUDA 12.1)** | `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121` |
| **CPU only (GPU 없음)** | `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu` |

설치 확인:
```bash
python -c "import torch; print(torch.__version__); print('cuda:', torch.cuda.is_available()); print('mps:', torch.backends.mps.is_available())"
```
- macOS: `mps: True` 나오면 정상
- NVIDIA: `cuda: True` 나오고 버전 끝에 `+cu121` 붙어있으면 정상
- CPU: 둘 다 `False` 면 정상

### 5. 의존성 설치

내 역할에 맞는 명령어 한 줄 실행:

```bash
pip install --upgrade pip

# 추론 담당 (YOLO, DeepSORT, OpenCV 작업)
pip install -e ".[dev,inference]"

# 백엔드 담당 (FastAPI 작업) — React 프론트엔드는 Python deps 아님
pip install -e ".[dev,app]"

# 전부 로컬에서 만져볼 때 (코드 다 보고 싶을 때)
pip install -e ".[dev,app,inference]"

pre-commit install
pre-commit install --hook-type commit-msg
```

> `-e ".[dev,app]"` 풀어쓰면: "이 프로젝트(.)를 편집 가능 모드(`-e`)로 설치하되, `dev` + `app` 그룹 라이브러리도 같이 설치해라." `-e` 덕분에 `src/` 코드를 수정하면 Python 재시작 없이 바로 반영됩니다.

> 패키지 구조 (`src/` 레이아웃) 와 `pip install -e` 동작 원리 자세히: [docs/python-packaging.md](docs/python-packaging.md)

자세한 cross-platform 주의사항은 [docs/cross-platform.md](docs/cross-platform.md) 참고.

### 6. 동작 확인

```bash
collision_detection --help
collision_detection info
```

## Usage

```bash
collision_detection --help
```

## Development

```bash
make test       # pytest
make lint       # ruff + mypy
make format     # black + ruff --fix
```

> **이 세 명령은 모두 로컬 셸 명령**입니다. GitHub Actions / Jenkins 같은 CI 와 무관하게
> 언제든 본인 노트북에서 직접 실행할 수 있어요. CI 가 설정돼있으면 같은 명령을 PR 마다
> 자동으로 돌리는 것뿐 — `make lint` 자체는 그냥 `ruff check + mypy` 의 별명입니다.
> 개발 중 "지금 코드 ruff/mypy 통과하나?" 빠르게 확인하고 싶을 때 수동 실행 추천 (pre-commit 훅이
> 잡아주는 범위보다 더 넓음 — 전체 코드 + mypy 포함).

pre-commit 은 커밋 시 자동 실행됩니다. 수동 검사:
```bash
pre-commit run --all-files
```

## Project Structure (폴더 구조 설명)

```
collision_detection/
├── src/collision_detection/   ← 공유 라이브러리 (세 서비스 모두 import 가능)
│   ├── config.py              설정값 (환경변수 읽기)
│   └── cli.py                 커맨드라인 도구
│
├── services/                  ← 각 컨테이너의 진입점 (서비스별 코드)
│   ├── backend/               FastAPI 백엔드 (REST 13종 + WebSocket 브로커)
│   │   ├── main.py            서버 진입점
│   │   ├── streaming.py       WS /internal/ingest 수신 + /ws/detect broadcast
│   │   ├── db.py              ORM 모델 + PostgreSQL 초기화
│   │   ├── governance.py      이벤트 보존 기간 정책
│   │   ├── schemas.py         요청/응답 Pydantic 모델
│   │   └── Dockerfile         pip install -e ".[app]"
│   ├── inference/             추론 서버 (현재 더미 트랙, Phase 3에서 YOLO+DeepSORT 연결)
│   │   ├── server.py          RTSP 루프 + MJPEG 스트리밍 + backend push
│   │   └── Dockerfile         pip install -e ".[inference]"
│   └── frontend/              React 대시보드 (Vite + TypeScript)
│       ├── package.json       npm 의존성 + 스크립트 (dev / build / preview)
│       ├── vite.config.ts     Vite 빌드 설정 + 백엔드/스트림 프록시
│       ├── src/
│       │   ├── hooks/         useDetectionStream, useEvents, useStats, useSystem
│       │   ├── types/         detection.ts, api.ts (backend 스키마 TypeScript 미러)
│       │   ├── components/    VideoPanel, KpiPanel, CameraListPanel 등
│       │   ├── main.tsx       진입점
│       │   └── App.tsx        최상위 컴포넌트 (레이아웃 조정)
│       └── Dockerfile         Vite 빌드 → Nginx static serve (multi-stage)
│
├── infra/mediamtx/            mock-camera 서비스 (mp4 → RTSP 루프 스트리밍)
│   ├── mediamtx.yml           mediamtx 설정 (RTSP 경로, auth 없음)
│   └── Dockerfile             mediamtx + ffmpeg
│
├── docker-compose.yml         5개 컨테이너 정의 (frontend, backend, postgres, inference, mock-camera)
├── docker-compose.override.yml dev 전용 — bind mount + hot-reload 자동 적용
└── pyproject.toml             deps 그룹 정의 (inference / app / dev)
```

### src/ 와 services/ 가 나뉜 이유

`src/collision_detection/` 은 **세 서비스가 함께 쓰는 공통 코드**입니다. 예를 들어 `config.py` 에 환경변수 읽는 로직을 한 번만 쓰면, backend / inference / frontend 모두 `from collision_detection.config import Settings` 로 가져다 씁니다.

`services/*/` 는 **각 컨테이너만의 코드**입니다. backend 의 API 라우터, inference 의 YOLO 추론 루프, frontend 의 React UI가 여기 있습니다.

**Dockerfile 패턴** (서비스별로 다름):

- **backend / inference** (Python): `pip install -e ".[그룹]"` 로 공통 코드 + 그룹별 라이브러리 설치 후 `COPY services/서비스명/` 으로 서비스 코드 복사.
- **frontend** (React): Node 기반이므로 Python deps 와 무관. multi-stage Dockerfile 로 `npm run build` → 결과물(`dist/`)을 Nginx 이미지로 복사해서 static serve.
- **mock-camera** (mediamtx): `infra/mediamtx/` 에 별도 Dockerfile. mediamtx + ffmpeg 로 mp4 파일을 RTSP 스트림으로 루프 재생.
- **postgres**: 공식 `postgres:16-alpine` 이미지 사용. Dockerfile 없음.

### Docker로 전체 띄우기

→ 상단 **빠른 시작** 섹션 참고.

### 로컬(Docker 없이) 특정 서비스만 실행

Docker 없이 서비스 하나만 띄울 때 (Python 환경 셋업 완료 후):

```bash
# 백엔드만
cd services/backend && uvicorn main:app --reload --port 8080

# 프론트엔드만 (Node 필요)
cd services/frontend && npm install && npm run dev   # http://localhost:5173

# 추론 서버만
cd services/inference && uvicorn server:app --reload --port 8000
```

---

## Cross-platform notes (코드 작성 전 필독)

Mac / Windows 혼용 팀이라 다음 3가지는 **코드 작성 시 반드시** 지켜주세요. 안 그러면 한쪽에서만 돌아가는 코드가 됩니다.

### 1. 경로는 항상 `pathlib.Path` — 슬래시 하드코딩 금지

**❌ 하지 말 것:**
```python
video_path = "data/raw/sample.mp4"           # Windows 에서 깨짐
output = "logs/runs/" + run_id + "/result.csv"  # 슬래시 빠뜨리기 쉬움
```

**✅ 권장:**
```python
from pathlib import Path

# 경로 조합은 / 연산자
video_path = Path("data") / "raw" / "sample.mp4"
output = Path("logs") / "runs" / run_id / "result.csv"

# 프로젝트 루트 기준 (모듈 어디서 import 되든 안전)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
config = PROJECT_ROOT / "configs" / "default.yaml"

# 자주 쓰는 메서드
output.parent.mkdir(parents=True, exist_ok=True)   # 부모 디렉터리 생성
if config.exists(): ...
text = config.read_text(encoding="utf-8")

# 외부 라이브러리(cv2 등)에 넘길 땐 str() 변환
import cv2
cap = cv2.VideoCapture(str(video_path))
```

**핵심 룰:** 경로는 `Path` 로 시작 → 외부 라이브러리 직전에만 `str()`. 결합은 `+` 나 `f"{a}/{b}"` 말고 **`/` 연산자**.

### 2. PyTorch 디바이스는 자동 분기 — `cuda`/`mps`/`cpu` 하드코딩 금지

**❌ 하지 말 것:**
```python
device = torch.device("cuda")   # Mac 에서 죽음
model.to("mps")                 # Windows 에서 죽음
```

**✅ 권장 — 공통 유틸로 만들어 쓰세요:**
```python
import torch

def get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")           # Windows/Linux + NVIDIA
    if torch.backends.mps.is_available():
        return torch.device("mps")            # Apple Silicon
    return torch.device("cpu")                # 그 외

device = get_device()
model.to(device)
```

### 3. 줄바꿈은 LF 통일 — 자동 처리됨

`.gitattributes` + pre-commit `mixed-line-ending` 훅이 자동으로 처리합니다. 본인이 신경쓸 건 없지만, **diff 가 통째로 변경된 것처럼 나오면** CRLF/LF 충돌입니다 — `git add --renormalize .` 로 해결.

---

더 자세한 내용 (Heavy training 환경, 트러블슈팅 표 등): [docs/cross-platform.md](docs/cross-platform.md)

---

## Docker 용량 관리

이 프로젝트는 `docker buildx`로 EC2용 이미지를 빌드합니다. 사용 후 정리하지 않으면 **빌드 캐시 20GB+, 빌더 볼륨 10GB+** 가 쌓입니다.

```bash
# 현재 사용량 확인
docker system df

# 빌드 캐시 정리 (재빌드 시간 약간 증가)
docker buildx prune -f

# 빌더 자체 제거 (~10GB 해제) — EC2 배포 안 할 때
docker buildx rm multi-builder

# 다시 필요할 때 재생성
docker buildx create --use --name multi-builder
```

상세 절차 (단계별 메뉴 · EC2 배포 전후 절차): [docs/docker-cleanup.md](docs/docker-cleanup.md)

## License

MIT
