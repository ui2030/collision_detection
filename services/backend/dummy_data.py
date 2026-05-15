"""
File: services/backend/dummy_data.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
inference 가 아직 미구현인 동안 backend 가 자체적으로 가짜 DetectionFrame 을
만들어내는 모듈. 매 호출마다 랜덤 트랙 + 가끔 알림이 들어간 한 프레임 생성.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- inference 셋업 (YOLO 모델 가중치, CUDA/MPS 환경 등) 없이 frontend 검증 가능.
- backend ↔ frontend 의 schema 정합성을 빠르게 확인 (스키마 mismatch 가 일찍 잡힘).
- WebSocket 연결/끊김/재연결 같은 연결 단계 동작을 ML 부담 없이 검증.
- 실제 inference 가 들어오면 이 모듈 import 만 빼면 됨 — 본 코드 건드릴 필요 없음.

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/streaming.py 의 background task 가 1초 주기로 호출.
- (예정) 단위 테스트 — DetectionFrame 만들 때 fixture 로 활용 가능.

어떤 상황 (When — 사용 시나리오)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- 개발 / 데모 시점에만 사용. 운영 환경에서는 inference 실제 데이터로 교체.
- "USE_DUMMY_BROADCAST=true" 같은 env 플래그로 켜고 끄는 패턴 추천 (TODO).
- 실제 inference 통합 PR 에서는 streaming.py 가 inference 로부터 메시지를
  받도록 바뀌고, 이 파일 자체는 삭제하거나 tests/ 로 이동.

사용법 (How — 사용 예시)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    from dummy_data import DummyFrameGenerator

    gen = DummyFrameGenerator(num_tracks=5, video_width=1280, video_height=720)
    frame = gen.next_frame()         # DetectionFrame 1개 — 매 호출마다 트랙이 조금씩 이동
    json_str = frame.model_dump_json()

    # 1초 주기로 broadcast (streaming.py 의 lifespan task 안에서):
    while True:
        await asyncio.sleep(1.0)
        frame = gen.next_frame()
        await connection_manager.broadcast(frame.model_dump_json())

설계 노트 (왜 이렇게 짰는가)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- **stateful generator** — 매 호출마다 트랙이 "조금씩" 이동해야 frontend 에서
  자연스럽게 움직이는 박스로 보임. stateless 면 매번 점프해서 비현실적.
- **direction = (현재 - 직전) 위치** — 이 자체가 가짜 DeepSORT 흉내.
- **alerts** 는 두 트랙이 가까워지면 가끔 발생 — risk threshold 시뮬레이션.
- **predicted_path** 는 현재 direction 의 직선 외삽 — ML 모델이 아닌 단순 가정.

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/backend/schemas.py    ← DetectionFrame / Track / 등 정의
- services/backend/streaming.py  ← 이 모듈을 lifespan task 에서 호출
"""

from __future__ import annotations

import math
import random
import time
import uuid

from schemas import (
    BBox,
    CollisionAlert,
    DetectionFrame,
    Direction,
    PredictedPoint,
    Track,
)

# ── 더미 생성 파라미터 ──────────────────────────────────────────────────────
# 운영 데이터 도입 전 시각적 시연 용도라 적당히 잡음.

# 자주 등장하는 클래스 — YOLO COCO 클래스 중 흔한 것 + 우리 도메인 후보.
DUMMY_CLASS_NAMES = ["person", "forklift", "forklift", "person", "forklift"]

# 박스 크기 범위 (픽셀). 너무 크면 화면 가득, 너무 작으면 안 보임.
BBOX_MIN_SIZE = 40.0
BBOX_MAX_SIZE = 110.0

# 프레임당 이동 속도 범위 (px/frame). 1초 1프레임이므로 값 = 초당 이동 px.
# 너무 느리면 화면에서 안 움직이는 것처럼 보이고, 두 트랙이 수렴하는 데 수십 분 걸림.
SPEED_MIN = 8.0
SPEED_MAX = 20.0

