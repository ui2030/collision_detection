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

PyTorch is **not in default deps**. Install per-OS:

```bash
# Mac (Apple Silicon, MPS support)
pip install torch torchvision

# Windows / Linux with NVIDIA GPU (CUDA 12.1)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121

# CPU-only fallback
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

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
