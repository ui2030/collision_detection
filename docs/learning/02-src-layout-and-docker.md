# src layout + Docker 연결 원리

> "src/ 파일을 세 컨테이너가 어떻게 공유하는가" 를 정리한 노트.
> 발표/면접에서 "왜 이렇게 구성했나" 답변용.

---

## 1. src layout 이란

```
collision_detection/
├── src/
│   └── collision_detection/   ← 패키지 (공유 라이브러리)
│       ├── __init__.py
│       ├── config.py
│       └── cli.py
├── services/
│   ├── backend/               ← 서비스 진입점 (컨테이너별 코드)
│   ├── inference/
│   └── frontend/
└── pyproject.toml
```

`src/` 안에 패키지를 두는 패턴을 **src layout** 이라고 한다 (PyPA 공식 권장 방식).

반대 패턴(flat layout)은 루트에 바로 `collision_detection/` 폴더를 두는 것.
src layout 의 장점: 로컬에서 `pip install` 없이 실행하면 import 가 실패함 → 실수로 설치 안 한 상태로 테스트하는 걸 방지.

---

## 2. pyproject.toml 의 역할

```toml
[tool.setuptools.packages.find]
where = ["src"]
```

이 한 줄이 setuptools 에게 "패키지는 src/ 안에서 찾아라" 라고 알려준다.
결과: `src/collision_detection/` → `collision_detection` 패키지로 인식.

---

## 3. `pip install -e .` 가 하는 일

Dockerfile 의 핵심 줄:

```dockerfile
COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN pip install -e ".[app]"    # 또는 .[inference]
```

`-e` (editable mode) 로 설치하면 pip 이 패키지를 복사하지 않고 **포인터 파일** 을 만든다:

```
컨테이너 내부:
/usr/local/lib/python3.11/site-packages/
  └── collision-detection.egg-link   ← "/app/src 를 보라" 는 포인터
```

→ `import collision_detection` 하면 Python 이 이 포인터를 따라 `/app/src/collision_detection/` 을 찾는다.

---

## 4. dev 환경의 bind mount 와 조합

`docker-compose.override.yml` (dev 시 자동 적용):

```yaml
volumes:
  - ./src:/app/src         # 호스트 src/ ↔ 컨테이너 /app/src/ 동기화
  - ./services/backend:/app/svc
```

연결 체인:

```
Python import
    → egg-link 포인터 → /app/src/
    → bind mount      → 호스트 ./src/
    → 로컬 파일 수정   → 컨테이너 즉시 반영
```

파일 저장 → 서버 자동 재시작 (uvicorn --reload, streamlit 자동 감지).

---

## 5. prod vs dev 차이

| | dev (override.yml 포함) | prod (docker-compose.yml 만) |
|---|---|---|
| src/ 반영 방식 | bind mount (호스트 파일 직접 참조) | COPY (이미지에 파일 복사) |
| 코드 변경 반영 | 저장 즉시 | 이미지 재빌드 필요 |
| `-e` install 의미 | 포인터 → bind mount 경로 | 포인터 → 이미지 내 /app/src/ |

---

## 6. 세 컨테이너의 deps 그룹

| 컨테이너 | Dockerfile 설치 명령 | 포함 라이브러리 |
|---|---|---|
| backend | `pip install -e ".[app]"` | fastapi, uvicorn, redis, streamlit, pandas |
| frontend | `pip install -e ".[app]"` | 동일 |
| inference | `pip install -e ".[inference]"` | torch, ultralytics, opencv, deep-sort-realtime |

세 컨테이너 모두 `src/collision_detection/` (공통 코드) 는 동일하게 사용.
서비스별 deps 만 다르다.

---

## 7. 로컬 개발 (Docker 없이) 설치 명령

```bash
# 추론 담당
pip install -e ".[dev,inference]"

# 백엔드 / 프론트 담당
pip install -e ".[dev,app]"

# 전부
pip install -e ".[dev,app,inference]"
```

`dev` 그룹 = pytest, ruff, mypy, pre-commit.

---

## 8. 면접/발표 답변 패턴

질문: **"왜 src layout 썼어요?"**
답: "패키지를 루트가 아니라 src/ 에 두면, 설치 없이 실행하면 import 가 실패해서 '로컬에서만 되는 코드' 를 사전에 막을 수 있습니다. 또 services/ 와 src/ 역할을 명확히 분리해서 공통 코드 (config, logger) 는 src/ 한 곳에서 관리하고, 세 컨테이너가 그걸 공유하는 구조입니다."

질문: **"`-e` install 이 뭔가요?"**
답: "editable install 입니다. 패키지를 site-packages 에 복사하는 게 아니라 원본 경로를 가리키는 포인터 파일만 만듭니다. Docker dev 환경에서 bind mount 와 조합하면 로컬 코드 수정이 컨테이너에 즉시 반영됩니다."
