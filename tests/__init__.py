"""
File: tests/__init__.py

이 (거의 빈) 파일은 Python 이 `tests/` 를 패키지(package) 로 인식하게 만드는 마커이다.

왜 빈 파일인가:
    Python 3.3+ 부터는 namespace package 가 도입돼서 __init__.py 없이도 디렉토리를
    패키지로 다룰 수 있다. 그래도 명시적으로 두는 이유:
    - pytest / mypy / ruff 같은 도구가 더 안정적으로 인식.
    - tests 폴더 안에서의 상대 import 가능 (예: from .helpers import ...).
    - "이 폴더는 의도된 패키지" 라는 시그널.

내용을 추가할 때:
    공통 fixture / helper 함수를 정의하려면 tests/conftest.py 사용 권장
    (pytest 가 자동으로 찾음). 이 __init__.py 자체는 비워두는 게 컨벤션.
"""