# predicted_path 점 개수 + 각 점의 frame_offset.
# 5 점 × 6 프레임 간격 = 30 프레임 (30fps 기준 1 초) 미래까지 예측.
PREDICTED_PATH_POINTS = 5
PREDICTED_PATH_FRAME_STEP = 6

# 두 트랙의 bbox 중심거리가 이 값 이하이면 CollisionAlert 후보 (px).
COLLISION_DISTANCE_THRESHOLD = 200.0

# 에피소드 hysteresis 임계값 — inference/server.py 의 값과 동일하게 맞춤.
# ON: alert risk 가 이 값 이상이면 에피소드 시작.
# OFF: alert risk 가 이 값 미만으로 떨어지면 에피소드 종료.
# MERGE_GAP: 이전 에피소드 종료 후 이 시간(초) 안에 다시 ON 되면 같은 에피소드로 합산.
_EPISODE_THRESHOLD_ON = 0.6
_EPISODE_THRESHOLD_OFF = 0.3
_EPISODE_MERGE_GAP_SEC = 5.0


class DummyFrameGenerator:
    """매 호출마다 한 프레임의 가짜 DetectionFrame 을 만든다.

    내부 상태:
        - self._tracks : 현재 추적 중인 가짜 트랙 목록 (위치/속도 보존)
        - self._frame_id : 0 부터 1씩 증가
        - 트랙은 화면 밖으로 나가면 자동으로 새 위치에서 재생성
    """

    def __init__(
        self,
        num_tracks: int = 4,
        video_width: int = 1280,
        video_height: int = 720,
        seed: int | None = None,
    ) -> None:
        """
        Args:
            num_tracks: 화면에 항상 유지할 트랙 개수.
            video_width / video_height: 영상 해상도. 박스가 이 영역 안에 머물도록 제한.
            seed: 재현성 필요 시 (테스트 등). None 이면 매번 다른 결과.
        """
        self._video_w = video_width
        self._video_h = video_height
        self._frame_id = 0
        self._next_track_id = 1  # track_id 는 단조 증가 (재사용 안 함, DeepSORT 와 동일)
        self._rng = random.Random(seed)
        self._tracks: list[_TrackState] = [self._spawn_track() for _ in range(num_tracks)]

        # 에피소드 상태 — inference 의 EpisodeState 와 동일한 역할.
        self._episode_active: bool = False
        self._episode_id: str = ""
        self._last_alert_ts: float = 0.0

    def next_frame(self) -> DetectionFrame:
        """다음 프레임 생성. 모든 트랙 위치 갱신 + alerts 평가 + DetectionFrame 반환."""
        self._frame_id += 1

        # 1. 모든 트랙 1 스텝 이동, 화면 밖이면 반대편 끝에서 재진입.
        for t in self._tracks:
            t.step()
            self._wrap_around(t)

        # 2. risk 부여 — 두 트랙이 가까우면 둘 다 risk 상승.
        self._update_risks()

        # 3. CollisionAlert 생성 — 가까운 쌍 발견 시.
        alerts = self._compute_alerts()

        # 4. 에피소드 상태 갱신 → episode_id 결정.
        episode_id = self._update_episode(alerts)

        # 5. Pydantic 모델로 변환.
        return DetectionFrame(
            frame_id=self._frame_id,
            timestamp=int(time.time() * 1000),  # unix epoch ms
            tracks=[t.to_model(rng=self._rng) for t in self._tracks],
            alerts=alerts,
            episode_id=episode_id,
        )

    # ── 내부 헬퍼 ──────────────────────────────────────────────────────

    def _update_episode(self, alerts: list[CollisionAlert]) -> str | None:
        """alerts 의 최대 risk 를 보고 에피소드 시작/유지/종료를 결정.

        반환값: 이번 프레임에 DetectionFrame 에 실을 episode_id.
                에피소드가 없으면 None.

        inference/server.py 의 hysteresis 로직과 동일한 구조.
        """
        max_risk = max((a.risk for a in alerts), default=0.0)
        now = time.time()

        if self._episode_active:
            if max_risk >= _EPISODE_THRESHOLD_OFF:
                # 에피소드 유지 — 마지막 alert 시각 갱신.
                self._last_alert_ts = now
                return self._episode_id
            else:
                # risk 가 OFF 임계값 아래로 내려감 → 에피소드 종료.
                # 종료 프레임에도 episode_id 를 붙여서 backend 가 DB 에 저장.
                ending_id = self._episode_id
                self._episode_active = False
                self._last_alert_ts = now
                self._episode_id = ""
                return ending_id
        else:
            if max_risk >= _EPISODE_THRESHOLD_ON:
                gap = now - self._last_alert_ts
                if self._last_alert_ts == 0.0 or gap >= _EPISODE_MERGE_GAP_SEC:
                    # 새 에피소드 시작.
                    self._episode_active = True
                    self._episode_id = str(uuid.uuid4())
                    return self._episode_id
                # merge_gap 이내 재발 → 같은 사건의 여진으로 보고 무시.
            return None

    def _spawn_track(self) -> _TrackState:
        """랜덤 위치 / 크기 / 속도로 새 트랙 생성."""
        size = self._rng.uniform(BBOX_MIN_SIZE, BBOX_MAX_SIZE)
        x = self._rng.uniform(0, self._video_w - size)
        y = self._rng.uniform(0, self._video_h - size)
        # 속도는 임의 방향 단위 벡터 × 임의 스칼라 속도.
        angle = self._rng.uniform(0, 2 * math.pi)
        speed = self._rng.uniform(SPEED_MIN, SPEED_MAX)
        vx = math.cos(angle) * speed
        vy = math.sin(angle) * speed
        track_id = self._next_track_id
        self._next_track_id += 1
        return _TrackState(
            track_id=track_id,
            class_name=self._rng.choice(DUMMY_CLASS_NAMES),
            x=x,
            y=y,
            width=size,
            height=size * self._rng.uniform(0.7, 1.3),  # 가로세로 비율 약간 변화
            vx=vx,
            vy=vy,
            confidence=self._rng.uniform(0.7, 0.99),
        )

    def _wrap_around(self, t: _TrackState) -> None:
        """화면 밖으로 나간 트랙을 반대편 끝에서 재진입시킨다.

        순간이동(랜덤 재생성) 대신 wrap-around 를 쓰면 트랙이 연속적으로 움직이는
        것처럼 보이고, 두 트랙이 교차하는 빈도도 예측 가능해진다.
        """
        if t.x + t.width < 0:
            t.x = float(self._video_w)
        elif t.x > self._video_w:
            t.x = -t.width
        if t.y + t.height < 0:
            t.y = float(self._video_h)
        elif t.y > self._video_h:
            t.y = -t.height

    def _update_risks(self) -> None:
        """모든 트랙 쌍 거리 기반으로 risk 갱신.

        간단한 휴리스틱:
          - 가장 가까운 다른 트랙과의 거리가 임계값 이하면 risk 상승.
          - 거리 0 → risk 1.0, 임계값 → risk 0.0 으로 선형 매핑.
        """
        for t in self._tracks:
            min_dist = float("inf")
            for other in self._tracks:
                if other.track_id == t.track_id:
                    continue
                d = _center_distance(t, other)
                if d < min_dist:
                    min_dist = d
            if min_dist <= COLLISION_DISTANCE_THRESHOLD:
                t.risk = 1.0 - (min_dist / COLLISION_DISTANCE_THRESHOLD)
            else:
                t.risk = None

    def _compute_alerts(self) -> list[CollisionAlert]:
        """가까운 쌍을 alert 로 변환. 임계값(0.5) 이상의 risk 만 포함."""
        alerts: list[CollisionAlert] = []
        n = len(self._tracks)
        for i in range(n):
            for j in range(i + 1, n):
                a, b = self._tracks[i], self._tracks[j]
                d = _center_distance(a, b)
                if d > COLLISION_DISTANCE_THRESHOLD:
                    continue
                pair_risk = 1.0 - (d / COLLISION_DISTANCE_THRESHOLD)
                if pair_risk < 0.5:
                    continue
                # 예상 충돌점 — 두 박스 중심의 평균.
                cx = ((a.x + a.width / 2) + (b.x + b.width / 2)) / 2
                cy = ((a.y + a.height / 2) + (b.y + b.height / 2)) / 2
                # TTC — 더미라 거리 / 평균속도 가정 (음수면 멀어지는 중 → None).
                rel_speed = abs(a.vx - b.vx) + abs(a.vy - b.vy)
                ttc = d / rel_speed if rel_speed > 0.1 else None
                alerts.append(
                    CollisionAlert(
                        track_ids=(a.track_id, b.track_id),
                        risk=round(pair_risk, 3),
                        reason="proximity",  # 더미라 단순 거리 기반
                        ttc_seconds=round(ttc, 2) if ttc and ttc < 30 else None,
                        predicted_point=PredictedPoint(
                            x=round(cx, 1),
                            y=round(cy, 1),
                            frame_offset=max(1, int(ttc) if ttc else 30),
                        ),
                        prediction_confidence=round(self._rng.uniform(0.4, 0.8), 2),
                    )
                )
        return alerts


