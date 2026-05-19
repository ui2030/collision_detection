"""
File: services/inference/tracker.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
YOLO 검출 + BoT-SORT 추적을 한 프레임 단위로 수행하는 함수 모음.
입력: cv2 ndarray 1 장.
출력: list[Track]  (DetectionFrame.tracks 에 그대로 들어갈 형식).

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
원본 출처: notebooks/seungbo/src/collision_detection/main_test.py (Seungbo 작업).
원본은 mp4 파일을 받아 추적 결과를 mp4 로 저장하는 standalone 스크립트였다.
우리 서비스에 통합하면서 다음을 제거/수정:
- 시각화 (cv2.rectangle, draw_zones 등) → frontend 책임
- mp4 입출력 (VideoCapture / VideoWriter) → server.py 가 RTSP 프레임 공급
- Windows 절대경로 / 모듈 레벨 state → 함수 인자 + TrackerState dataclass
- model.track 호출 결과를 Pydantic Track 으로 변환

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/server.py 의 rtsp_loop 가 매 N 프레임마다 run_tracking() 호출.
- 카메라마다 TrackerState 1개씩 유지 (confirmed_ids 가 카메라별로 분리됨).

설계 메모: 화이트리스트 패턴
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"한 번이라도 STRICT_CONF 넘은 track ID 만 신뢰" — Seungbo 가 도입한 패턴.
- 입구는 열어둬서(conf=0.1) 가림/약한 검출도 받음
- STRICT_CONF 통과 시 화이트리스트 등록
- 이후 같은 ID 의 약한 검출도 유지 (Lost 트랙도 포함)
- 화이트리스트 없는 신규 약한 검출은 즉시 차단 (오탐 방지)

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/botsort.yaml          ← BoT-SORT 설정 (Seungbo 튜닝값)
- services/inference/extrapolation.py      ← predicted_path 계산
- services/inference/schemas.py            ← Track / BBox / Direction 모델
- notebooks/seungbo/src/collision_detection/main_test.py  ← 원본 스크립트
- docs/proposals/07-deepsort-ttc-design.md ← 통합 설계 문서
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from schemas import BBox, Direction, Track

logger = logging.getLogger(__name__)


# 한 번이라도 이 conf 넘은 track ID 만 화이트리스트 등록.
# 이후 같은 ID 의 약한 검출(P) / Lost(L) 도 유지. 신규 약한 검출은 차단.
STRICT_CONF = 0.6

# YOLO 검출 시 최소 conf — 너무 낮으면 노이즈, 너무 높으면 약한 검출 흡수 못 함.
# 화이트리스트로 게이트하므로 낮게 잡아도 안전.
DETECT_CONF = 0.1

# IoU NMS 임계값 — 같은 위치에 여러 박스가 잡혔을 때 제거 기준.
DETECT_IOU = 0.45

# vid_stride: N 프레임마다 1회 실제 추론. 사이는 트래커 Kalman 예측만.
# 1 = 매 프레임 추론 (30fps → 30 회/초). Kalman 보간 점프 줄어들어 박스 위치 정확.
# (이전 2 = 15 회/초 였는데 박스 이동이 살짝 jump 해서 1 로. CPU 100% 치면 다시 2 로.)
VID_STRIDE = 1

# 학습된 YOLO 모델의 클래스 라벨 매핑 (Seungbo 학습 시 순서: 0=forklift).
# 다른 모델 쓰려면 이 dict 만 갱신.
CLS_FORKLIFT = 0
CLS_PERSON = 1
CLASS_NAMES: dict[int, str] = {
    CLS_FORKLIFT: "forklift",
    CLS_PERSON: "person",
}


@dataclass
class TrackerState:
    """카메라 1대 분량의 추적 상태.

    rtsp_loop 가 카메라마다 1개씩 보유 (서로 다른 confirmed_ids 유지).
    inference 컨테이너 lifetime 동안 메모리에 살아있음 (재시작 시 화이트리스트 초기화).
    """

    model: Any  # ultralytics.YOLO — 컨테이너에만 설치돼서 Any 로 둠 (mypy 우회).
    tracker_config: str  # botsort.yaml 절대 경로
    confirmed_ids: set[int] = field(default_factory=set)


def init_tracker(model_path: Path, tracker_config_path: Path | None = None) -> TrackerState:
    """YOLO 모델 로드 + 빈 TrackerState 반환.

    카메라마다 1회 호출 (앱 startup 시점). 무거운 작업(모델 가중치 로드) 이라
    매 프레임 호출하지 말 것.

    model_path: 학습된 best.pt 경로. 없으면 FileNotFoundError.
    tracker_config_path: BoT-SORT 설정 yaml. None 이면 같은 디렉토리의 botsort.yaml.
    """
    # ultralytics 는 inference 컨테이너에만 설치돼 있다.
    # 로컬에서 import 에러 떠도 정상 (실행은 컨테이너 안에서).
    from ultralytics import YOLO  # noqa: PLC0415  # lazy import 의도

    if not model_path.exists():
        raise FileNotFoundError(
            f"YOLO 모델 파일을 찾을 수 없습니다: {model_path}\n"
            f"학습된 best.pt 를 해당 위치에 두거나 MODEL_PATH 환경변수를 수정하세요."
        )

    config = tracker_config_path or (Path(__file__).parent / "botsort.yaml")
    if not config.exists():
        raise FileNotFoundError(f"BoT-SORT 설정을 찾을 수 없습니다: {config}")

    logger.info("YOLO 모델 로드: %s", model_path)
    logger.info("BoT-SORT 설정: %s", config)
    model = YOLO(str(model_path))
    return TrackerState(model=model, tracker_config=str(config))


def run_tracking(frame: Any, state: TrackerState) -> list[Track]:
    """frame (cv2 ndarray) 한 장으로 추적 결과 Track 리스트 반환.

    Seungbo 원본의 메인 루프 1 iteration 에 해당. 시각화·mp4 저장 제거.

    내부 흐름:
        1. model.track() — YOLO 검출 + BoT-SORT 매칭/예측
        2. result.boxes — 매칭 성공한 트랙을 Track 으로 변환
           (화이트리스트 통과 ID 만; STRICT_CONF 처음 넘으면 등록)
        3. tracker.lost_stracks — 검출 누락 트랙의 Kalman 예측 위치도 Track 으로 변환
           (Lost 표시 대신 confidence=0 로 표기 — frontend 가 점선 처리)

    반환되는 Track 의 risk / predicted_path 는 비어 있음. 이후 단계
    (TTC 계산, extrapolation) 에서 채워야 한다.
    """
    results = state.model.track(
        source=frame,
        persist=True,  # 같은 model 객체로 호출 간 추적 ID 유지
        iou=DETECT_IOU,
        conf=DETECT_CONF,  # 낮게 둬서 약한 검출까지 받음 — 화이트리스트로 게이트
        vid_stride=VID_STRIDE,  # N 프레임마다 1회 실추론
        tracker=state.tracker_config,
        verbose=False,
    )
    result = results[0]
    tracker = state.model.predictor.trackers[0]
    tracks: list[Track] = []
    seen_ids: set[int] = set()  # 이 frame 에 이미 처리한 ID (Tracked 처리 후 Lost 중복 방지)

    # [1] result.boxes — 매칭 성공한 트랙 (시나리오 A: 검출 OK)
    if result.boxes.id is not None:
        # BoT-SORT 내부 STrack 매핑 (Kalman state 접근용)
        # BOTrack.mean = [cx, cy, w, h, vx, vy, vw, vh]  (px / px/frame)
        strack_by_id = {s.track_id: s for s in tracker.tracked_stracks}

        boxes_xyxy = result.boxes.xyxy.cpu().numpy()
        ids_arr = result.boxes.id.cpu().numpy().astype(int)
        cls_arr = result.boxes.cls.cpu().numpy().astype(int)
        conf_arr = result.boxes.conf.cpu().numpy()

        for box, obj_id, cls_id, conf in zip(boxes_xyxy, ids_arr, cls_arr, conf_arr, strict=False):
            obj_id_int = int(obj_id)
            cls_int = int(cls_id)
            conf_float = float(conf)

            # 화이트리스트 게이트
            if conf_float >= STRICT_CONF:
                state.confirmed_ids.add(obj_id_int)
            elif obj_id_int not in state.confirmed_ids:
                # 화이트리스트 미등록 + 저신뢰 검출 → 무시 (오탐 차단)
                continue

            x1, y1, x2, y2 = (float(v) for v in box)

            # vx, vy = Kalman state[4], state[5] (px/frame)
            direction: Direction | None = None
            strack = strack_by_id.get(obj_id_int)
            if strack is not None and strack.mean is not None:
                vx = float(strack.mean[4])
                vy = float(strack.mean[5])
                direction = Direction(vx=round(vx, 2), vy=round(vy, 2))

            tracks.append(
                Track(
                    track_id=obj_id_int,
                    class_name=CLASS_NAMES.get(cls_int, "unknown"),
                    bbox=BBox(x=x1, y=y1, width=x2 - x1, height=y2 - y1),
                    direction=direction,
                    confidence=conf_float,
                    risk=None,
                    predicted_path=[],
                )
            )
            seen_ids.add(obj_id_int)

    # [2] lost_stracks — 검출 누락된 트랙 (시나리오 B: Kalman 예측만)
    # track_buffer (botsort.yaml=60) 동안 유지. 가림 발생 시 ID 끊김 방지.
    for lost in tracker.lost_stracks:
        if lost.mean is None or lost.track_id not in state.confirmed_ids:
            continue
        if lost.track_id in seen_ids:
            continue

        cx_l, cy_l, w_l, h_l = (float(lost.mean[i]) for i in range(4))
        vx_l = float(lost.mean[4])
        vy_l = float(lost.mean[5])
        cls_l = int(lost.cls)

        tracks.append(
            Track(
                track_id=int(lost.track_id),
                class_name=CLASS_NAMES.get(cls_l, "unknown"),
                bbox=BBox(
                    x=cx_l - w_l / 2,
                    y=cy_l - h_l / 2,
                    width=w_l,
                    height=h_l,
                ),
                direction=Direction(vx=round(vx_l, 2), vy=round(vy_l, 2)),
                confidence=0.0,  # Lost — 검출 신뢰도 없음. frontend 가 점선 처리.
                risk=None,
                predicted_path=[],
            )
        )

    return tracks
