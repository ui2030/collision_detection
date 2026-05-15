# collision_detection

> YOLO + DeepSORT 기반 지게차 충돌 위험 감지 (CV 팀 프로젝트).
> 현재 Phase 2 완료 (PostgreSQL + REST API 13종 + React 대시보드 초안) — Phase 3 (실추론 연결) 대기 중.

**현재 Phase / 미결 항목**: [docs/STATUS.md](docs/STATUS.md)
**시스템 구조 / 데이터 흐름**: [docs/architecture.md](docs/architecture.md)
**로컬 Docker 첫 실행**: [docs/first-run.md](docs/first-run.md)
**EC2 배포**: [docs/ec2-deploy.md](docs/ec2-deploy.md)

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

```bash
# 처음 빌드 + 실행 (5개 컨테이너 모두)
docker compose up --build

# 코드 바꾼 뒤 재시작 (override.yml 덕분에 rebuild 불필요, 파일 저장하면 자동 반영)
docker compose up

# 특정 서비스만 재빌드
docker compose up --build inference
```

띄운 후 확인 URL:

| 서비스 | URL |
|--------|-----|
| 프론트엔드 대시보드 | `http://localhost:8501` |
| 백엔드 API 문서 (Swagger) | `http://localhost:8080/docs` |
| 추론 서버 MJPEG 스트림 | `http://localhost:8000/stream.mjpg` |
| PostgreSQL (DBeaver 등) | `localhost:5432` (user/pw: collision) |

dev 환경에서는 `docker-compose.override.yml` 이 자동 적용되어 `src/` 와 `services/*/` 를 컨테이너 안으로 bind-mount합니다. 파일 저장 → 서버 자동 재시작.

### 로컬(Docker 없이) 개발 시

```bash
# 백엔드 서버만 띄울 때
cd services/backend
uvicorn main:app --reload --port 8080

# 프론트엔드만 띄울 때 (React + Vite dev server)
cd services/frontend
npm install        # 처음 한 번만
npm run dev        # http://localhost:5173 (기본 Vite 포트)

# 추론 서버만 띄울 때
cd services/inference
uvicorn server:app --reload --port 8000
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

## License

MIT
