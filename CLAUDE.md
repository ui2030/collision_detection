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
  - Common types: `feat` (new feature), `fix` (bug fix), `docs` (docs only), `chore` (build/config/deps), `refactor` (no behavior change), `test` (tests only)
- **Branch naming** — `type/brief-description` (same types as above, e.g. `feat/phase1-rtsp-loop`, `fix/uvicorn-reload`). Lowercase, hyphens only.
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
> Project-specific context for Claude Code. 세션 시작 시 자동 로드됨.

## Project
- **Name**: collision_detection
- **What**: YOLO + DeepSORT 기반 충돌 위험 감지 (CV team project)
- **Stack**: Python 3.11+, ultralytics, deep-sort-realtime, opencv-python, Streamlit
- **Repo**: https://github.com/leon4study/collision_detection

## Team
- Mac (lead: Jun) + Windows 팀원들 혼용
- 일부 팀원은 Python/git 초보 — jargon 풀어쓰기
- 한국어로 응답

## Hard requirements (스타일 아닌 실제 제약)
- **Python 3.11+** (`pyproject.toml` `requires-python = ">=3.11"`)
- **Cross-platform 동작 필수** — 한쪽 OS 에서만 돌아가는 코드 거부됨
  - 경로: `pathlib.Path` 사용, 슬래시 하드코딩 금지
  - PyTorch 디바이스: `cuda`/`mps`/`cpu` 자동 분기 (README "Cross-platform notes" §2 의 `get_device()` 템플릿 참고)
  - 줄바꿈: LF (`.gitattributes` + pre-commit 이 자동 처리)
- **`main` 브랜치 보호**: PR 만 허용, CI 통과 필수, 직접 push 차단

## Project decisions (스타일 아닌 이미 결정된 사항)
- ML/CV 의존성 (`torch`, `ultralytics` 등) 은 `pyproject.toml` 에 **의도적으로 주석 처리**. 각자 필요한 것만 해제. 이유: OS/GPU 별 torch 휠이 pyproject deps 로 표현 불가.
- src layout (`src/collision_detection/`) — PyPA 표준
- pre-commit + ruff + black + mypy 사용 (셋업: `pre-commit install`)

## Documentation map
- **셋업 가이드**: [README.md](README.md)
- **Cross-platform 코드 룰** (코드 작성 전 필독): [README.md "Cross-platform notes"](README.md) (인라인) + [docs/cross-platform.md](docs/cross-platform.md) (deep dive)
- **Python packaging primer** (`pip install -e`, src layout, egg-info): [docs/python-packaging.md](docs/python-packaging.md)
- **Architecture / ADRs**: `docs/architecture.md`, `docs/adr/`

## 의도적으로 적지 않은 것
다음은 **팀 합의 전이라 미정**:
- Commit message 포맷 (type 종류는 위 "Commit & pre-commit conventions" 참고)
- ~~Branch 명명 패턴~~ → `type/brief-description` 으로 결정 (위 참고)
- PR merge 전략 (squash / merge / rebase)
- 리뷰 승인 수
- 그 외 개인 스타일 영역

→ 본인 (Jun) 또는 팀이 정하기 전엔 임의로 강제하지 말 것. 질문 받으면 trade-off 만 설명하고 결정은 팀, 팀장에게 맡김.
