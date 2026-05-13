# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 세션 시작 시 읽는 순서

세션 시작 직후 아래 순서로 읽어라:

1. `docs/STATUS.md` — 현재 Phase, 동작 확인 URL, 미결 항목
2. `HANDOFF.md` — 개인 인수인계 메모 (gitignore됨, Jun 개인용)
3. `git log --oneline -10` — 현재 브랜치 최근 커밋 확인

## 작업별 읽는 순서

| 작업 | 먼저 읽어야 할 파일 |
|------|-------------------|
| Python 코드 작성 | README "Cross-platform notes" (인라인) → 필요 시 `docs/cross-platform.md` |
| Docker / 인프라 | `docs/first-run.md` |
| 설계 제안 / ADR | `docs/proposals/` , `docs/adr/` |
| CI/CD 작업 | `docs/proposals/02-cicd-setup.md` |
| 커밋 / PR | 이 파일 `## Commit & pre-commit conventions` 섹션 |

## Auto-read 금지

다음 파일은 **필요할 때만** 열어라 — 매 세션 자동 로드 시 컨텍스트 낭비:

- `docs/cross-platform.md` — 크고 상세함. 크로스플랫폼 버그 디버깅 때만.
- `docs/python-packaging.md` — 패키징 구조 질문 때만.
- `docs/adr/` — 관련 ADR 번호가 특정됐을 때만.

## 개인 프롬프트 도구 (`local/prompts/` — gitignore됨)

Jun 개인 워크플로우용 Claude 프롬프트 템플릿. 필요할 때 직접 붙여넣어 사용.

| 파일 | 용도 | 사용 시점 |
|------|------|-----------|
| `컨텍스트_사용량_표기.txt` | 응답 끝마다 `[Context: ~X%]` 표시 + 5% 단위 마일스톤 알림 | 긴 세션에서 컨텍스트 소모 추적 |
| `PDF_PPT_Markdown_추출_프롬프트.txt` | PDF/PPT를 Markdown으로 정확하게 추출 (누락·변형 없이 원문 그대로) | PDF/PPT 문서를 텍스트로 변환할 때. poppler(`pdftotext`/`pdftoppm`) 설치 필요 |
| `인용_기반_학습_리포트_생성용_분석_프롬프트.txt` | 소스 문서 기반 7섹션 학습 리포트 생성 (인용 근거 의무화) | 논문·문서 공부 후 분석 리포트 작성 |
| `NotebookLM_세션종료_리추얼.txt` | 세션 종료 시 `SESSION_LOG.md`에 진행 상황·교훈·다음 작업 자동 기록 | 세션 마무리 시 "close out" / "wrap up" 신호로 실행 |

## Project

`collision_detection` — YOLO + DeepSORT based collision-risk detection (CV team project). Python 백엔드 (FastAPI) + **React 프론트엔드** 구조. Currently a scaffolded Python 3.11+ package; detection/tracking/risk-scoring 파이프라인 및 React UI 모두 미구현 (see [HANDOFF.md](HANDOFF.md) for current status and next steps).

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

ML/CV deps (`torch`, `ultralytics`, `opencv-python`, `deep-sort-realtime`, `numpy`, `pandas`) are **commented out** in `pyproject.toml` `dependencies = [...]` by design. Uncomment only what you actually need, then re-run `pip install -e ".[dev]"`. Do not uncomment everything at once — slows install and surfaces unused conflicts.

> 참고: 프론트엔드는 **React** (별도 디렉토리, Node 기반) — Python deps와 무관. `pyproject.toml` 에 남아있는 `streamlit` 항목은 초기 scaffold 잔재이며 제거 예정 (별도 PR).

`torch` is the exception: install it **separately** with the OS/GPU-specific index URL (Mac MPS / Windows-Linux CUDA / CPU-only) — see README §4. Uncommenting `torch` in `pyproject.toml` after a manual install is fine; pip will see it's already satisfied.

## Commit & pre-commit conventions

`.pre-commit-config.yaml` enforces:

