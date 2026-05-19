"""
File: services/inference/nonlinear/tests/test_linear.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LinearPredictor wrap 동작 검증. 이 wrap 의 핵심 invariant:
"기존 compute_predicted_path 와 결과가 완전 동일" — commit 1 의 안전성 보장.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
commit 1 은 동작 변경 0 의 refactor. 만약 wrap 결과가 직접 호출과 다르면
PREDICTOR=linear (기본) 에서도 silent regression — 운영 트래픽에 영향.
이 테스트가 그 invariant 를 매 PR 마다 보장.

import 경로 메모
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
services/inference/ 는 자체 pyproject.toml 이 없고 컨테이너에서는 /app/ 으로
복사돼 동작한다 (Dockerfile). 로컬 pytest 실행 시 services/inference/ 가
sys.path 에 없으므로 테스트 진입부에서 직접 추가 — conftest.py 분리는 5 파일
한도 때문에 다음 단계에서 정리.

실행:
    PYTHONPATH=services/inference pytest services/inference/nonlinear/tests/

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/linear_predictor.py ← SUT (System Under Test)
- services/inference/nonlinear/__init__.py         ← make_predictor factory
- services/inference/extrapolation.py              ← 비교 기준이 되는 원 함수
"""

from __future__ import annotations

import sys
from pathlib import Path

# services/inference/ 를 sys.path 에 추가 — extrapolation.py / schemas.py 가 top-level import 라.
_INFERENCE_DIR = Path(__file__).resolve().parents[2]
if str(_INFERENCE_DIR) not in sys.path:
    sys.path.insert(0, str(_INFERENCE_DIR))

import pytest  # noqa: E402 — sys.path 조작 직후 import 필요
from extrapolation import MIN_SPEED_PER_FRAME, compute_predicted_path  # noqa: E402
from nonlinear import LinearPredictor, Predictor, make_predictor  # noqa: E402


def test_linear_wrap_matches_direct_call() -> None:
    """Wrap 호출 결과가 직접 compute_predicted_path 호출과 정확히 동일.

    동작 변경 0 invariant 의 가장 직접적인 검증.
    """
    direct = compute_predicted_path(cx=100.0, cy=200.0, vx=2.0, vy=1.0, fps=30)
    via_wrap = LinearPredictor().predict(track_id=1, cx=100.0, cy=200.0, vx=2.0, vy=1.0, fps=30)
    assert via_wrap == direct


def test_linear_below_min_speed_returns_empty() -> None:
    """v_mag < MIN_SPEED_PER_FRAME → 빈 리스트 (정지 트랙 임계값 보존).

    임계값 자체는 extrapolation.py 에 정의. wrap 이 이 분기까지 우회하면 안 됨.
    """
    # MIN_SPEED_PER_FRAME 미만 (0.1, 0.1) → speed ≈ 0.14 < 1.0
    assert MIN_SPEED_PER_FRAME > 0.2  # sanity: 테스트 입력이 임계값 아래여야 의미 있음
    result = LinearPredictor().predict(track_id=42, cx=100.0, cy=200.0, vx=0.1, vy=0.1, fps=30)
    assert result == []


def test_linear_custom_horizon() -> None:
    """seconds 인자로 horizon 변경 가능 — IMM 도입 시 호출자가 dense 한 horizon 명시 가능."""
    result = LinearPredictor().predict(
        track_id=1,
        cx=0.0,
        cy=0.0,
        vx=10.0,
        vy=0.0,
        fps=30,
        seconds=(0.5, 1.0, 2.0),
    )
    assert len(result) == 3
    # 0.5s * 30fps = 15 frames, vx=10 px/frame → 150
    assert result[0].frame_offset == 15
    assert result[0].x == pytest.approx(150.0)
    assert result[1].frame_offset == 30
    assert result[1].x == pytest.approx(300.0)
    assert result[2].frame_offset == 60
    assert result[2].x == pytest.approx(600.0)


def test_linear_ignores_track_id() -> None:
    """LinearPredictor 는 stateless — 동일 입력이면 track_id 가 달라도 같은 결과."""
    p = LinearPredictor()
    a = p.predict(track_id=1, cx=10.0, cy=20.0, vx=3.0, vy=4.0, fps=30)
    b = p.predict(track_id=999, cx=10.0, cy=20.0, vx=3.0, vy=4.0, fps=30)
    assert a == b


def test_make_predictor_linear_returns_linear_predictor() -> None:
    """factory 가 'linear' 이름으로 LinearPredictor 인스턴스 반환."""
    p = make_predictor("linear")
    assert isinstance(p, LinearPredictor)
    # Protocol 구조적 만족 — runtime isinstance 가 아니라 정적 mypy 가 확인.
    # 여기선 메서드 호출이 가능한지만 smoke check.
    _: Predictor = p
    assert _.predict(track_id=1, cx=0.0, cy=0.0, vx=5.0, vy=0.0, fps=30) is not None


def test_make_predictor_case_insensitive() -> None:
    """factory 가 'LINEAR', ' Linear ' 같은 입력도 받아준다 (환경변수 손가락 실수 흡수)."""
    assert isinstance(make_predictor("LINEAR"), LinearPredictor)
    assert isinstance(make_predictor("  linear  "), LinearPredictor)


def test_make_predictor_unknown_raises() -> None:
    """미지원 이름은 ValueError — 환경변수 오타 silent fallback 방지.

    'imm' 도 commit 2 전에는 ValueError (의도된 동작). 그 시점에 이 테스트도 함께 갱신.
    """
    with pytest.raises(ValueError, match="Unknown predictor"):
        make_predictor("nope")
    with pytest.raises(ValueError, match="Unknown predictor"):
        make_predictor("imm")  # commit 2 추가 후엔 이 줄 제거 + IMM test 추가
