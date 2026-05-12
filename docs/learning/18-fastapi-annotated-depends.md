# FastAPI 의존성 주입(DI) — `Annotated` vs `= Depends()` 두 가지 방식

> "왜 `session: AsyncSession = Depends(get_session)` 대신
>  `session: Annotated[AsyncSession, Depends(get_session)]` 을 쓰나?"

---

## 1. 두 가지 표현 — 동작은 같고 형태가 다르다

FastAPI 에서 DB 세션이나 인증 토큰처럼 "매 요청마다 자동으로 만들어줘야 하는 것"을
함수 인자로 받으려면 `Depends()` 를 쓴다.

### 방식 A — argument default 에 직접 (구식, 하지만 여전히 동작함)

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

@app.get("/events")
async def get_events(
    session: AsyncSession = Depends(get_session),
):
    ...
```

### 방식 B — `Annotated` 타입 힌트에 포함 (권장)

```python
from typing import Annotated
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

SessionDep = Annotated[AsyncSession, Depends(get_session)]

@app.get("/events")
async def get_events(
    session: SessionDep,  # default value 없음
):
    ...
```

FastAPI 는 두 방식을 **동일하게** 처리한다.
함수가 호출될 때 `get_session()` 을 실행하고 반환값을 `session` 에 주입한다.

---

## 2. 왜 방식 B 가 권장되는가

### 이유 1: ruff B008 lint 에러 회피

ruff 의 `B008` 규칙:
> **"Do not perform function calls in argument defaults"**

파이썬에서 argument default 는 함수가 **정의될 때 딱 한 번만** 평가된다.

```python
# 일반 함수에서 이런 패턴은 버그
def bad(items: list = []):   # ← [] 는 최초 한 번만 만들어짐 → 상태 공유됨
    items.append(1)
    return items

bad()  # [1]
bad()  # [1, 1]  ← 의도치 않은 누적!
```

ruff 는 argument default 에서의 함수 호출을 이 패턴과 유사한 잠재적 버그로 보고 경고한다.

FastAPI 는 내부적으로 `Depends()` 를 특별하게 인식해서 매 요청마다 다시 실행하기 때문에
방식 A 도 실제 버그는 없다. 하지만 ruff 입장에서는 코드를 보는 것만으로는 알 수 없다.

방식 B 는 `Depends()` 가 **타입 어노테이션 안** (= Python 이 evaluation 하지 않는 위치)에
있으므로 B008 을 트리거하지 않는다.

### 이유 2: 타입 별칭으로 재사용 가능

```python
SessionDep = Annotated[AsyncSession, Depends(get_session)]

@app.get("/events")
async def get_events(session: SessionDep, ...):
    ...

@app.get("/stats/summary")
async def get_stats_summary(session: SessionDep):
    ...
```

`SessionDep` 를 한 곳에서만 정의하면 DB 연결 방식이 바뀌어도 모든 엔드포인트가
자동으로 따라간다.

### 이유 3: FastAPI 공식 권장 방식 (v0.95+)

FastAPI 공식 문서가 2023년부터 `Annotated` 방식을 표준으로 제시하고 있다.

---

## 3. `Annotated` 란?

```python
from typing import Annotated

x: Annotated[int, "메타데이터"]
```

`Annotated[타입, 메타데이터...]` 형태.
파이썬 자체는 두 번째 이후 인자를 무시하고, 라이브러리(FastAPI, Pydantic 등)가
런타임에 읽어서 활용한다.

```
Annotated[AsyncSession, Depends(get_session)]
          ↑              ↑
          파이썬이 보는  FastAPI 가 읽어서 DI 처리
          타입 힌트
```

---

## 4. `session` 파라미터 위치가 맨 앞인 이유

방식 B 에서 `session: SessionDep` 는 파이썬 기본값(default value)이 없는 파라미터다.

파이썬 규칙: **기본값 없는 파라미터는 기본값 있는 파라미터보다 앞에** 와야 한다.

```python
# ✅ OK — session 에 default 없음 → 맨 앞에
async def get_events(
    session: SessionDep,              # default 없음
    limit: int = Query(20, ...),      # default 있음
    level: str | None = Query(None),  # default 있음
):

# ❌ SyntaxError — default 없는 session 이 뒤에
async def get_events(
    limit: int = Query(20, ...),
    session: SessionDep,              # 여기서 에러
):
```

FastAPI 는 파라미터 순서와 상관없이 어노테이션 기반으로 처리하지만,
파이썬 문법 자체가 순서를 강제한다.

---

## 5. 우리 프로젝트에서의 적용

**[`services/backend/main.py`](../../services/backend/main.py)**

```python
# 모듈 레벨에 타입 별칭 정의
SessionDep = Annotated[AsyncSession, Depends(get_session)]

# 각 엔드포인트에서 재사용
@app.get("/events")
async def get_events(session: SessionDep, ...):
    ...

@app.get("/stats/summary")
async def get_stats_summary(session: SessionDep):
    ...
```

`get_session()` 은 `db.py` 에 정의된 generator 함수:

```python
async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session  # 요청 처리 후 세션 자동 닫힘 (with 블록 종료)
```

`yield` 를 쓰는 이유: 엔드포인트 처리가 끝나면 `with` 블록이 자동으로 닫히면서
세션이 정리된다. 명시적으로 `session.close()` 를 호출하지 않아도 된다.

---

## 6. 다른 `Annotated` 활용 예시

```python
from fastapi import Header, Query
from typing import Annotated

# Query parameter 에도 적용 가능
LimitParam = Annotated[int, Query(default=20, ge=1, le=100)]

# Header 에서 토큰 읽기
TokenDep = Annotated[str | None, Header(alias="X-Auth-Token")]
```

단, `Query()` 는 ruff B008 대상에서 제외되어 있어서 argument default 에 써도 무방하다.
(ruff 의 B008 allowlist 에 포함됨)

---

## 참고

- [FastAPI 공식 문서 — Dependencies with Annotated](https://fastapi.tiangolo.com/tutorial/dependencies/)
- ruff B008 규칙: argument default 내 함수 호출 금지
- [`services/backend/db.py`](../../services/backend/db.py) — `get_session()` 정의 위치
