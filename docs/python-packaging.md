# Python 패키징 정리 (`pip install -e`, src layout, egg-info)

> 본인 코드가 어떻게 "패키지" 가 되어 어디서든 `import collision_detection` 가능해지는지 정리.
> 데일리 작업엔 몰라도 되지만, 셋업 시 의문 생기면 여기 참고.

---

## 1. `pip install -e .` 의 의미

3가지 형태로 비교하면 명확합니다.

| 명령어 | 의미 |
|---|---|
| `pip install numpy` | PyPI(인터넷)에서 numpy 다운로드 후 설치 |
| `pip install .` | **현재 폴더의 패키지** 를 site-packages 에 복사해서 설치 |
| `pip install -e .` | 현재 폴더 패키지를 **"포인터"** 로 등록 (= **editable mode**) |

`-e` 는 **editable** 의 약자.

### 차이점 핵심

**일반 설치 (`pip install .`)**:
```
src/collision_detection/cli.py
       │
       │ (복사)
       ▼
.venv/lib/python3.11/site-packages/collision_detection/cli.py  ← 복사본
```
→ 본인 코드 고쳐도 site-packages 의 복사본은 그대로 → 다시 `pip install .` 해야 반영.

**editable (`pip install -e .`)**:
```
src/collision_detection/cli.py    ← 본인 코드 (단 1개)
       ▲
       │ (포인터: "여기 봐")
       │
.venv/lib/python3.11/site-packages/...  ← 링크/포인터만
```
→ 본인 코드 고치면 **즉시 반영** (재설치 X). 개발 시 필수.

### `[dev]` 그룹 표기의 의미

`pyproject.toml` 의 `[project.optional-dependencies]` 섹션을 보면:

```toml
[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "ruff>=0.4",
    "black>=24.3",
    "mypy>=1.9",
    "pre-commit>=3.7",
]
```

`pip install -e ".[dev]"` 는:
- 이 프로젝트(`.`)를 editable 로 설치 +
- `[dev]` 그룹의 추가 패키지(pytest, ruff, ...)도 같이 설치

운영 환경에선 `pip install -e .` 만 (테스트/린트 도구 제외), 개발 환경에선 `[dev]` 까지.

