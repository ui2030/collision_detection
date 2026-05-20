"""
File: services/inference/risk.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TTC(Time-to-Collision) + 거리 기반 충돌 위험 계산 모듈.
트랙 쌍 → CollisionAlert (또는 None) 생성까지 책임진다.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PR #62 (Predictor 인터페이스) + #63 (IMM 본체) 로 *예측* 능력은 갖추었으나,
*위험 평가* (예측 좌표 → 충돌 위험도) 단계가 비어 있었다 (server.py:468 의
alerts=[] hardcode). 이 모듈이 그 빈 자리를 채운다.

설계 출처:
- docs/learning/22-ttc-risk-scoring.md §3~8
  - §3  1D TTC (학습용)
  - §4  2D TTC (이차방정식)
  - §5  ttc_to_risk
  - §6  proximity_risk
  - §7  combined_risk
  - §8  collision_radius 계산

이번 PR 범위 (baseline)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- TTC 1D/2D + Risk Score + 통합 위험 + collision_radius — doc 22 그대로.
- evaluate_pair() — 두 트랙 → CollisionAlert | None (alert_threshold 이상일 때만).
- prediction_confidence 는 baseline 으로 None (후속 PR 에서 IMM covariance 활용).

설계 메모 — 트랙 쌍 선택 정책
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
*어떤 쌍을 검사하나* 는 서버 정책 (server.py) 의 책임. 이 모듈은 두 트랙이
들어오면 무조건 평가만 한다. 미션 게이트 (docs/proposals/10) 상 forklift 가
위험 주체이므로 server.py 는 forklift 가 한 쪽 이상 포함된 쌍만 호출하지만,
*평가 자체* 는 클래스 무관.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- docs/learning/22-ttc-risk-scoring.md   ← 알고리즘 출처 (필독)
- services/inference/server.py            ← evaluate_pair 호출처
- services/inference/schemas.py           ← CollisionAlert, Track, PredictedPoint
- services/inference/extrapolation.py     ← predicted_path 와 짝 (이건 위치, 여긴 위험)
"""

from __future__ import annotations

import math

from schemas import BBox, CollisionAlert, PredictedPoint, Track

# ── 튜닝 가능한 임계값들 ────────────────────────────────────────────────────
# 모두 *baseline* — 후속 PR 4 (evaluator) 의 실측 데이터로 조정 예정.

# TTC (초) 임계값. doc 22 §5.
TTC_CRITICAL_SEC = 2.0  # 미만 → risk 1.0 (즉시 위험)
TTC_WARNING_SEC = 5.0  # 미만 → risk 0.6~1.0 선형 보간

# 거리 (픽셀) 임계값. doc 22 §6.
PROX_DANGER_PX = 100.0  # 미만 → risk 1.0
PROX_WARNING_PX = 300.0  # 미만 → risk 0~1 선형 보간

# 기본 collision_radius — bbox 정보가 없거나 너무 작을 때의 fallback (doc 22 §8).
DEFAULT_COLLISION_RADIUS_PX = 80.0

# 이 값 미만의 risk 는 alert 발생 안 시킴 — frontend/backend 메시지 폭주 방지.
# 0.3 은 doc 22 의 RISK_THRESHOLDS["주의"] 시작점과 일치.
ALERT_THRESHOLD = 0.3


# ════════════════════════════════════════════════════════════════════════════
# 1D TTC — 학습/검증용. 실 서비스는 ttc_2d 사용.
# ════════════════════════════════════════════════════════════════════════════
def ttc_1d(pos1: float, pos2: float, vel1: float, vel2: float) -> float | None:
    """같은 축 위의 두 객체 TTC (프레임). 충돌 없으면 None.

    원리: 상대속도와 상대위치가 반대 부호일 때만 접근 중.
    """
    rel_vel = vel2 - vel1
    rel_pos = pos2 - pos1
    if rel_vel * rel_pos >= 0:
        return None  # 멀어지거나 같은 방향
    return abs(rel_pos / rel_vel)


