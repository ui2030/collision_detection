"""
File: tests/test_smoke.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"smoke test" — 패키지가 import 되고 기본 설정이 로드되는지 확인하는 최소 테스트.
연기(smoke) 만 안 나면 OK 라는 의미. 본격 단위 테스트는 별도 파일에서.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- pyproject.toml 설정 / pip install -e 셋업 / __init__.py 의 import 가 망가지면
  여기서 즉시 fail → 다른 정교한 테스트 돌리기 전에 환경 문제 빨리 파악.
- CI 의 첫 테스트 — 빠르게 (1초 미만) 통과하면 환경이 정상이라는 시그널.
- 새로운 팀원이 셋업 후 'pytest' 실행 → 이 두 테스트만 통과하면 환경 OK 확인.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- pytest 가 자동 발견 (testpaths = ["tests"] in pyproject.toml).
- CI: GitHub Actions / Jenkins 가 매 PR 마다 실행.
- pre-commit 훅에서는 실행 안 함 (테스트는 더 무거우니 CI 에서만).

어떤 상황 (When — 실패하면 의심해야 할 것)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
test_version 실패:
    - pip install -e ".[dev]" 안 했을 가능성 (collision_detection 패키지 import 실패)
    - src/collision_detection/__init__.py 에서 __version__ 정의 빠짐

test_settings_loads 실패:
    - .env 파일 / 환경변수 문제 (pydantic-settings 가 못 읽음)
    - src/collision_detection/config.py 의 Settings 클래스 변경으로 필드 missing

사용법 (How)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    pytest                        # 모든 테스트 실행 (이 파일 포함)
    pytest tests/test_smoke.py    # 이 파일만 실행
    pytest tests/test_smoke.py::test_version   # 이 함수 하나만
    make test                     # pyproject.toml 설정 적용 (coverage 포함)

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- src/collision_detection/__init__.py ← __version__ 정의
- src/collision_detection/config.py   ← Settings (settings 싱글톤 정의)
- pyproject.toml                       ← [tool.pytest.ini_options] 설정
"""

from collision_detection import __version__
from collision_detection.config import settings


def test_version() -> None:
    """패키지의 __version__ 이 비어있지 않은지 확인.

    실패 의미: src/collision_detection/__init__.py 에서 __version__ 누락 또는
              pip install -e 가 제대로 안 되어 패키지 import 자체가 실패.
    """
    assert __version__


def test_settings_loads() -> None:
    """Settings 싱글톤이 환경 / .env 에서 정상적으로 로드됐는지 확인.

    project_name, log_level 두 필드를 샘플로 체크 — 둘 다 default 값이 있어서
    .env 가 없어도 Pydantic 이 채워야 정상.

    실패 의미: pydantic-settings 의 Settings 클래스 변경으로 필드 이름이
              바뀌었거나, 환경변수 검증에 fail.
    """
    assert settings.project_name
    assert settings.log_level