# ── 내부 트랙 상태 (Pydantic 모델 X — 가변 상태 관리용) ─────────────────────


class _TrackState:
    """DummyFrameGenerator 가 내부적으로 추적하는 가변 상태.

    Pydantic 모델 (Track) 은 immutable 한 한 프레임 snapshot — frame 마다 새로 만듦.
    이 클래스는 frame 간 위치/속도/risk 를 누적해서 보존하는 게 책임.
    to_model() 호출 시 현재 상태를 Pydantic Track 으로 직렬화.
    """

    def __init__(
        self,
        *,
        track_id: int,
        class_name: str,
        x: float,
        y: float,
        width: float,
        height: float,
        vx: float,
        vy: float,
        confidence: float,
    ) -> None:
        self.track_id = track_id
        self.class_name = class_name
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.vx = vx
        self.vy = vy
        self.confidence = confidence
        self.risk: float | None = None

    def step(self) -> None:
        """1 프레임 분 위치 갱신."""
        self.x += self.vx
        self.y += self.vy

    def to_model(self, *, rng: random.Random) -> Track:
        """현재 상태를 Pydantic Track 으로 변환. predicted_path 는 직선 외삽."""
        # 직선 외삽으로 미래 위치 예측 (단순 v * frame_offset).
        path: list[PredictedPoint] = []
        cx = self.x + self.width / 2
        cy = self.y + self.height / 2
        for i in range(1, PREDICTED_PATH_POINTS + 1):
            offset = i * PREDICTED_PATH_FRAME_STEP
            path.append(
                PredictedPoint(
                    x=round(cx + self.vx * offset, 1),
                    y=round(cy + self.vy * offset, 1),
                    frame_offset=offset,
                )
            )
        # 첫 프레임은 direction None 으로 하면 더 현실적 — 임의로 가끔 None 처리.
        direction = (
            None if rng.random() < 0.05 else Direction(vx=round(self.vx, 2), vy=round(self.vy, 2))
        )
        return Track(
            track_id=self.track_id,
            class_name=self.class_name,
            bbox=BBox(
                x=round(self.x, 1),
                y=round(self.y, 1),
                width=round(self.width, 1),
                height=round(self.height, 1),
            ),
            direction=direction,
            confidence=round(self.confidence, 2),
            risk=round(self.risk, 3) if self.risk is not None else None,
            predicted_path=path,
        )


def _center_distance(a: _TrackState, b: _TrackState) -> float:
    """두 트랙 박스 중심점 간 유클리드 거리."""
    ax = a.x + a.width / 2
    ay = a.y + a.height / 2
    bx = b.x + b.width / 2
    by = b.y + b.height / 2
    return math.hypot(ax - bx, ay - by)
