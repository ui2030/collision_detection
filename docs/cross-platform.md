# Cross-platform notes (Mac / Windows / Linux)

## Why this matters
Mac and Windows differ in:
- Line endings (LF vs CRLF) — handled by `.gitattributes`
- Path separators — always use `pathlib.Path`, never raw `/` or `\`
- GPU backends — Mac=MPS, Windows/Linux=CUDA
- Python install paths

## Required one-time team setup

```bash
# Mac/Linux
git config --global core.autocrlf input

# Windows (in Git Bash or PowerShell)
git config --global core.autocrlf true
```

## Path handling (`pathlib.Path`)

Mac/Linux 는 `/`, Windows 는 `\` 로 경로 구분자가 다릅니다. Python 의 `open()` 은 Windows 에서도 `/` 를 받아주지만, OS API 호출이나 외부 툴(ffmpeg, OpenCV 등)에 넘기는 순간 깨집니다. **모든 경로는 `pathlib.Path` 로 다루세요.**

### ❌ 하지 말 것

```python
# 슬래시 직접 박은 케이스
video_path = "data/raw/sample.mp4"
output = "logs/runs/" + run_id + "/result.csv"

# os.path.join 도 OK 하긴 한데 구식
import os
config = os.path.join("configs", "default.yaml")
```

### ✅ 권장 패턴

```python
from pathlib import Path

# 1) 경로 조합은 / 연산자
video_path = Path("data") / "raw" / "sample.mp4"

# 2) 동적 경로
run_id = "20260430_001"
output = Path("logs") / "runs" / run_id / "result.csv"

# 3) 프로젝트 루트 기준 절대 경로 (모듈 어디서 import 되든 안전)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
config = PROJECT_ROOT / "configs" / "default.yaml"

# 4) 자주 쓰는 메서드
output.parent.mkdir(parents=True, exist_ok=True)   # 부모 디렉터리 생성
if config.exists(): ...                             # 존재 확인
text = config.read_text(encoding="utf-8")           # 읽기
output.write_text("...", encoding="utf-8")          # 쓰기
for f in Path("data/raw").glob("*.mp4"): ...        # 패턴 매칭

# 5) 외부 라이브러리에 넘길 때 (cv2 등 일부는 str 만 받음)
import cv2
cap = cv2.VideoCapture(str(video_path))             # ← str() 변환 필요
```

### 핵심 룰

- 경로는 항상 `Path` 로 시작 → 외부 라이브러리에 넘기기 직전에만 `str()`
- 결합은 `+` 나 `f"{a}/{b}"` 대신 **`/` 연산자**
- 절대 경로 기준점은 `Path(__file__).resolve().parent...` 로 잡으면 어디서 실행해도 안전

## Python 3.11

Pin via `.python-version`. Install with:
- macOS: `brew install python@3.11` or `pyenv install 3.11`
- Windows: from python.org installer, or `pyenv-win`
- Linux: `pyenv install 3.11`

## Device-agnostic PyTorch (if used)

```python
import torch

def get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():  # Apple Silicon
        return torch.device("mps")
    return torch.device("cpu")
```

## PyTorch installation

PyTorch is **intentionally not in default deps** (`pyproject.toml` 의 `torch>=2.2` 가 주석 처리). 이유: OS/GPU 별로 휠이 달라 단일 명령으로 모두 처리할 수 없기 때문. 각자 환경에 맞춰 별도 설치하세요:

```bash
# Mac (Apple Silicon, MPS support)
pip install torch torchvision

# Windows / Linux with NVIDIA GPU (CUDA 12.1)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121

# CPU-only fallback
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

설치 후 `pyproject.toml` 의 `torch` 라인 주석을 풀어둬도 OK — 이미 설치돼있어 `pip install -e ".[dev]"` 가 건너뜁니다.

## Heavy training

Mac MPS is slower than CUDA. For real training runs:
- Use a Windows teammate's NVIDIA GPU, or
- Use Google Colab / Lambda Labs / RunPod

Mac is fine for development, debugging, and inference.

## Common gotchas

| Symptom | Cause | Fix |
|---|---|---|
| Diff shows every line changed | CRLF vs LF | Ensure `.gitattributes` committed; re-run `git add --renormalize .` |
| `\r` in shell scripts | Saved as CRLF | Convert: `dos2unix script.sh` |
| `ModuleNotFoundError` after install | Editable install missing | `pip install -e .` |
| YOLO/CUDA errors on Mac | Wrong torch wheel | Install Mac wheel (no `--index-url`) |
