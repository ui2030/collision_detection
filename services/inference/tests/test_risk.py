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
    PROX_DANGER_RATIO,
    PROX_WARNING_RATIO,
    effective_collision_radius,
    evaluate_pair,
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
# proximity_risk — 객체 크기 대비 비율로 정규화 (dist_px / 평균 크기).
# ════════════════════════════════════════════════════════════════════════════
# 100x100 두 bbox → avg_size = hypot(100, 100) ≈ 141.42 px.
# PROX_DANGER_RATIO=1 → 1배 = 141.42, PROX_WARNING_RATIO=3 → 3배 = 424.26.
_TEST_BBOX = BBox(x=0, y=0, width=100, height=100)
_AVG_SIZE = math.hypot(100, 100)  # ≈ 141.42


@pytest.mark.parametrize(
    "dist,expected",
    [
        # size_ratio = dist / 141.42.
        (50.0, 1.0),  # ratio≈0.35 < 1 → 1.0
        (_AVG_SIZE, 1.0),  # ratio=1.0 — danger 경계의 선형식이 1.0 반환
        (_AVG_SIZE * 2.0, 0.5),  # ratio=2.0 → (3-2)/(3-1) = 0.5
        (_AVG_SIZE * 3.0, 0.0),  # ratio=3.0 — warning 경계 (strict <) → 0.0
        (_AVG_SIZE * 5.0, 0.0),  # ratio=5 > 3 → 0.0
    ],
)
def test_proximity_risk_boundaries(dist: float, expected: float) -> None:
    assert proximity_risk(dist, _TEST_BBOX, _TEST_BBOX) == pytest.approx(expected, abs=0.01)


def test_proximity_risk_ratio_constants_are_dimensionless() -> None:
    """sanity — 비율 상수가 의미 흐려지지 않게 (danger < warning 순서 보장)."""
    assert 0 < PROX_DANGER_RATIO < PROX_WARNING_RATIO


# ════════════════════════════════════════════════════════════════════════════
# effective_collision_radius — 평균 객체 크기 × danger_ratio, fallback 보장.
# ════════════════════════════════════════════════════════════════════════════
def test_effective_collision_radius_uses_object_size_for_normal_bboxes() -> None:
    """사람(70x150) + forklift(200x160) → avg ≈ (166 + 256)/2 = 211, × 1.0 → 211."""
    person = BBox(x=0, y=0, width=70, height=150)
    forklift = BBox(x=0, y=0, width=200, height=160)
    r = effective_collision_radius(person, forklift)
    expected = (math.hypot(70, 150) + math.hypot(200, 160)) / 2 * PROX_DANGER_RATIO
    assert r == pytest.approx(expected)


def test_effective_collision_radius_falls_back_when_bbox_too_small() -> None:
    """비정상적으로 작은 bbox 두 개 — DEFAULT fallback."""
    tiny = BBox(x=0, y=0, width=1, height=1)
    r = effective_collision_radius(tiny, tiny)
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
    assert alert.track_classes == ("forklift", "forklift")
    assert alert.risk == pytest.approx(1.0)
    assert alert.reason == "imminent"
    assert alert.ttc_seconds is not None and alert.ttc_seconds < 2.0
    assert alert.predicted_point is not None
    assert alert.distance_px == pytest.approx(600.0)
    assert alert.prediction_confidence is None  # baseline


def test_evaluate_pair_track_classes_preserves_order_forklift_person() -> None:
    """track_classes 가 track_ids 와 같은 순서로 채워지는지 — frontend 카드 표시 일관성."""
    # forklift(track_id=10) ↔ person(track_id=20) — 가까이 있어 alert 발생.
    forklift = _make_track(10, 500, 500, vx=0, vy=0, cls="forklift")
    person = _make_track(20, 540, 500, vx=0, vy=0, cls="person", w=70, h=150)
    alert = evaluate_pair(forklift, person, fps=FPS)
    assert alert is not None
    # track_ids 순서대로 (forklift 먼저, person 다음) class 도 채워져야 함.
    assert alert.track_ids == (10, 20)
    assert alert.track_classes == ("forklift", "person")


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
