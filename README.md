# collision_detection

> YOLO + DeepSORT 기반 충돌 위험 감지 (CV 팀 프로젝트).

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

### 3. ML/CV 의존성 활성화 (`pyproject.toml` 편집)

> **`pyproject.toml` 이 뭔가요?**
> Python 프로젝트의 "설정 파일" 입니다. 이 프로젝트가 어떤 라이브러리(=의존성)를 필요로 하는지, 어떤 Python 버전을 써야 하는지, 코드 검사 도구(ruff, black 등)를 어떻게 돌릴지 등을 모아둔 텍스트 파일이에요.
> `.toml` 은 이 파일이 쓰는 포맷 이름 (TOML = Tom's Obvious Minimal Language). 사람이 읽기 쉬운 key-value 형식이라고만 알면 충분합니다.
> 우리가 편집할 부분은 **`dependencies = [ ... ]`** 안의 라이브러리 목록뿐입니다.

이 프로젝트의 ML/CV 의존성(`torch`, `ultralytics`, `opencv-python` 등)은 **기본 비활성화(주석 처리)** 상태입니다. 본인이 작업할 부분에 필요한 것만 직접 주석 해제하세요.

`pyproject.toml` 을 열고 `dependencies = [ ... ]` 안에서 `#` 을 지우면 활성화됩니다:

```toml
dependencies = [
    "loguru>=0.7",
    "pydantic-settings>=2.0",
    "typer>=0.12",
    # 필요한 것만 주석(#) 해제 ↓
    # "torch>=2.2",                 # ← 4번에서 별도 설치 권장
    # "ultralytics>=8.2",           # YOLO 사용 시
    # "opencv-python>=4.9",         # 이미지/비디오 처리 시
    # "deep-sort-realtime>=1.3",    # 객체 추적 시
    # "numpy>=1.26",
    # "pandas>=2.2",
    # "streamlit>=1.32",            # UI 만들 때
]
```

> 한 번에 다 풀지 마세요 — 안 쓰는 거까지 깔리면 설치 시간 길어지고 오류 가능성↑. **본인이 당장 쓸 것만**.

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

```bash
pip install --upgrade pip
pip install -e ".[dev]"
pre-commit install
pre-commit install --hook-type commit-msg
```

`-e ".[dev]"` 은 "이 프로젝트(.)를 편집 가능 모드(`-e`)로 설치하고, 개발용 추가 패키지(`[dev]`: pytest, ruff, mypy 등)도 같이" 라는 뜻입니다.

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

pre-commit 은 커밋 시 자동 실행됩니다. 수동 검사:
```bash
pre-commit run --all-files
```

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
