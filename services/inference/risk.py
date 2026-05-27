"""
File: services/inference/risk.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TTC(Time-to-Collision) + 거리 + 방향 가중합 기반 충돌 위험 계산 모듈.
트랙 쌍 → CollisionAlert (또는 None) 생성까지 책임진다.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PR #62 (Predictor 인터페이스) + #63 (IMM 본체) 로 *예측* 능력은 갖추었으나,
*위험 평가* (예측 좌표 → 충돌 위험도) 단계가 비어 있었다 (server.py:468 의
alerts=[] hardcode). PR #66 의 baseline (max 결합) 으로 그 빈 자리를 채웠고,
본 모듈은 그 baseline 을 docs/proposals/12 의 가중합 공식으로 전환한 결과이다.

설계 출처:
- docs/proposals/12-risk-score-weighted-formula.md — 본 공식의 단일 출처
  - §0  RS = 0.60·S_TTC + 0.25·S_dist + 0.15·S_dir
  - §1  TTC 점수 (세 점 (2,100)/(3,60)/(5,0) 보간 2차식)
  - §2  거리 점수 (R 정규화 + 2차식)
  - §3  방향 점수 (cosine 기반 접근 강도)
- docs/learning/22-ttc-risk-scoring.md — TTC 1D/2D 수학 (학습용)
- docs/learning/23-ttc-risk-literature-basis.md — 가중합 공식의 학술 근거 (SSM 리뷰)

왜 max 결합 (legacy) 을 폐기했나
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- legacy `ttc_to_risk` 는 critical~warning 구간 선형 0.6~1.0 보간 (floor 0.6)
  → TTC < 5 면 항상 60% 이상 → 화면이 거의 항상 빨강. 단계 표현 부족.
- legacy `proximity_risk` 는 단순 거리 ratio 선형 보간으로, 접근 *방향* 미반영.
- max 결합은 두 신호 중 *큰 쪽만* 채택 — 두 신호가 *함께 위험* 한 상황의 가중치 표현 X.
- 가중합 (60/25/15) 은 TTC 가 메인, 거리·방향이 보조 — "TTC 안전이어도 가까이
  접근 중" 같은 케이스가 부분 점수로 자연스럽게 반영 (제안 §5 예시 B).
- 시연 효과: 점수가 *점진적으로* 차오름 → DetectionOverlay 4단계 색이 단계적
  으로 변화 → 미션 ("사고 *나기 전에* 알린다") 의 예측 시스템 정체성과 정합.

설계 메모 — 트랙 쌍 선택 정책
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
*어떤 쌍을 검사하나* 는 서버 정책 (server.py) 의 책임. 이 모듈은 두 트랙이
들어오면 무조건 평가만 한다. 미션 게이트 (docs/proposals/10) 상 forklift 가
위험 주체이므로 server.py 는 forklift 가 한 쪽 이상 포함된 쌍만 호출하지만,
*평가 자체* 는 클래스 무관.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- docs/proposals/12-risk-score-weighted-formula.md   ← 공식 출처 (필독)
- docs/learning/23-ttc-risk-literature-basis.md      ← 학술 근거 (Q&A 대응용)
- docs/learning/22-ttc-risk-scoring.md               ← TTC 수학 (학습용)
- services/inference/server.py                       ← evaluate_pair 호출처
- services/inference/schemas.py                      ← CollisionAlert, Track, PredictedPoint
- services/inference/extrapolation.py                ← predicted_path 와 짝 (이건 위치, 여긴 위험)
"""

from __future__ import annotations

import math
import os

from schemas import BBox, CollisionAlert, PredictedPoint, Track

# ── 거리 정규화 임계 — *객체 평균 크기 대비 비율* (dimensionless) ────────────
#
# 왜 픽셀 단위가 아닌 비율인가
# ─────────────────────────────────────────────────────────────────────────
# 픽셀 임계값은 카메라/해상도 의존 — 카메라가 멀면 100px = 5m, 가까우면 1m.
# 같은 임계값을 모든 카메라에 적용하면 한 쪽은 둔감, 한 쪽은 과민.
#
# 정규화: dist_px / 평균_객체_크기 = "객체 평균 크기의 몇 배 거리"
#   카메라 멀면 객체도 작게 잡힘 → 같은 *비율* 거리는 카메라 무관한 의미.
#   원근법 자동 보정 효과.
#
# 자동 스케일 효과 (person/forklift 혼합 환경)
# ─────────────────────────────────────────────────────────────────────────
# 두 객체의 *평균* 을 쓰므로 큰 객체끼리는 임계 거리도 크게:
#   person + person     → 평균 ≈ 160px → 1 ratio = 160px
#   forklift + person   → 평균 ≈ 210px → 1 ratio = 210px
#   forklift + forklift → 평균 ≈ 260px → 1 ratio = 260px
# forklift 가 차지하는 공간이 사람보다 크므로 위험반경도 커야 함 — 직관과 일치.
#
# 환경변수 오버라이드 (카메라마다 다른 시야/각도 대응)
# ─────────────────────────────────────────────────────────────────────────
# baseline 값 (1.0) 은 *모든 카메라 공통 시작점* — 운영 시 카메라별 시야/각도
# 차이로 둔감/과민할 수 있어 .env 에서 카메라마다 튜닝 가능.
#   PROX_DANGER_RATIO=0.8  (예시)
# 추후 캘리브레이션 도입 시 미터 단위로 재설계 — 그때 이 환경변수는 폐지 예정.
PROX_DANGER_RATIO = float(os.getenv("PROX_DANGER_RATIO", "1.0"))  # = 1 객체 크기 = 충돌 반경