# ════════════════════════════════════════════════════════════════════════════
# 2D TTC — 실 서비스 사용. 이차방정식. doc 22 §4.
# ════════════════════════════════════════════════════════════════════════════
def ttc_2d(
    cx1: float,
    cy1: float,
    vx1: float,
    vy1: float,
    cx2: float,
    cy2: float,
    vx2: float,
    vy2: float,
    collision_radius: float = DEFAULT_COLLISION_RADIUS_PX,
) -> float | None:
    """2D TTC (프레임 단위). 충돌 궤적이 없으면 None.

    이차방정식 풀이:
        |p(t)|² = r²  →  at² + bt + c = 0
        a = |v|², b = 2·p·v, c = |p|² - r²
    """
    dx = cx2 - cx1
    dy = cy2 - cy1
    dvx = vx2 - vx1
    dvy = vy2 - vy1

    dist = math.hypot(dx, dy)
    if dist <= collision_radius:
        # 이미 충돌 반경 내 — 즉시 위험.
        return 0.0

    a = dvx * dvx + dvy * dvy
    b = 2.0 * (dx * dvx + dy * dvy)
    c = dx * dx + dy * dy - collision_radius * collision_radius

    # 상대속도가 거의 0 — 정지 상태. TTC 정의 불가 (거리 risk 로 보완).
    if a < 1e-6:
        return None

    discriminant = b * b - 4.0 * a * c
    if discriminant < 0:
        # 허근 — 궤적이 충돌 반경에 도달 안 함 (스쳐 지나감).
        return None

    sqrt_d = math.sqrt(discriminant)
    t1 = (-b - sqrt_d) / (2.0 * a)  # 진입 시점
    t2 = (-b + sqrt_d) / (2.0 * a)  # 이탈 시점

    positives = [t for t in (t1, t2) if t > 0]
    if not positives:
        # 과거에 교차했거나 이미 지남.
        return None

    return min(positives)


# ════════════════════════════════════════════════════════════════════════════
# Risk Score — TTC / 거리 → 0~1.
# ════════════════════════════════════════════════════════════════════════════
def ttc_to_risk(
    ttc_seconds: float | None,
    ttc_critical: float = TTC_CRITICAL_SEC,
    ttc_warning: float = TTC_WARNING_SEC,
) -> float:
    """TTC(초) → 0~1 위험도. doc 22 §5.

    None / 음수 → 0.0 (충돌 없음)
    < critical → 1.0 (즉시 위험)
    critical ~ warning → 0.6 ~ 1.0 선형
    > warning → 0.0
    """
    if ttc_seconds is None or ttc_seconds < 0:
        return 0.0
    if ttc_seconds < ttc_critical:
        return 1.0
    if ttc_seconds < ttc_warning:
        ratio = (ttc_warning - ttc_seconds) / (ttc_warning - ttc_critical)
        return round(0.6 + 0.4 * ratio, 4)
    return 0.0


def proximity_risk(
    dist_px: float,
    danger_dist: float = PROX_DANGER_PX,
    warning_dist: float = PROX_WARNING_PX,
) -> float:
    """두 객체 중심 거리(px) → 0~1 위험도. doc 22 §6.

    TTC 의 한계 (상대속도 0 → None) 를 보완.
    """
    if dist_px < danger_dist:
        return 1.0
    if dist_px < warning_dist:
        return round((warning_dist - dist_px) / (warning_dist - danger_dist), 4)
    return 0.0


def combined_risk(
    cx1: float,
    cy1: float,
    vx1: float,
    vy1: float,
    cx2: float,
    cy2: float,
    vx2: float,
    vy2: float,
    fps: float = 30.0,
    collision_radius: float = DEFAULT_COLLISION_RADIUS_PX,
) -> tuple[float, float | None]:
    """TTC risk + 거리 risk 통합 (max). doc 22 §7.

    반환: (risk, ttc_seconds) — ttc 가 None 이면 거리만으로 판단.
    """
    dist = math.hypot(cx2 - cx1, cy2 - cy1)
    ttc_frames = ttc_2d(cx1, cy1, vx1, vy1, cx2, cy2, vx2, vy2, collision_radius)
    ttc_sec = ttc_frames / fps if ttc_frames is not None else None

    r_ttc = ttc_to_risk(ttc_sec)
    r_prox = proximity_risk(dist)

    # 어느 하나라도 위험하면 전체 위험.
    return round(max(r_ttc, r_prox), 4), ttc_sec


# ════════════════════════════════════════════════════════════════════════════
# collision_radius — bbox 반지름 합. doc 22 §8.
# ════════════════════════════════════════════════════════════════════════════
def get_collision_radius(bbox1: BBox, bbox2: BBox) -> float:
    """두 bbox 의 대각선 반지름 합 — 두 중심이 이 거리 이하면 bbox 가 겹침.

    bbox 가 비정상적으로 작거나 0 일 때를 위해 fallback (DEFAULT) 보장.
    """

    def radius(b: BBox) -> float:
        return math.hypot(b.width, b.height) / 2.0

    r = radius(bbox1) + radius(bbox2)
    return r if r >= DEFAULT_COLLISION_RADIUS_PX else DEFAULT_COLLISION_RADIUS_PX


