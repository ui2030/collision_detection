"""
File: services/inference/tests/test_risk.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
risk.py 의 TTC + Risk Score + evaluate_pair 단독 검증.

검증 전략
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 손계산 검증: doc 22 §3 의 예시 (pos=100/400, vel=10/-15 → TTC=12) 등.
- 경계값: TTC critical/warning 경계, 거리 danger/warning 경계.
- 엣지: 정지 상태 (a≈0), 멀어지는 궤적, 이미 충돌 반경 내, direction None.
- 통합: evaluate_pair 가 alert_threshold 미만일 때 None 반환 (메시지 폭주 방지).

import 경로 메모
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
nonlinear/tests 패턴과 동일 — services/inference/ 를 sys.path 에 추가.
risk.py 자체가 'from schemas import ...' 로 root-level import 하므로
같은 디렉토리가 sys.path 에 있어야 함.
"""

from __future__ import annotations

import sys
from pathlib import Path

_INFERENCE_DIR = Path(__file__).resolve().parents[1]
if str(_INFERENCE_DIR) not in sys.path:
    sys.path.insert(0, str(_INFERENCE_DIR))

import math  # noqa: E402

import pytest  # noqa: E402
from risk import (  # noqa: E402
    ALERT_THRESHOLD,
    DEFAULT_COLLISION_RADIUS_PX,
    combined_risk,
    evaluate_pair,
    get_collision_radius,
    proximity_risk,
    ttc_1d,
    ttc_2d,
    ttc_to_risk,
)
from schemas import BBox, Direction, Track  # noqa: E402

# 합리적 기본 fps — TTC frame ↔ second 환산용.
FPS = 30.0


# ════════════════════════════════════════════════════════════════════════════
# ttc_1d — doc 22 §3 의 예시 그대로 + 엣지.
# ════════════════════════════════════════════════════════════════════════════
def test_ttc_1d_matches_doc22_example() -> None:
    """A(pos=100, vel=+10) ↔ B(pos=400, vel=-15) → TTC=12 frames (doc 22 §3)."""
    assert ttc_1d(100, 400, 10, -15) == pytest.approx(12.0)


def test_ttc_1d_receding_returns_none() -> None:
    """서로 멀어지는 케이스 → None."""
    # A 가 왼쪽, B 가 오른쪽인데 둘 다 바깥으로 가속.
    assert ttc_1d(100, 400, -5, +5) is None


def test_ttc_1d_same_direction_returns_none() -> None:
    """같은 방향, 같은 속도 → 평행 → None."""
    assert ttc_1d(100, 400, 10, 10) is None


# ════════════════════════════════════════════════════════════════════════════
# ttc_2d — 이차방정식.
# ════════════════════════════════════════════════════════════════════════════
def test_ttc_2d_head_on_collision() -> None:
    """정면 충돌 — 두 객체가 마주 보고 접근, x 축만 사용."""
    # A: (200, 300), v=(+12, 0). B: (800, 300), v=(-15, 0). r=60.
    # 상대속도 |dvx| = 27, 거리 600, r=60 → 충돌까지 ≈ (600-60)/27 = 20 frames.
    t = ttc_2d(200, 300, 12, 0, 800, 300, -15, 0, collision_radius=60)
    assert t is not None
    assert t == pytest.approx(20.0, abs=0.5)


def test_ttc_2d_already_within_radius_returns_zero() -> None:
    """이미 충돌 반경 내 — 즉시 위험."""
    assert ttc_2d(100, 100, 0, 0, 110, 110, 0, 0, collision_radius=50) == 0.0


def test_ttc_2d_zero_relative_velocity_returns_none() -> None:
    """둘 다 정지 — 상대속도 0 → None (거리 risk 로 보완)."""
    assert ttc_2d(100, 100, 0, 0, 500, 500, 0, 0) is None