# 기본 collision_radius — bbox 정보가 없거나 너무 작을 때의 fallback.
#
# 50 px 의 근거 (튜닝 이력: 80 → 50, 2026-05-20):
#   원래 80 이었으나 forklift+person 처럼 큰 객체 + 작은 객체 조합에서도
#   합산 radius 가 fallback 보다 작아 fallback 이 자주 발동, 사실상 항상 80 임계.
#   50 으로 낮추면 *정말 작은 두 객체* (사람끼리) 일 때만 fallback 이 발동.
#   카메라 캘리브레이션 도입 시 미터 단위로 진화 예정.
DEFAULT_COLLISION_RADIUS_PX = 50.0

# 이 값 미만의 risk 는 alert 발생 안 시킴 — frontend/backend 메시지 폭주 방지.
# 0.3 은 docs/proposals/12 §4-1 의 "주의" 단계 시작점과 일치.
ALERT_THRESHOLD = 0.3


# ── 가중합 공식 상수 (docs/proposals/12) ────────────────────────────────────
# 가중치 (제안 §0 표) — 합은 반드시 1.0. 운영 중 변할 일 없어 모듈 상수로 고정.
WEIGHT_TTC = 0.60
WEIGHT_DIST = 0.25
WEIGHT_DIR = 0.15

# 제안 §1 의 TTC 분기 임계 — *공식 내부에 하드코딩된 가정* (변경 불가).
# 2 / 5 이외의 값으로 바꾸면 ttc_score 의 2차식 계수도 같이 재계산해야 함.
# 참조용 상수로 노출 (다른 모듈에서 "TTC 임계" 알고 싶을 때).
TTC_CRITICAL_SEC = 2.0
TTC_SAFE_SEC = 5.0

# 거리 정규화 R = effective_collision_radius × 이 배수 (제안 §2-2 "지게차 폭 × 2" 근사).
# 캘리브레이션 도입 시 미터 단위 상수로 교체 예정.
SAFE_DISTANCE_SCALE = 2.0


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
# 점수식 3종 (0~100 스케일) — docs/proposals/12 §1~§3
# ════════════════════════════════════════════════════════════════════════════
def _avg_object_size_px(b1: BBox, b2: BBox) -> float:
    """두 객체의 평균 *객체 크기* (px) — bbox 대각선 평균.

    카메라가 멀어 객체가 작게 보이면 이 값도 작게 잡힘. 그래서 dist_px /
    avg_size 의 비율이 카메라 무관한 의미 ("객체 크기의 몇 배 거리") 를 가진다.
    """
    return (math.hypot(b1.width, b1.height) + math.hypot(b2.width, b2.height)) / 2.0


def effective_collision_radius(b1: BBox, b2: BBox) -> float:
    """ttc_2d 의 collision_radius — "이 거리 이내로 두 중심이 들어오면 충돌".

    = 평균 객체 크기 × PROX_DANGER_RATIO (= 1 객체 크기).
    너무 작은 bbox 일 때 DEFAULT_COLLISION_RADIUS_PX 로 fallback.
    """
    r = _avg_object_size_px(b1, b2) * PROX_DANGER_RATIO
    return r if r >= DEFAULT_COLLISION_RADIUS_PX else DEFAULT_COLLISION_RADIUS_PX


