# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`collision_detection` — YOLO + DeepSORT based collision-risk detection (CV team project). Currently a scaffolded Python 3.11+ package; the actual detection/tracking/risk-scoring/Streamlit UI code is not yet implemented (see [HANDOFF.md](HANDOFF.md) for current status and next steps).

## Common commands

Most workflows go through the `Makefile` (Unix-style; on Windows run the underlying commands directly):

```bash
make test       # pytest (with coverage on src/)
make lint       # ruff check + mypy
make format     # black + ruff --fix
```

Single test: `pytest tests/test_smoke.py::test_version`

CLI entry point (registered in `pyproject.toml` as `collision_detection`):

```bash
collision_detection --help
collision_detection info     # prints resolved settings
collision_detection hello
```

Pre-commit (auto-runs on commit; manual sweep below):

```bash
pre-commit run --all-files
```

## Architecture

### Package layout (`src/` layout)

The project uses the **src layout**: importable code lives under `src/collision_detection/`, never directly at repo root. `pip install -e ".[dev]"` is required so the package resolves; without it imports fail. Background: [docs/python-packaging.md](docs/python-packaging.md).

Current modules (intentionally minimal — placeholders for the real pipeline):

- `src/collision_detection/__init__.py` — configures **loguru** sinks at import time (stderr + rotating file under `logs/`). Importing the package anywhere triggers logger setup.
- `src/collision_detection/config.py` — `Settings` (pydantic-settings) loaded from environment / `.env`. The module-level `settings` singleton is the canonical config access point; do not re-instantiate `Settings()`.
- `src/collision_detection/cli.py` — Typer app exposed as the `collision_detection` console script via `[project.scripts]` in `pyproject.toml`.

### Dependency activation pattern

ML/CV deps (`torch`, `ultralytics`, `opencv-python`, `deep-sort-realtime`, `numpy`, `pandas`, `streamlit`) are **commented out** in `pyproject.toml` `dependencies = [...]` by design. Uncomment only what you actually need, then re-run `pip install -e ".[dev]"`. Do not uncomment everything at once — slows install and surfaces unused conflicts.

`torch` is the exception: install it **separately** with the OS/GPU-specific index URL (Mac MPS / Windows-Linux CUDA / CPU-only) — see README §4. Uncommenting `torch` in `pyproject.toml` after a manual install is fine; pip will see it's already satisfied.

## Cross-platform rules (mandatory)

The team mixes macOS and Windows. These three rules are non-negotiable — violating them produces code that runs on only one OS:

1. **Paths use `pathlib.Path`, not strings.** Combine with `/`, never with `+` or f-strings. Convert to `str()` only at the boundary to libraries that require it (e.g. `cv2.VideoCapture(str(path))`). Anchor absolute paths from `Path(__file__).resolve().parent...`.
2. **Torch device is auto-detected, not hardcoded.** Implement / reuse a `get_device()` helper that returns `cuda` → `mps` → `cpu` in that order. Never hardcode `torch.device("cuda")` or `.to("mps")`.
3. **Line endings are LF.** Handled automatically by `.gitattributes` + the `mixed-line-ending` pre-commit hook. If a diff shows every line changed, it's a CRLF/LF mix — fix with `git add --renormalize .`.

Full reference: [docs/cross-platform.md](docs/cross-platform.md).

## Commit & pre-commit conventions

`.pre-commit-config.yaml` enforces:

- **Conventional Commits** (via `conventional-pre-commit`) — commit messages must follow `type(scope): subject` (e.g. `feat:`, `fix:`, `docs:`, `chore:`). Non-conforming messages are rejected.
- **5-file limit per commit** (custom local hook `limit-files`) — staging more than 5 files in one commit fails the hook. Split commits accordingly; do not work around this.
- ruff (lint + format), black, trailing whitespace, EOF fixer, large-file guard (10 MB), merge-conflict marker check.

If a hook fails, fix the underlying issue and create a **new** commit — do not `--amend` (the pre-commit failure means the commit didn't land, so amend would rewrite the previous one). Do not pass `--no-verify` to skip hooks.

## Tooling config (where to look)

All tool configuration lives in `pyproject.toml`:

- ruff: line-length 100, target py311, rules `E F I B UP SIM`, ignores `E501`
- black: line-length 100, target py311
- mypy: py311, `strict = false`, `ignore_missing_imports = true`
- pytest: `testpaths = ["tests"]`, auto-runs coverage on `src/` (`--cov=src --cov-report=term-missing`)

Python pin: `requires-python = ">=3.11"` (3.10 and below are explicitly unsupported — `ResolutionTooDeep` errors trace back to this; see HANDOFF.md troubleshooting).