# ════════════════════════════════════════════════════════════════════════════
# 트랙 쌍 → CollisionAlert | None — 서버에서 직접 부르는 진입점.
# ════════════════════════════════════════════════════════════════════════════
def _bbox_center(b: BBox) -> tuple[float, float]:
    return b.x + b.width / 2.0, b.y + b.height / 2.0


def _alert_reason(ttc_sec: float | None, risk: float) -> str:
    """alert 가 *왜* 발생했는지 한 단어로 설명 — 운영자 디버깅용.

    'imminent'  : TTC 가 critical 미만 (즉각 충돌 임박)
    'approach'  : TTC 가 critical~warning (접근 중)
    'proximity' : TTC None 인데 거리 risk 가 위험 (정지 상태로 가깝게 붙어 있음)
    """
    if ttc_sec is not None and ttc_sec < TTC_CRITICAL_SEC:
        return "imminent"
    if ttc_sec is not None and ttc_sec < TTC_WARNING_SEC:
        return "approach"
    return "proximity"


def _predicted_collision_point(
    cx1: float,
    cy1: float,
    vx1: float,
    vy1: float,
    cx2: float,
    cy2: float,
    vx2: float,
    vy2: float,
    ttc_frames: float | None,
) -> PredictedPoint:
    """충돌 예상 지점 — TTC 시점의 두 객체 중점.

    TTC 가 None (정지 상태로 가까운 케이스) 이면 현재 중점, frame_offset=1.
    """
    if ttc_frames is None or ttc_frames <= 0:
        return PredictedPoint(
            x=round((cx1 + cx2) / 2.0, 1),
            y=round((cy1 + cy2) / 2.0, 1),
            frame_offset=1,
        )
    p1x = cx1 + vx1 * ttc_frames
    p1y = cy1 + vy1 * ttc_frames
    p2x = cx2 + vx2 * ttc_frames
    p2y = cy2 + vy2 * ttc_frames
    return PredictedPoint(
        x=round((p1x + p2x) / 2.0, 1),
        y=round((p1y + p2y) / 2.0, 1),
        frame_offset=max(1, int(round(ttc_frames))),
    )


def evaluate_pair(
    track1: Track,
    track2: Track,
    fps: float = 30.0,
    alert_threshold: float = ALERT_THRESHOLD,
) -> CollisionAlert | None:
    """두 트랙 → CollisionAlert (위험할 때만) 또는 None.

    호출자 (server.py) 가 어떤 쌍을 검사할지 정책 결정 후 이 함수에 위임.
    direction 이 None 인 트랙 (첫 등장) 은 vx/vy = 0 으로 취급 (정지로 간주).
    """
    cx1, cy1 = _bbox_center(track1.bbox)
    cx2, cy2 = _bbox_center(track2.bbox)

    # direction None 트랙은 정지로 간주 — 거리 risk 만 작동.
    vx1, vy1 = (track1.direction.vx, track1.direction.vy) if track1.direction else (0.0, 0.0)
    vx2, vy2 = (track2.direction.vx, track2.direction.vy) if track2.direction else (0.0, 0.0)

    radius = get_collision_radius(track1.bbox, track2.bbox)
    dist = math.hypot(cx2 - cx1, cy2 - cy1)

    ttc_frames = ttc_2d(cx1, cy1, vx1, vy1, cx2, cy2, vx2, vy2, collision_radius=radius)
    ttc_sec = ttc_frames / fps if ttc_frames is not None else None

    r_ttc = ttc_to_risk(ttc_sec)
    r_prox = proximity_risk(dist)
    risk = round(max(r_ttc, r_prox), 4)

    if risk < alert_threshold:
        return None

    return CollisionAlert(
        track_ids=(track1.track_id, track2.track_id),
        risk=risk,
        reason=_alert_reason(ttc_sec, risk),
        ttc_seconds=round(ttc_sec, 2) if ttc_sec is not None else None,
        predicted_point=_predicted_collision_point(
            cx1,
            cy1,
            vx1,
            vy1,
            cx2,
            cy2,
            vx2,
            vy2,
            ttc_frames,
        ),
        prediction_confidence=None,  # baseline; PR 4 에서 IMM covariance 로 채움.
        distance_px=round(dist, 1),
    )