def ttc_score(
    ttc_seconds: float | None,
    system_delay_sec: float = 0.0,
) -> float:
    """TTC(초) → 0~100 위험도. docs/proposals/12 §1 의 2차식 *그대로*.

    공식:
        S_TTC(t) = (10/3)·t² − (170/3)·t + 200       (2 < t < 5)
        t ≤ 2 → 100,  t ≥ 5 → 0

    세 점 (2, 100) / (3, 60) / (5, 0) 을 지나도록 결정된 *특정 2차식*.
    중간값:
        t=2.5 → 79.17,  t=3 → 60,  t=3.5 → 42.5,
        t=4   → 26.67,  t=4.5 → 12.5,  t=5 → 0

    "왜 일반화 (critical/safe 매개변수화) 하지 않나"
    ─────────────────────────────────────────────────────────────────────
    같은 두 점 (c=2, 100) / (s=5, 0) 을 지나는 2차식은 *무한히 많음*.
    임계점 c=2 / s=5 가 변할 일 없다는 결정 → 매개변수화의 값 = 0, 비용 =
    다른 곡선으로 빠질 위험 (예: 100·((s-t)/(s-c))² 의 t=3 → 44.4 가 제안
    §1 표 60 과 어긋남) > 0. dead weight 회피 위해 세 점 보간식 그대로 박음.
    임계점 상수 TTC_CRITICAL_SEC / TTC_SAFE_SEC 는 *공식 내부 가정* (변경 불가).

    시스템 지연 보정 (제안 §1-1): t = max(0, TTC_raw − system_delay).
    """
    if ttc_seconds is None or ttc_seconds < 0:
        return 0.0

    t = max(0.0, ttc_seconds - system_delay_sec)

    if t <= TTC_CRITICAL_SEC:
        return 100.0
    if t >= TTC_SAFE_SEC:
        return 0.0

    # 제안 §1 의 (10/3)t² − (170/3)t + 200 — c=2 / s=5 가정한 세 점 보간식.
    return round((10.0 / 3.0) * t * t - (170.0 / 3.0) * t + 200.0, 4)


def dist_score(
    dist_px: float,
    b1: BBox,
    b2: BBox,
    safe_distance_scale: float = SAFE_DISTANCE_SCALE,
) -> float:
    """거리(px) → 0~100 위험도. docs/proposals/12 §2.

    공식: S_dist(d) = 100 · (1 − min(d/R, 1))²
        d=0   → 100 (충돌)
        d=R/2 → 25
        d≥R   → 0

    R 결정 (캘리브레이션 전 baseline):
        R = effective_collision_radius(b1, b2) × SAFE_DISTANCE_SCALE
          = "평균 객체 크기" × 스케일 (기본 2.0)
        제안 §2-2 의 "지게차 폭 × 2" 와 동일 정신 — 객체 크기 정규화로 카메라 무관.

    2차식이라 충돌 지점 부근에서 점수가 *가파르게* 올라간다 — alert 우선순위
    가 자연스럽게 잡힘.
    """
    radius = effective_collision_radius(b1, b2)
    R = radius * safe_distance_scale
    if R <= 0:
        return 0.0

    x = min(dist_px / R, 1.0)  # 1 로 클리핑 — d > R 이면 점수 0
    one_minus_x = 1.0 - x
    return round(100.0 * one_minus_x * one_minus_x, 4)


def dir_score(
    cx1: float,
    cy1: float,
    vx1: float,
    vy1: float,
    cx2: float,
    cy2: float,
    vx2: float,
    vy2: float,
) -> float:
    """방향(접근 중인지) → 0~100 위험도. docs/proposals/12 §3.

    상대 위치 r = p2 − p1, 상대 속도 v = v2 − v1 일 때
        S_dir = 100 · max(0, − (r · v) / (‖r‖ · ‖v‖))

    해석:
        r·v < 0 (반대 방향) → 두 객체가 *가까워지는 중* → S_dir 양수
        r·v > 0 (같은 방향) → 멀어지는 중 → max(0, ...) 로 0 처리
        직각 (수직 통과)   → 내적 ≈ 0 → S_dir ≈ 0

    정지/평행 케이스 (‖r‖ 또는 ‖v‖ = 0) → 0 반환 (제안 §3 마지막 단락).

    TTC 와의 차이: TTC 는 "충돌 반경 안에 들어오는 시점" 만 잡고 *접근 속도의 강도*
    는 못 잡는다. 같은 TTC=3 초여도 천천히 접근 vs 빠르게 접근의 *체감 위험* 이
    다른데, dir 점수가 그 차이를 보조 신호로 더해줌.
    """
    rx = cx2 - cx1
    ry = cy2 - cy1
    vx = vx2 - vx1
    vy = vy2 - vy1

    r_norm = math.hypot(rx, ry)
    v_norm = math.hypot(vx, vy)
    if r_norm < 1e-6 or v_norm < 1e-6:
        # 정지 상태 또는 위치 중복 — 방향 정의 불가, 안전 측 0.
        return 0.0

    dot = rx * vx + ry * vy
    cos_theta = dot / (r_norm * v_norm)  # -1 ~ +1
    # − cos_theta 가 양수일 때만 접근 — max(0, ...) 로 멀어지는 케이스는 0.
    approach = max(0.0, -cos_theta)
    return round(100.0 * approach, 4)