> 그룹 종류 전체 (`inference` / `app` / `dev`) 와 *누가 어떤 그룹을 쓰나* 는 [README §3. 내 역할에 맞는 의존성 그룹 확인](../README.md#3-내-역할에-맞는-의존성-그룹-확인) 가 단일 출처. 여기서는 `[dev]` 표기의 *메커니즘* 만 설명.

---

## 2. src layout — `src/collision_detection/` 중첩 구조의 이유

본인 프로젝트는 **PyPA(Python Packaging Authority) 가 권장하는 "src layout"** 입니다.

```
collision_detection/
├── pyproject.toml            ← 패키지 정의 ("이 폴더는 이름이 X 인 패키지다")
├── src/                      ← 소스 코드 루트
│   └── collision_detection/  ← 실제 패키지 (import 이름)
│       ├── __init__.py       ← "이 폴더는 Python 패키지다" 선언
│       ├── cli.py            ← 본인이 작성한 모듈
│       └── config.py
├── tests/
└── ...
```

### 두 폴더의 역할 분리

- **`src/`**: 빌드/배포 도구가 보는 "소스 루트". 코드만 들어있는 영역
- **`src/collision_detection/`**: 실제 import 이름. `import collision_detection` 하면 이 폴더를 가리킴
- **`pyproject.toml`** 의 다음 줄이 이걸 알려줌:
  ```toml
  [tool.setuptools.packages.find]
  where = ["src"]
  ```

### src layout vs flat layout 비교

flat layout (다른 방식):
```
collision_detection/
├── pyproject.toml
├── collision_detection/   ← src 없이 바로
│   └── __init__.py
└── tests/
```

### src layout 권장 근거

1. **테스트 시 실수 방지**
   - flat layout 은 `python` 실행 위치가 프로젝트 루트면 **설치 안 한 상태로도 import 가능** (개발자도 모르게).
   - src layout 은 무조건 `pip install -e .` 해야 import 가능 → "내가 만든 패키지가 진짜 잘 설치되나?" 강제로 검증.

2. **스크립트 vs 패키지 혼동 방지**
   - 루트에 `setup.py`, `tools/`, `scripts/` 같은 보조 파일이 있어도 패키지 일부 아님이 명확.

3. **PyPA 공식 권장** — 새 프로젝트 만들 땐 거의 표준.

---

## 3. `src/collision_detection.egg-info/` 의 역할

`pip install -e ".[dev]"` 실행했을 때 **pip 이 자동으로 만든 패키지 메타데이터 폴더**.

### 내부 파일

| 파일 | 역할 |
|---|---|
| `PKG-INFO` | 패키지 이름/버전/설명 (`pyproject.toml` 에서 추출) |
| `SOURCES.txt` | 패키지에 포함된 파일 목록 |
| `dependency_links.txt` | 의존성 외부 링크 |
| `entry_points.txt` | `collision_detection` CLI 명령어 등록 정보 |
| `requires.txt` | 의존성 목록 |
| `top_level.txt` | 최상위 모듈 이름 |

### pip 의 동작 단계

**단계 1**: pyproject.toml 읽기

```toml
[project]
name = "collision_detection"
version = "0.1.0"
dependencies = ["loguru>=0.7", ...]

[project.scripts]
collision_detection = "collision_detection.cli:app"
```

**단계 2**: 메타데이터 추출 → `.egg-info/` 에 저장

위 정보들을 pip 이 정리해서 `.egg-info/` 안에 텍스트 파일들로 박아둠.

**단계 3**: site-packages 에 "포인터" 등록

`.venv/lib/python3.11/site-packages/` 에:
- 본인 코드 위치를 가리키는 링크 파일 (`.pth` 또는 `.egg-link`)
- `.egg-info` 의 메타데이터를 참조

### 결과

이제 `import collision_detection` 하면 Python 이:
1. site-packages 의 링크를 봄
2. → `src/collision_detection/` 으로 점프
3. → 본인 코드 그대로 import

또 `collision_detection --help` 명령어도:
- `entry_points.txt` 의 `collision_detection = "collision_detection.cli:app"` 정보로 등록됨
- 터미널에서 그냥 `collision_detection` 치면 `cli.py` 의 `app` 함수가 실행됨

### 주의사항

| 항목 | 답 |
|---|---|
| git 에 커밋되나? | ❌ 안 됨 — `.gitignore` 의 `*.egg-info/` 에 이미 포함 |
| 직접 편집해도 되나? | 절대 ❌ — 다음 install 때 덮어써짐 |
| 삭제해도 되나? | OK — 필요시 `pip install -e .` 다시 돌리면 재생성 |
| VS Code 에서 숨기려면? | `.vscode/settings.json` 에 다음 추가: `"files.exclude": { "**/*.egg-info": true }` |

---

## 한 줄 요약

| 항목 | 의미 |
|---|---|
| `pip install -e ".[dev]"` | "이 폴더 코드를 패키지로 등록 + 수정 즉시 반영 + 개발 도구도 같이 설치" |
| `src/` 구조 | PyPA 권장 표준. 테스트 안전성 + 패키지/스크립트 분리 |
| `.egg-info/` | pip 이 메타데이터 저장하는 자동 생성 폴더. 무시하면 됨 |

**핵심**: `pip install -e ".[dev]"` 한 줄로 → "이 프로젝트 = 설치된 패키지" 가 되어 어디서든 `import collision_detection` 가능 + 코드 수정해도 즉시 반영.

---

## 추가 자료

- [PyPA Packaging Guide](https://packaging.python.org/) — 공식 문서
- [src layout vs flat layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)
- [PEP 660](https://peps.python.org/pep-0660/) — editable install 의 새 표준 (pip 21.3+)
