# 인수인계서 — collision_detection

> 마지막 업데이트: 2026-04-29
> 목적: 세션 종료 후 이어서 작업할 때 한눈에 상태/할 일 파악

---

## 현재 상태

| 항목 | 상태 |
|---|---|
| 프로젝트 스캐폴드 (`setup_project.py` 생성) | ✅ 완료 |
| venv 생성 (Python 3.13) | ✅ 완료 |
| 의존성 설치 (`pip install -e ".[dev]"`) | ✅ 완료 (기본 deps만) |
| pre-commit 훅 설치 | ✅ 완료 |
| CLI 동작 확인 (`collision_detection --help`) | ✅ 완료 |
| git init + 첫 커밋 (`4d9a379 chore: initial scaffold`) | ✅ 완료 |
| GitHub 원격 저장소 연결 + push | ⏳ TODO |
| ML/CV 의존성 활성화 (torch, ultralytics 등) | ⏳ TODO |
| 팀원 온보딩 (README 셋업 절차 추가) | ⏳ TODO |
| 실제 collision detection 코드 작성 | ⏳ TODO |

---

## 환경 정보

- **위치**: `/Users/jun/GitStudy/collision_detection`
- **Python**: 3.13 (`.venv/bin/python`)
- **pip**: 26.1
- **패키징**: `pyproject.toml` — `requires-python = ">=3.11"`
- **`.python-version` 파일**: `3.11` (pyenv용 — 실제 venv는 3.13으로 만들었음)

---

## 작업 재개 절차 (다음 세션 시작 시)

```bash
cd /Users/jun/GitStudy/collision_detection
conda deactivate                # analyzer 떠있으면 빠져나오기
source .venv/bin/activate       # venv 활성화
collision_detection --help      # 동작 확인
```

✅ 정상이면 프롬프트에 `(.venv)`만 보임. `(analyzer)` 같이 떠있으면 `conda deactivate` 한 번 더.

---

## 다음 할 일 (우선순위 순)

### 1. ML/CV 의존성 활성화