def _combined_risk(
    s_ttc: float,
    s_dist: float,
    s_dir: float,
) -> float:
    """가중합 후 [0,100] 클리핑 → /100 으로 [0,1] 변환 (CollisionAlert schema 호환).

    제안 §0 식: RS = clip(0.60·S_TTC + 0.25·S_dist + 0.15·S_dir, 0, 100)

    /100 변환 이유: CollisionAlert.risk 가 Field(ge=0, le=1), hysteresis (ADR
    0003) / DB throttle / frontend 가 이미 0~1 전제 — 제안 §4-2 환산 표 (ON=0.6,
    OFF=0.3) 그대로 호환.
    """
    rs_100 = WEIGHT_TTC * s_ttc + WEIGHT_DIST * s_dist + WEIGHT_DIR * s_dir
    rs_100 = max(0.0, min(100.0, rs_100))
    return round(rs_100 / 100.0, 4)


# ════════════════════════════════════════════════════════════════════════════
# 트랙 쌍 → CollisionAlert | None — 서버에서 직접 부르는 진입점.
# ════════════════════════════════════════════════════════════════════════════
def _bbox_center(b: BBox) -> tuple[float, float]:
    return b.x + b.width / 2.0, b.y + b.height / 2.0


def _alert_reason(ttc_sec: float | None) -> str:
    """alert 가 *왜* 발생했는지 한 단어로 설명 — 운영자 디버깅용.

    'imminent'  : TTC 가 critical 미만 (즉각 충돌 임박)
    'approach'  : TTC 가 critical~safe (접근 중)
    'proximity' : TTC None 인데 거리/방향 점수가 위험 (정지 상태로 가깝게 붙어 있음)
    """
    if ttc_sec is not None and ttc_sec < TTC_CRITICAL_SEC:
        return "imminent"
    if ttc_sec is not None and ttc_sec < TTC_SAFE_SEC:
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

    위험 점수 = docs/proposals/12 의 가중합 공식
        RS = 0.60·S_TTC + 0.25·S_dist + 0.15·S_dir   (각 점수 0~100)
        → /100 으로 0~1 스케일 변환 (CollisionAlert.risk schema 호환).
    """
    cx1, cy1 = _bbox_center(track1.bbox)
    cx2, cy2 = _bbox_center(track2.bbox)

    # direction None 트랙은 정지로 간주 — 거리/방향 점수만 작동.
    vx1, vy1 = (track1.direction.vx, track1.direction.vy) if track1.direction else (0.0, 0.0)
    vx2, vy2 = (track2.direction.vx, track2.direction.vy) if track2.direction else (0.0, 0.0)

    # ── 거리 측정 ───────────────────────────────────────────────────────
    # 두 객체 bbox 중심간 직선 거리 (px). 두 용도:
    #   1) CollisionAlert.distance_px 출력 — frontend / DB 가 그대로 활용 (raw 값)
    #   2) dist_score(dist, b1, b2) 입력 — R 정규화 후 2차식 점수
    dist = math.hypot(cx2 - cx1, cy2 - cy1)

    # ── 충돌 임계 거리 (ttc_2d 용) ─────────────────────────────────────
    # "이 거리 이내로 두 중심이 들어오면 충돌" 임계 = 평균 객체 크기 × PROX_DANGER_RATIO.
    radius = effective_collision_radius(track1.bbox, track2.bbox)

    ttc_frames = ttc_2d(cx1, cy1, vx1, vy1, cx2, cy2, vx2, vy2, collision_radius=radius)
    ttc_sec = ttc_frames / fps if ttc_frames is not None else None

    # ── 세 점수 → 가중합 → 0~1 ──────────────────────────────────────────
    s_ttc = ttc_score(ttc_sec)
    s_dist = dist_score(dist, track1.bbox, track2.bbox)
    s_dir = dir_score(cx1, cy1, vx1, vy1, cx2, cy2, vx2, vy2)
    risk = _combined_risk(s_ttc, s_dist, s_dir)

    # ALERT_THRESHOLD 미만은 alert 객체 생성 안 함 — WS 메시지 폭주 방지.
    # 단, *계산 자체* 는 항상 수행 (위 흐름) — risk 0.29 같은 값도 내부 평가됨.
    if risk < alert_threshold:
        return None

    return CollisionAlert(
        track_ids=(track1.track_id, track2.track_id),
        # alert 카드의 "지게차 ↔ 사람" 표시용 — track_ids 와 같은 순서.
        track_classes=(track1.class_name, track2.class_name),
        risk=risk,
        reason=_alert_reason(ttc_sec),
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
        prediction_confidence=None,  # baseline; 후속 PR 에서 IMM covariance 로 채움.
        distance_px=round(dist, 1),
    )
