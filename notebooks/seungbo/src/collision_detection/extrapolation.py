"""CV(등속도) 외삽으로 forklift 진행방향 reachable zone 시각화.

매 프레임 트래커 출력(위치/속도)으로 1초/2초 후 도달 위치를 외삽.
bbox 진행방향 가장자리부터 외삽 위치까지 사다리꼴(부채꼴) 형태로 그리고,
**포함 관계**로 색 분할 (1초 안 ⊂ 2초 안).

       ┌────────────────────────────────────╲
       │       노랑 (start ~ 2초 전체)        ╲
   ┌──┐│ ┌──────────────╲                     ╲
   └──┘│ │ 빨강(start~1초) ╲                   ╲
       │ └──────────────╱                      ╱
       │                                      ╱
       └────────────────────────────────────╱
                       ↑                    ↑
                    1초 위치             2초 위치

- 큰 노랑 사다리꼴 먼저 그림 → 작은 빨강 위에 덮음
- 빨강이 항상 forklift 가까운 쪽 (1초 안), 노랑은 그 너머 (1~2초)
- 시작 폭 = 객체 측면의 1/4, 끝 폭 = 1.5배 (멀수록 펼쳐짐)
"""

import cv2
import numpy as np

# 시간(초)별 zone 색상 (BGR)
ZONE_COLORS = {
    1.0: (0, 0, 255),  # 빨강 — 1초 안 (위급)
    2.0: (0, 255, 255),  # 노랑 — 1~2초 안 (주의)
}


class TrackHistory:
    """객체별 중심 좌표 history 관리 + 평균 속도 계산.

    트래커는 (x, y)만 주고 속도는 안 줌 → 직접 계산.
    """

    def __init__(self, window=10):
        # window 10: 짧은 5보다 vx 노이즈 ↓ (bbox jitter 흡수)
        self.history = {}  # {obj_id: [(cx, cy, frame_idx), ...]}
        self.window = window

    def update(self, obj_id, cx, cy, frame_idx):
        h = self.history.setdefault(obj_id, [])
        h.append((cx, cy, frame_idx))
        if len(h) > self.window:
            h.pop(0)

    def get_velocity(self, obj_id):
        """최근 window 프레임 평균 속도 (vx, vy) px/frame. 데이터 부족 시 (0, 0)."""
        h = self.history.get(obj_id, [])
        if len(h) < 2:
            return 0.0, 0.0
        x0, y0, f0 = h[0]
        x1, y1, f1 = h[-1]
        dt = f1 - f0
        if dt == 0:
            return 0.0, 0.0
        return (x1 - x0) / dt, (y1 - y0) / dt


def draw_zones(frame, forklift_track, time_levels=(1.0, 2.0), fps=30, alpha=0.35):
    """forklift 진행방향 reachable zone을 시간 구간별 회전 직사각형으로 in-place 그림.

    각 구간은 옆에 정확히 붙어 하나의 띠처럼 연속.

    forklift_track: {'cx', 'cy', 'vx', 'vy', 'bbox_w', 'bbox_h'}
    time_levels: 외삽 시간(초). 정렬된 순서대로 연속 구간으로 분할.
    """
    vx = forklift_track["vx"]
    vy = forklift_track["vy"]
    v_mag = (vx**2 + vy**2) ** 0.5

    # 정지·저속 시 zone 의미 없음 — 건너뜀
    # 임계 1.0 px/frame: window=10 smoothing 후 미세 jitter 흡수 (2.0은 너무 강함)
    if v_mag < 1.0:
        return

    cx = forklift_track["cx"]
    cy = forklift_track["cy"]
    bbox_w = forklift_track["bbox_w"]
    bbox_h = forklift_track["bbox_h"]

    # 진행방향 단위 벡터 + 측면 수직 벡터
    ux, uy = vx / v_mag, vy / v_mag
    nx, ny = -uy, ux

    # 외삽 거리 cap — bbox 진행방향 길이의 5배 이내 (화면 밖 폭주 방지)
    forklift_length = abs(ux) * bbox_w + abs(uy) * bbox_h
    max_extrap = forklift_length * 5

    # 시작점: bbox 중심에서 진행방향으로 bbox 가장자리까지
    edge_dist = (abs(ux) * bbox_w + abs(uy) * bbox_h) / 2
    start_x = cx + ux * edge_dist
    start_y = cy + uy * edge_dist

    # 측면 폭 — 시작은 객체 측면의 1/4, 끝은 1.5배(부채꼴)
    start_side = (abs(uy) * bbox_w + abs(ux) * bbox_h) / 4
    end_side = start_side * 1.5

    # 측면 폭 선형 보간 기준 (가장 먼 t)
    max_t = max(time_levels)

    def side_at(t):
        return start_side + (end_side - start_side) * (t / max_t)

    overlay = frame.copy()

    # 포함 관계 — 큰 t(노랑) 먼저 그리고, 작은 t(빨강) 위에 덮음
    # 각 zone은 [start, t 위치] 전체 사다리꼴
    for t in sorted(time_levels, reverse=True):
        # t초 후 외삽 위치 + max_extrap 이내로 cap
        extrap_dist = v_mag * t * fps
        capped_dist = min(extrap_dist, max_extrap)
        end_x = cx + ux * capped_dist
        end_y = cy + uy * capped_dist

        # 구간 길이 0이면 skip (저속에서 발생 가능)
        seg_len = ((end_x - start_x) ** 2 + (end_y - start_y) ** 2) ** 0.5
        if seg_len < 1:
            continue

        # 사다리꼴 양 끝 측면 폭 — 시작은 start_side 고정, 끝은 t에 비례
        w_start = start_side
        w_end = side_at(t)

        # 회전 사다리꼴 4점 (반시계 방향)
        pts = np.array(
            [
                [start_x + nx * w_start, start_y + ny * w_start],
                [start_x - nx * w_start, start_y - ny * w_start],
                [end_x - nx * w_end, end_y - ny * w_end],
                [end_x + nx * w_end, end_y + ny * w_end],
            ],
            dtype=np.int32,
        )

        color = ZONE_COLORS.get(t, (255, 255, 255))
        cv2.fillPoly(overlay, [pts], color)

    # 반투명 합성 (alpha: 0=완전 투명, 1=불투명)
    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