- **Conventional Commits** (via `conventional-pre-commit`) — `type(scope): subject` 형식. scope는 생략 가능 (`feat: ...` OK).
  - Types: `feat` · `fix` · `docs` · `chore` · `refactor` · `test` · `exp`(실험/탐색)
- **Branch naming** — `type/brief-description` (e.g. `feat/phase1-rtsp-loop`, `fix/uvicorn-reload`). 소문자 + 하이픈만.
- **5-file limit per commit** — 한 커밋에 5개 초과 스테이징 시 훅이 거부. 커밋을 쪼개서 해결; `--no-verify` 금지.
- ruff · black · trailing whitespace · EOF · large-file(10 MB) · merge-conflict marker.

**커밋 단위 기준** (작게 쪼개기):
- UI 컴포넌트 / API 호출 코드 / 에러 처리 / validation / loading 상태 → 각각 별도 커밋

**커밋 메시지 본문**: 길고 상세하게 써도 됨. `What/Why/구현 상세` 순으로 작성.

훅 실패 시 원인을 고쳐서 **새 커밋** 생성 — `--amend` 금지 (실패한 커밋은 미착지).

## Git 협업 전략

**Trunk-based + Squash Merge** — CI/CD 친화적, 선형 히스토리 유지.

| 레이어 | 전략 |
|--------|------|
| Branching | `main` + 단명 feature 브랜치 |
| Merge | **Squash and Merge** (PR 1개 = main 커밋 1개) |
| 로컬 최신화 | `git rebase origin/main` (머지 전) |
| PR 크기 | 1 목적, 500줄·파일 20개 이내, 1~3일 내 머지 가능 |
| 리뷰 | 1명 이상 승인 + CI 통과 필수 |

**워크플로우**

```bash
git checkout -b feat/some-feature   # main 에서 브랜치
# ... 작업 + 커밋 ...
git fetch origin
git rebase origin/main              # 머지 전 최신 main 따라잡기
git push origin feat/some-feature
# → GitHub 에서 PR → Squash and Merge
git branch -d feat/some-feature     # 로컬 정리 (원격은 GitHub 자동 삭제 설정)
```

> ⚠ 머지된 브랜치 재사용 금지 — squash 특성상 충돌 발생.

**PR 본문 템플릿**

```markdown
## What
- 무엇을 바꿨는가

## Why
- 왜 바꿨는가 (배경/문제)

## How to test
- 검증 방법 / 재현 절차

## Related
- Closes #이슈번호
```

> PR 제목 = squash 후 main 커밋 메시지 → PR 제목도 Conventional Commits 형식 준수.
> PR 본문도 길고 상세하게 써도 됨.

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
- **Stack**: Python 3.11+ (FastAPI backend) + **React** (frontend) / ultralytics, deep-sort-realtime, opencv-python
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
- **현재 Phase / URL / 미결 항목**: [docs/STATUS.md](docs/STATUS.md)
- **Docker 첫 실행 가이드**: [docs/first-run.md](docs/first-run.md)
- **Python 환경 셋업**: [README.md](README.md)
- **Cross-platform 코드 룰**: README "Cross-platform notes" (인라인) + [docs/cross-platform.md](docs/cross-platform.md) (deep dive)
- **Python packaging primer** (`pip install -e`, src layout): [docs/python-packaging.md](docs/python-packaging.md)
- **Architecture / ADRs / 설계 제안**: [docs/architecture.md](docs/architecture.md), [docs/adr/](docs/adr/), [docs/proposals/](docs/proposals/)
- **AI 톤 제거 룰** (한국어 외부 공개 문서 작성 시): [docs/00_humanize_rules.md](docs/00_humanize_rules.md)

## 의도적으로 적지 않은 것
다음은 **팀 합의 전이라 미정**:
- 그 외 개인 스타일 영역

결정 완료 (위 섹션 참고):
- ~~Commit message 포맷~~ → Conventional Commits, scope 선택사항
- ~~Branch 명명 패턴~~ → `type/brief-description`
- ~~PR merge 전략~~ → Squash and Merge
- ~~리뷰 승인 수~~ → 1명 이상

→ 미결 사항은 본인(Jun) 또는 팀이 정하기 전엔 임의로 강제하지 말 것.
