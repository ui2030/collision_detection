"""
File: services/inference/tests/test_risk.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
risk.py 의 TTC + 가중합 점수 + evaluate_pair 단독 검증.

검증 전략
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 손계산 검증: docs/learning/22 §3 의 TTC 예시 (pos=100/400, vel=10/-15 → TTC=12),
              docs/proposals/12 §1 표 (t=2→100, t=3→60, ...), §5 예시 A/B.
- 경계값: TTC critical/safe 경계, 거리 R 경계, 방향 직각/평행.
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

import pytest  # noqa: E402
from risk import (  # noqa: E402
    ALERT_THRESHOLD,
    DEFAULT_COLLISION_RADIUS_PX,
    PROX_DANGER_RATIO,
    _combined_risk,
    dir_score,
    dist_score,
    effective_collision_radius,
    evaluate_pair,
    ttc_1d,
    ttc_2d,
    ttc_score,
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
    """이미 충돌 반경 내 → 즉시 위험 (0.0)."""
    t = ttc_2d(100, 100, 0, 0, 130, 100, 0, 0, collision_radius=50)
    assert t == 0.0


def test_ttc_2d_zero_relative_velocity_returns_none() -> None:
    """상대속도 0 — 정지 또는 평행 → TTC 정의 불가."""
    assert ttc_2d(100, 100, 5, 0, 500, 100, 5, 0, collision_radius=20) is None


def test_ttc_2d_grazing_miss_returns_none() -> None:
    """y 축 차이가 충분히 커서 충돌 반경 못 들어옴 (스쳐 지나감)."""
    # A x=200 y=100, B x=800 y=500. 마주 봐도 y 차이 400 > r=50.
    t = ttc_2d(200, 100, 10, 0, 800, 500, -10, 0, collision_radius=50)
    assert t is None


# ════════════════════════════════════════════════════════════════════════════
# ttc_score — 제안 §1 의 (10/3)t² − (170/3)t + 200 *그대로*.
# 세 점 (2,100) / (3,60) / (5,0) 을 지나는 *특정* 2차식. 손계산 검증.
# ════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize(
    ("ttc_sec", "expected"),
    [
        # 끝점 + 임계 분기.
        (None, 0.0),
        (-1.0, 0.0),  # 음수 → 0.
        (0.0, 100.0),  # t ≤ critical=2 → 100.
        (1.0, 100.0),
        (2.0, 100.0),  # 끝점 1.
        # 2 < t < 5 — 제안 §1 표 그대로.
        (2.5, 79.1667),  # (10/3)·6.25 − (170/3)·2.5 + 200
        (3.0, 60.0),  # 제안 §1 표의 *중심 검증* — 일반화 식과 갈리는 지점.
        (3.5, 42.5),
        (4.0, 26.6667),  # 제안 §1 표.
        (4.5, 12.5),
        # 끝점 2 + safe 분기.
        (5.0, 0.0),
        (10.0, 0.0),
    ],
)
def test_ttc_score_table(ttc_sec: float | None, expected: float) -> None:
    assert ttc_score(ttc_sec) == pytest.approx(expected, abs=1e-3)


def test_ttc_score_system_delay_subtracts_from_ttc() -> None:
    """system_delay 만큼 TTC 가 *짧아진 셈* 으로 보정 — 제안 §1-1."""
    # TTC_raw=3, delay=1 → 보정 t=2 → 100.
    assert ttc_score(3.0, system_delay_sec=1.0) == pytest.approx(100.0)
    # TTC_raw=4, delay=1 → 보정 t=3 → 60.
    assert ttc_score(4.0, system_delay_sec=1.0) == pytest.approx(60.0)
    # 보정 결과가 음수 → max(0,...) 로 0 처리 → t=0 ≤ critical → 100.
    assert ttc_score(0.5, system_delay_sec=1.0) == pytest.approx(100.0)


# ════════════════════════════════════════════════════════════════════════════
# dist_score — 100·(1 − min(d/R, 1))² (제안 §2)
# ════════════════════════════════════════════════════════════════════════════
def test_dist_score_table() -> None:
    """제안 §2 표 — d=0 → 100, d=R/2 → 25, d≥R → 0."""
    # 두 동일 bbox (80x80) → effective_collision_radius = sqrt(80²+80²) ≈ 113.14.
    # SAFE_DISTANCE_SCALE=2 → R ≈ 226.27.
    b = BBox(x=0, y=0, width=80, height=80)
    radius = effective_collision_radius(b, b)
    R = radius * 2.0  # SAFE_DISTANCE_SCALE 기본값.

    assert dist_score(0.0, b, b) == pytest.approx(100.0)
    assert dist_score(R / 2.0, b, b) == pytest.approx(25.0, abs=1e-3)
    assert dist_score(R, b, b) == pytest.approx(0.0)
    assert dist_score(R * 2.0, b, b) == pytest.approx(0.0)  # 클리핑.


# ════════════════════════════════════════════════════════════════════════════
# dir_score — cosine 기반 접근 강도 (제안 §3)
# ════════════════════════════════════════════════════════════════════════════
def test_dir_score_head_on_approach_full_score() -> None:
    """정면 마주 보고 접근 (반대 속도 벡터) → 100 점 근처."""
    # A at (0,0) v=(+10,0), B at (100,0) v=(-10,0). r=(+100,0), v_rel=(-20,0).
    # r·v_rel = -2000, ‖r‖=100, ‖v_rel‖=20 → cos=-1 → 100.
    assert dir_score(0, 0, 10, 0, 100, 0, -10, 0) == pytest.approx(100.0)


def test_dir_score_same_direction_chase_returns_zero() -> None:
    """같은 방향 동일 속도 (멀어지지도 가까워지지도 않음) → 0."""
    # v_rel = 0 → ‖v_rel‖ = 0 → 정지 케이스로 분기 → 0.
    assert dir_score(0, 0, 10, 0, 100, 0, 10, 0) == 0.0


def test_dir_score_perpendicular_pass_near_zero() -> None:
    """수직 통과 (직각) — 내적 0 → S_dir ≈ 0."""
    # A at (0,0) 정지, B at (100,0) v=(0,+10). r=(+100,0), v_rel=(0,+10). 내적=0.
    assert dir_score(0, 0, 0, 0, 100, 0, 0, 10) == 0.0


def test_dir_score_receding_returns_zero() -> None:
    """서로 멀어지는 중 → max(0, ...) 으로 0."""
    # A at (0,0) v=(-10,0), B at (100,0) v=(+10,0). v_rel=(+20,0), r=(+100,0).
    # r·v = +2000 → cos=+1 → -cos=-1 → max(0,-1)=0.
    assert dir_score(0, 0, -10, 0, 100, 0, 10, 0) == 0.0


def test_dir_score_zero_norm_returns_zero() -> None:
    """위치 중복 (‖r‖=0) 또는 속도 0 (‖v‖=0) → 분기 안전."""
    # 같은 위치.
    assert dir_score(0, 0, 10, 0, 0, 0, -10, 0) == 0.0
    # 둘 다 정지.
    assert dir_score(0, 0, 0, 0, 100, 0, 0, 0) == 0.0


# ════════════════════════════════════════════════════════════════════════════
# _combined_risk — 가중합 + clip + /100 변환 (제안 §5 예시 A/B)
# ════════════════════════════════════════════════════════════════════════════
def test_combined_risk_proposal_example_a() -> None:
    """제안 §5 예시 A: S_TTC=60, S_dist=50, S_dir=80
    → 0.60·60 + 0.25·50 + 0.15·80 = 36 + 12.5 + 12 = 60.5 → /100 = 0.605.
    """
    assert _combined_risk(60.0, 50.0, 80.0) == pytest.approx(0.605)


def test_combined_risk_proposal_example_b() -> None:
    """제안 §5 예시 B: S_TTC=0, S_dist=100, S_dir=100
    → 0 + 25 + 15 = 40 → /100 = 0.40 (TTC 안전이어도 가까이 접근하면 주의).
    """
    assert _combined_risk(0.0, 100.0, 100.0) == pytest.approx(0.40)


def test_combined_risk_clips_to_unit_range() -> None:
    """모든 점수 100 → 100 → /100 = 1.0. 가중치 합이 1.0 이므로 자연 상한."""
    assert _combined_risk(100.0, 100.0, 100.0) == pytest.approx(1.0)
    assert _combined_risk(0.0, 0.0, 0.0) == 0.0


# ════════════════════════════════════════════════════════════════════════════
# effective_collision_radius — 객체 크기 비례 + fallback.
# ════════════════════════════════════════════════════════════════════════════
def test_effective_collision_radius_uses_object_size_for_normal_bboxes() -> None:
    """일반 크기 객체 — 평균 객체 크기 × PROX_DANGER_RATIO."""
    # forklift bbox 200x160 → 대각선 ≈ 256.1.
    # person bbox 60x150 → 대각선 ≈ 161.6.
    # 평균 ≈ 208.85. × 1.0 = 208.85.
    forklift = BBox(x=0, y=0, width=200, height=160)
    person = BBox(x=0, y=0, width=60, height=150)
    r = effective_collision_radius(forklift, person)
    assert r == pytest.approx(208.85, abs=0.5)
    assert r > DEFAULT_COLLISION_RADIUS_PX  # fallback 발동 안 함.
    assert PROX_DANGER_RATIO == 1.0  # 기본 ratio sanity.


def test_effective_collision_radius_falls_back_when_bbox_too_small() -> None:
    """매우 작은 bbox — DEFAULT_COLLISION_RADIUS_PX 로 fallback (= 50)."""
    tiny = BBox(x=0, y=0, width=1, height=1)
    r = effective_collision_radius(tiny, tiny)
    assert r == DEFAULT_COLLISION_RADIUS_PX


# ════════════════════════════════════════════════════════════════════════════
# evaluate_pair — 두 트랙 → CollisionAlert | None (가중합 통합).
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
    """forklift 두 대 정면 접근 — alert 발생 + reason=imminent + risk 0~1 범위."""
    # cx 차이 200, vx 차이 30 → 약 6.67 frame ≈ 0.22초 TTC → < critical(2초) → imminent.
    t1 = _make_track(1, 400, 500, vx=15, vy=0, cls="forklift")
    t2 = _make_track(2, 600, 500, vx=-15, vy=0, cls="forklift")
    alert = evaluate_pair(t1, t2, fps=FPS)
    assert alert is not None
    assert alert.reason == "imminent"
    assert 0.0 <= alert.risk <= 1.0
    assert alert.ttc_seconds is not None
    assert alert.ttc_seconds < 2.0  # critical 미만.
    assert alert.distance_px == pytest.approx(200.0, abs=1.0)
    assert alert.predicted_point is not None


def test_evaluate_pair_track_classes_preserves_order_forklift_person() -> None:
    """track_classes 가 track_ids 와 같은 순서로 노출 (frontend 라벨용)."""
    t1 = _make_track(1, 400, 500, vx=15, vy=0, cls="forklift")
    t2 = _make_track(2, 600, 500, vx=-15, vy=0, cls="person", w=60, h=150)
    alert = evaluate_pair(t1, t2, fps=FPS)
    assert alert is not None
    assert alert.track_ids == (1, 2)
    assert alert.track_classes == ("forklift", "person")


def test_evaluate_pair_far_apart_returns_none() -> None:
    """충분히 멀고 평행 이동 → 모든 점수 0 → alert 없음."""
    t1 = _make_track(1, 100, 100, vx=5, vy=0)
    t2 = _make_track(2, 2000, 2000, vx=5, vy=0)
    assert evaluate_pair(t1, t2, fps=FPS) is None


def test_evaluate_pair_proximity_when_stationary_and_close() -> None:
    """정지 + 가까움 — collision_radius 안에 들어 ttc=0 → imminent."""
    # 두 bbox 80x80, 40x80 → effective_collision_radius ≈ 113. 거리 40 < radius → ttc=0.
    t1 = _make_track(1, 500, 500, vx=0, vy=0, cls="forklift", w=80, h=80)
    t2 = _make_track(2, 540, 500, vx=0, vy=0, cls="person", w=40, h=80)
    alert = evaluate_pair(t1, t2, fps=FPS)
    assert alert is not None
    assert alert.reason == "imminent"
    assert alert.predicted_point is not None


def test_evaluate_pair_direction_none_treated_as_stationary() -> None:
    """direction=None 트랙 (첫 등장) 은 정지 처리."""
    t1 = _make_track(1, 500, 500, vx=None, vy=None, cls="forklift", w=80, h=80)
    t2 = _make_track(2, 540, 500, vx=None, vy=None, cls="person", w=40, h=80)
    alert = evaluate_pair(t1, t2, fps=FPS)
    # 충돌 반경 안 → alert 발생.
    assert alert is not None


def test_evaluate_pair_below_threshold_returns_none() -> None:
    """ALERT_THRESHOLD 미만의 risk 는 alert 안 발생."""
    # 멀어서 거리 점수 0, 평행 이동이라 TTC None + 방향 점수 0 → risk 0 < threshold.
    t1 = _make_track(1, 100, 100, vx=10, vy=0)
    t2 = _make_track(2, 100, 1500, vx=10, vy=0)
    assert evaluate_pair(t1, t2, fps=FPS) is None
    assert ALERT_THRESHOLD > 0  # 임계값 0 보다 큼 확인 (구성 sanity)


def test_evaluate_pair_risk_always_in_unit_range() -> None:
    """가중합 결과가 항상 [0, 1] 범위 — CollisionAlert.risk schema (Field ge=0,le=1) 보장."""
    # 모든 점수 최대 시 가중치 합 = 1.0 이라 자연 상한 1.0.
    t1 = _make_track(1, 400, 500, vx=15, vy=0, cls="forklift")
    t2 = _make_track(2, 600, 500, vx=-15, vy=0, cls="forklift")
    alert = evaluate_pair(t1, t2, fps=FPS)
    assert alert is not None
    assert 0.0 <= alert.risk <= 1.0