def test_ttc_2d_grazing_miss_returns_none() -> None:
    """스쳐 지나감 (충돌 반경 절대 못 닿음) → 허근 → None."""
    # A 가 원점에서 +x 방향, B 가 (0, 1000) 에서 +x 방향 → 평행 이동.
    assert ttc_2d(0, 0, 10, 0, 0, 1000, 10, 0, collision_radius=50) is None


# ════════════════════════════════════════════════════════════════════════════
# ttc_to_risk — 경계값.
# ════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize(
    "ttc_sec,expected",
    [
        (None, 0.0),  # TTC 없음
        (-1.0, 0.0),  # 음수 → 안전
        (1.5, 1.0),  # < critical(2.0) → 1.0
        (
            2.0,
            1.0,
        ),  # critical 경계 — 1.0 (분기 if ttc < critical 이라 critical 값 자체는 다음 분기 시작점)
        (3.5, 0.8),  # 2~5 사이 — 0.6 + 0.4 * (5-3.5)/(5-2) = 0.6 + 0.2 = 0.8
        (5.0, 0.0),  # warning 경계 — 정확히 5.0 이면 두 분기 다 false → 0.0
        (6.0, 0.0),  # > warning → 0.0
    ],
)
def test_ttc_to_risk_boundaries(ttc_sec: float | None, expected: float) -> None:
    assert ttc_to_risk(ttc_sec) == pytest.approx(expected)


# ════════════════════════════════════════════════════════════════════════════
# proximity_risk — 거리 경계.
# ════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize(
    "dist,expected",
    [
        (50.0, 1.0),  # danger 미만
        (200.0, 0.5),  # 중간 — (300-200)/(300-100) = 0.5
        (300.0, 0.0),  # warning 경계 — 분기 if dist < warning 이라 정확히 300 은 false → 0.0
        (500.0, 0.0),  # warning 초과
    ],
)
def test_proximity_risk_boundaries(dist: float, expected: float) -> None:
    assert proximity_risk(dist) == pytest.approx(expected)


# ════════════════════════════════════════════════════════════════════════════
# combined_risk — TTC + 거리 max.
# ════════════════════════════════════════════════════════════════════════════
def test_combined_risk_uses_max_of_ttc_and_proximity() -> None:
    """가까운 정지 상태 — TTC None 이지만 거리 risk 로 1.0.

    dist 가 default collision_radius(80) 보다는 커야 함 — 안 그러면 ttc=0.0 (이미 충돌 안).
    dist=90 (radius 80 초과, danger 100 미만) 이라 prox=1.0.
    """
    risk, ttc = combined_risk(100, 100, 0, 0, 190, 100, 0, 0, fps=FPS)
    assert ttc is None
    assert risk == pytest.approx(1.0)


# ════════════════════════════════════════════════════════════════════════════
# get_collision_radius — bbox 반지름 합 + fallback.
# ════════════════════════════════════════════════════════════════════════════
def test_get_collision_radius_uses_bbox_diagonal_sum() -> None:
    """사람(70x150) + forklift(200x160) → 반지름 합 ≈ 82 + 128 = 210."""
    person = BBox(x=0, y=0, width=70, height=150)
    forklift = BBox(x=0, y=0, width=200, height=160)
    r = get_collision_radius(person, forklift)
    expected = math.hypot(70, 150) / 2 + math.hypot(200, 160) / 2
    assert r == pytest.approx(expected)


def test_get_collision_radius_falls_back_when_bbox_too_small() -> None:
    """비정상적으로 작은 bbox → DEFAULT 보장."""
    tiny = BBox(x=0, y=0, width=1, height=1)
    r = get_collision_radius(tiny, tiny)
    assert r == DEFAULT_COLLISION_RADIUS_PX


# ════════════════════════════════════════════════════════════════════════════
# evaluate_pair — 두 트랙 → CollisionAlert | None.
# ════════════════════════════════════════════════════════════════════════════
def _make_track(
    tid: int,
    cx: float,
    cy: float,
    vx: float | None = None,
    vy: float | None = None,
    cls: str = "forklift",
    w: float = 200.0,
    h: float = 160.0,
) -> Track:
    """테스트용 Track factory — bbox 중심이 (cx, cy) 가 되도록 좌상단 좌표 환산."""
    return Track(
        track_id=tid,
        class_name=cls,
        bbox=BBox(x=cx - w / 2, y=cy - h / 2, width=w, height=h),
        direction=Direction(vx=vx, vy=vy) if vx is not None and vy is not None else None,
        confidence=0.9,
    )