`pyproject.toml`의 [13-25줄](pyproject.toml#L13-L25) 주석 풀기:

```toml
dependencies = [
    "loguru>=0.7",
    "pydantic-settings>=2.0",
    "typer>=0.12",
    # 아래 주석 풀 것 ↓
    "torch>=2.2",
    "ultralytics>=8.2",
    "opencv-python>=4.9",
    "deep-sort-realtime>=1.3",
    "numpy>=1.26",
    "pandas>=2.2",
    "streamlit>=1.32",
]
```

> 한 번에 다 풀지 말고 **실제로 쓸 것부터** 하나씩 활성화하는 게 안전. torch부터 시작 추천.

수정 후:
```bash
pip install -e ".[dev]"
```

### 2. GitHub 원격 저장소 연결

```bash
# GitHub에 빈 레포 만든 다음
git remote add origin <repo-URL>
git branch -M main
git push -u origin main
```

### 3. README에 팀원 온보딩 절차 추가

현재 `README.md`는 거의 비어있음. 다음 내용 추가 필요:

- 요구사항: **Python 3.11+ 필수**
- 셋업 절차 (clone → venv → activate → install)
- **PyTorch OS별 설치 명령어** (윈도우 팀원 위해 중요)
  - Mac: `pip install -e ".[dev]"`만으로 충분 (MPS 자동)
  - Windows + NVIDIA: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121`
  - CPU only: `--index-url https://download.pytorch.org/whl/cpu`
- pre-commit install
- CLI 사용법

### 4. 실제 코드 작업

- `src/collision_detection/cli.py` — CLI 진입점 (현재 `info`, `hello` 더미)
- YOLO + DeepSORT + risk scoring + Streamlit UI 본격 구현

---

## Cross-platform 체크리스트 (윈도우 팀원 대비)

이미 setup_project.py가 처리해둔 것:
- ✅ `.gitattributes` — LF 정규화 + 윈도우 스크립트 예외
- ✅ `pyproject.toml` `requires-python = ">=3.11"`

코드 작성하며 신경쓸 것:
- ⚠️ 경로는 항상 `pathlib.Path` — `"data/raw/file.csv"` 같이 슬래시 하드코딩 금지
- ⚠️ PyTorch는 OS/GPU별로 설치 명령어 다름 (위 README 참고)
- ⚠️ 줄바꿈은 LF 통일 (pre-commit `mixed-line-ending` 훅이 자동 처리)

---

## 자주 쓰는 명령어

```bash
# venv 관리
source .venv/bin/activate                   # 작업 시작
deactivate                                  # 작업 끝
which python                                # 경로 확인 (.venv 안인지)

# 의존성
pip install -e ".[dev]"                     # 의존성 (재)설치
pip list                                    # 깔린 거 확인
pip install --upgrade pip                   # pip 자체 업그레이드

# CLI
collision_detection --help
collision_detection hello
collision_detection info

# 코드 품질 (pre-commit이 자동 실행하지만 수동 가능)
ruff check src/
ruff format src/
black src/
mypy src/
pytest

# pre-commit
pre-commit run --all-files                  # 전체 파일 수동 검사
pre-commit autoupdate                       # 훅 버전 업데이트

# git
git status
git log --oneline
```

---

## 트러블슈팅 이력 (다시 만나지 않게)

### 🐛 ResolutionTooDeep 에러
- **증상**: `pip install -e ".[dev]"` 중 `ResolutionTooDeep: 2000000`
- **원인**: setup_project.py를 conda `analyzer` env(Python 3.10)에서 돌려서 venv도 3.10으로 만들어짐. 근데 `pyproject.toml`은 `>=3.11` 요구 → pip 리졸버 무한 루프
- **해결**: `.venv` 삭제 → `python3.13 -m venv .venv`로 재생성
- **예방**: setup_project.py 실행 전 반드시 `conda deactivate`. 또는 `python3.11+ setup_project.py ...`로 명시 호출

### 🐛 pip 23.0.1 (너무 오래됨)
- **증상**: 새 venv인데 pip이 옛날 버전
- **원인**: 시스템에 깔린 ensurepip이 옛날 거
- **해결**: venv 만든 직후 무조건 `pip install --upgrade pip`

### 🐛 conda + venv 동시 활성화
- **증상**: 프롬프트에 `(.venv) (analyzer)` 둘 다 표시
- **원인**: conda env 활성화된 상태에서 venv 또 활성화
- **해결**: venv 활성화 전 `conda deactivate` 먼저
- **근본 해결**: `~/.zshrc`에서 conda auto-activate 줄 주석 처리

### ⚠️ pre-commit 첫 실행 느림
- **증상**: `pre-commit install` 후 첫 커밋이 몇 분 걸림
- **원인**: 각 훅마다 독립된 환경 만들고 의존성 설치 (정상)
- **참고**: 두 번째부터는 캐시 재사용 → 1초 안에 끝남

### ⚠️ pip 캐시 deserialization 경고
- **증상**: `WARNING: Cache entry deserialization failed, entry ignored`
- **원인**: pip 업그레이드 후 옛 캐시 포맷 못 읽음
- **해결**: 무시. 새 캐시 쌓이면 자동 사라짐.

---

## 참고 자료

- 📓 작업 일지 (블로그용): `/Users/jun/GitStudy/blog/project-setup-journey.md`
- 🛠 스캐폴드 도구: `/Users/jun/GitStudy/setup_project.py`
- 📁 프로젝트 루트: `/Users/jun/GitStudy/collision_detection`

---

## 팀 정보 (참고)

- 팀 구성: Mac(본인) + Windows 팀원들
- 프로젝트 성격: 실제 CV 팀 프로젝트 (YOLO + DeepSORT + risk scoring + Streamlit UI)
- 핵심 제약: **cross-platform 동작 필수** — 한쪽에서만 돌아가는 코드 금지
