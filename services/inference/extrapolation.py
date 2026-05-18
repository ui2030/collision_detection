"""
File: services/inference/extrapolation.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
속도 벡터 기반 미래 위치 예측 — track 의 (cx, cy) + (vx, vy) 로 N 초 후 좌표를
PredictedPoint 리스트로 반환. Track.predicted_path 채우기 전용.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
원본 출처: notebooks/seungbo/src/collision_detection/extrapolation.py.
원본은 OpenCV 로 점선 화살표 + breathing GPS pulse 동심원을 그리는 **시각화 모듈**.
우리 서비스는 좌표 전송 + frontend 가 그림 → 좌표 계산 부분만 추출.

원본의 "reachable zone" → 우리 PredictedPoint 매핑:
    Seungbo: bbox 가장자리에서 1초/2초 후 마커 + breathing 동심원 (시각용)
    우리:    track 중심 좌표 기준 N 초 후 (x, y) 점 리스트 (데이터용)

frontend 는 이 좌표를 받아 점선·마커·zone 등 원하는 모양으로 시각화.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/server.py 의 _build_real_detection_frame (예정) 에서
  forklift 트랙마다 compute_predicted_path() 호출.

설계 메모: 정지 트랙 처리
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
v_mag < MIN_SPEED_PER_FRAME 이면 빈 리스트 반환.
이유:
- 정지 트랙의 vx, vy 는 Kalman 노이즈 수준 → 외삽이 의미 없음
- frontend 에 빈 predicted_path 보내면 점선 안 그림 (의도된 동작)
- 임계값 1.0 px/frame = 30fps 기준 30 px/sec ≈ 0.x m/s 미만 (실제 정지)

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/schemas.py            ← PredictedPoint 모델
- services/inference/tracker.py            ← 이 함수에 넣을 vx/vy 의 출처
- notebooks/seungbo/src/collision_detection/extrapolation.py  ← 원본 (시각화 포함)
- docs/learning/22-ttc-risk-scoring.md     ← 외삽 기반 TTC 계산 학습문서
"""

from __future__ import annotations

from schemas import PredictedPoint

# 정지 트랙 제외 임계값 (px/frame).
# 30fps 기준 30 px/sec ≈ 0.x m/s 미만 — 카메라 calibration 없이도 "거의 정지" 판단 가능.
# 너무 낮으면 Kalman 노이즈를 움직임으로 오해, 너무 높으면 느린 forklift 예측 누락.
MIN_SPEED_PER_FRAME = 1.0


def compute_predicted_path(
    cx: float,
    cy: float,
    vx: float,
    vy: float,
    fps: int,
    seconds: tuple[float, ...] = (1.0, 2.0),
) -> list[PredictedPoint]:
    """추적 중심 좌표 + 속도 벡터로 N 초 후 위치를 PredictedPoint 리스트로 반환.

    인자:
        cx, cy: 현재 track 중심 좌표 (픽셀).
        vx, vy: BoT-SORT Kalman state[4], state[5] (px/frame).
        fps:    영상 fps (frame_offset 계산용).
        seconds: 예측할 미래 시점들 (초). 기본 1초, 2초.

    반환:
        PredictedPoint 리스트. v_mag < MIN_SPEED_PER_FRAME 이면 [].

    예시 (30fps, vx=2 px/frame, 1초 후):
        frame_offset = 30
        future_x = cx + 2 * 30 = cx + 60
    """
    speed_per_frame = (vx**2 + vy**2) ** 0.5
    if speed_per_frame < MIN_SPEED_PER_FRAME:
        return []

    points: list[PredictedPoint] = []
    for t in sorted(seconds):
        # frame_offset 은 1 이상 정수 (PredictedPoint 스키마 제약).
        frame_offset = max(1, int(round(t * fps)))
        # 직선 외삽: future_pos = current_pos + velocity_per_frame * frame_offset
        future_x = cx + vx * frame_offset
        future_y = cy + vy * frame_offset
        points.append(PredictedPoint(x=future_x, y=future_y, frame_offset=frame_offset))
    return points
