# collision_detection

> One-line description goes here.

## Setup

```bash
# 1) Python 3.11 (use pyenv if needed)
python3 --version

# 2) Virtual environment
python3 -m venv .venv
source .venv/bin/activate          # macOS/Linux
# .venv\Scripts\activate          # Windows PowerShell

# 3) Install
pip install -e ".[dev]"
pre-commit install
```

## Usage

```bash
collision_detection --help
```

## Development

```bash
make test       # run tests
make lint       # ruff + mypy
make format     # black + ruff --fix
```

## Cross-platform notes

See [docs/cross-platform.md](docs/cross-platform.md) for Mac/Windows compatibility.

## License

MIT