def test_evaluate_pair_imminent_head_on() -> None:
    """forklift 두 대 정면 접근 — alert 발생 + reason=imminent + 모든 필드 채움."""
    # 두 forklift 가 600 px 떨어져 매 프레임 27px 씩 좁히는 중 → TTC ≈ 20 frames = 0.67 sec → critical 이라 risk=1.0.
    t1 = _make_track(1, 200, 300, vx=12, vy=0)
    t2 = _make_track(2, 800, 300, vx=-15, vy=0)
    alert = evaluate_pair(t1, t2, fps=FPS)
    assert alert is not None
    assert alert.track_ids == (1, 2)
    assert alert.risk == pytest.approx(1.0)
    assert alert.reason == "imminent"
    assert alert.ttc_seconds is not None and alert.ttc_seconds < 2.0
    assert alert.predicted_point is not None
    assert alert.distance_px == pytest.approx(600.0)
    assert alert.prediction_confidence is None  # baseline


def test_evaluate_pair_far_apart_returns_none() -> None:
    """충분히 떨어진 트랙 + 멀어지는 궤적 → None (메시지 폭주 방지)."""
    t1 = _make_track(1, 100, 100, vx=-5, vy=-5)
    t2 = _make_track(2, 1500, 1500, vx=+5, vy=+5)
    assert evaluate_pair(t1, t2, fps=FPS) is None


def test_evaluate_pair_proximity_when_stationary_and_close() -> None:
    """정지 상태로 가까이 있음 — TTC None 이지만 거리 risk 로 alert.

    bbox 작게 (radius ≈ 101) + dist 200 → 충돌 반경 밖이라 ttc=None,
    proximity_risk(200)=0.5 ≥ threshold 0.3 → reason='proximity'.
    큰 bbox 로 하면 dist 가 radius 안이라 ttc=0.0 → 'imminent' 으로 분류됨.
    """
    t1 = _make_track(1, 500, 500, vx=0, vy=0, cls="forklift", w=80, h=80)
    t2 = _make_track(2, 700, 500, vx=0, vy=0, cls="person", w=40, h=80)
    alert = evaluate_pair(t1, t2, fps=FPS)
    assert alert is not None
    assert alert.reason == "proximity"
    assert alert.ttc_seconds is None
    assert alert.predicted_point is not None
    assert alert.predicted_point.frame_offset == 1


def test_evaluate_pair_direction_none_treated_as_stationary() -> None:
    """direction=None 트랙 (첫 등장) 은 정지 처리 — 거리 risk 만 작동.

    바로 위 테스트와 같은 위치 + bbox 사용 — direction 만 None 으로.
    """
    t1 = _make_track(1, 500, 500, vx=None, vy=None, cls="forklift", w=80, h=80)
    t2 = _make_track(2, 700, 500, vx=None, vy=None, cls="person", w=40, h=80)
    alert = evaluate_pair(t1, t2, fps=FPS)
    # 가까우니까 거리 risk 로 alert.
    assert alert is not None
    assert alert.ttc_seconds is None


def test_evaluate_pair_below_threshold_returns_none() -> None:
    """ALERT_THRESHOLD 미만의 risk 는 alert 안 발생."""
    # 멀어서 거리 risk 0, 또 평행 이동이라 TTC None → final risk 0 < threshold.
    t1 = _make_track(1, 100, 100, vx=10, vy=0)
    t2 = _make_track(2, 100, 1500, vx=10, vy=0)
    assert evaluate_pair(t1, t2, fps=FPS) is None
    assert ALERT_THRESHOLD > 0  # 임계값 0 보다 큼 확인 (구성 sanity)
