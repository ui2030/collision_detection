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
원본 출처: 학습 트랙의 main_test.py.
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
"한 번이라도 STRICT_CONF 넘은 track ID 만 신뢰" — 학습 트랙에서 도입된 패턴.
- 입구는 열어둬서(conf=0.1) 가림/약한 검출도 받음
- STRICT_CONF 통과 시 화이트리스트 등록
- 이후 같은 ID 의 약한 검출도 유지 (Lost 트랙도 포함)
- 화이트리스트 없는 신규 약한 검출은 즉시 차단 (오탐 방지)

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/botsort.yaml          ← BoT-SORT 설정 (학습 트랙 튜닝값)
- services/inference/extrapolation.py      ← predicted_path 계산
- services/inference/schemas.py            ← Track / BBox / Direction 모델
- 학습 트랙의 main_test.py                ← 원본 스크립트
- docs/proposals/07-deepsort-ttc-design.md ← 통합 설계 문서
"""

from __future__ import annotations

import logging
import os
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

# predict 박스 차단 거리 임계값 (단위: 픽셀).
#
# 무엇을 막는가
#   BoT-SORT 의 lost_stracks 는 검출 누락된 트랙을 Kalman 외삽으로 일정 시간
#   위치 추정한다. Kalman 은 마지막으로 본 (vx, vy) 를 그대로 외삽하기 때문에,
#   객체가 충돌 직후 정지했는데 가림까지 발생하면 박스만 옛 속도로 흘러간다 (유령).
#
# 어떻게 막는가
#   매 frame active 분기에서 트랙별 마지막 검출 위치(cx, cy) 를 캐시 (last_seen_xy).
#   lost 분기에서 Kalman 외삽 위치와 캐시 사이 거리(drift) 가 이 임계값 넘으면 skip.
#
# 튜닝 가이드
#   너무 작게(20): 정상 가림 복원도 차단 — turn 중 끊긴 박스 안 그려짐.
#   너무 크게(500): 유령 박스 효과 약화 — 충돌 후 박스가 화면 가로지름.
#   카메라 해상도·거리에 의존. 시연 영상마다 한 번 확인.
#   0 = 필터 비활성 (drift 무관하게 모든 lost 박스 그려줌).
#
# 자세한 배경 / 대안 검토: docs/adr/0004-predict-box-drift-filter.md
MAX_PREDICT_DRIFT_PX = float(os.getenv("MAX_PREDICT_DRIFT_PX", "100"))

# vid_stride: N 프레임마다 1회 실제 추론. 사이는 트래커 Kalman 예측만.
# 1 = 매 프레임 추론 (30fps → 30 회/초). Kalman 보간 점프 줄어들어 박스 위치 정확.
# 2 = 15 회/초. 박스 이동이 살짝 jump 할 수 있지만 CPU 부담 절반.
#
# env 로 조정 가능 — CPU 한계권 (Mac 4코어에서 inference 200%+ 지속) 이면 2,
# GPU 환경 / CPU 여유 충분하면 1 유지. 다른 노브 (PUSH_EVERY_N_FRAMES,
# STREAM_POLL_HZ) 와 함께 docs/learning/31-inference-performance-tuning.md 참조.
VID_STRIDE = int(os.getenv("VID_STRIDE", "1"))

# 기본 class index → 표준 라벨 매핑 (학습 트랙 모델 forklift_v1.pt 기준).
# 카메라/모델마다 다른 매핑을 쓰고 싶으면 server.py 의 CameraConfig.class_map 으로 override.
#
# 왜 default 가 필요한가:
#   - 환경변수 CLASS_MAPS 가 비어있는 카메라 (단일 모델 시연 등) 가 이 값을 쓴다.
#   - 기존 동작 (단일 forklift_v1.pt) 과 100% 호환.
#
# 예시: cam-02 가 yolo11n.pt (COCO 사전학습) 라면:
#   CameraConfig(class_map={7: "forklift", 0: "person"})  # truck(7) → forklift, person(0)
# 같이 다른 매핑 지정하면 됨.
DEFAULT_CLASS_MAP: dict[int, str] = {
    0: "forklift",
    1: "person",
}


@dataclass
class TrackerState:
    """카메라 1대 분량의 추적 상태.

    rtsp_loop 가 카메라마다 1개씩 보유 (서로 다른 confirmed_ids 유지).
    inference 컨테이너 lifetime 동안 메모리에 살아있음 (재시작 시 화이트리스트 초기화).

    class_map:
        모델 native class index → 표준 라벨 (str) 매핑.
        모델마다 학습 시 클래스 순서가 다를 수 있어서 카메라별로 분리.
        - forklift_v1.pt (자체 학습): {0: "forklift", 1: "person"}
        - yolo11n.pt (COCO 사전학습): {7: "forklift", 0: "person"}  # truck(7) 을 forklift 로 매핑
        매핑에 없는 class index 가 검출되면 "unknown" 으로 표시 (downstream 무시).

    conf:
        YOLO 검출 confidence 임계값. 카메라별 모델 특성에 맞춰 조정.
        - forklift_v1.pt (자체 학습): 0.3 (낮게 — 학습된 클래스만 잡으니 안전)
        - yolo11n.pt (COCO 사전학습): 0.72 (높게 — false positive 줄임)
        None 이면 DETECT_CONF default 사용.

    iou:
        NMS IoU 임계값. 같은 위치의 중복 박스 제거 기준.
        - forklift_v1.pt: 0.03 (낮게 — 가까이 붙은 forklift 도 별개 박스로)
        - yolo11n.pt: 0.4 (일반값)
        None 이면 DETECT_IOU default 사용.
    """

    model: Any  # ultralytics.YOLO — 컨테이너에만 설치돼서 Any 로 둠 (mypy 우회).
    tracker_config: str  # botsort.yaml 절대 경로
    class_map: dict[int, str] = field(default_factory=lambda: dict(DEFAULT_CLASS_MAP))
    conf: float = DETECT_CONF
    iou: float = DETECT_IOU
    confirmed_ids: set[int] = field(default_factory=set)
    # 트랙별 *마지막 active 검출 시점* 의 박스 중심 좌표 (cx, cy).
    # 매 frame active 분기에서 갱신되고, lost 분기에서 Kalman 외삽 위치와의
    # drift 거리 계산에 사용된다 (MAX_PREDICT_DRIFT_PX 필터).
    #
    # 왜 우리가 직접 캐싱하나
    #   BoT-SORT 의 lost_strack 객체는 마지막 active 위치를 직접 보존하지 않는다.
    #   ultralytics 내부 속성 (lost.end_frame 등) 에 의존하지 않고 자체 캐싱하는 게
    #   버전 안정성 측면에서 유리.
    #
    # 메모리 측면: confirmed_ids 와 동일하게 컨테이너 lifetime 동안 누적된다.
    # 시연/단기 운영 규모에서는 무시 가능. 장기 운영 시 GC 필요 (ADR 0004 참고).
    last_seen_xy: dict[int, tuple[float, float]] = field(default_factory=dict)


def init_tracker(
    model_path: Path,
    class_map: dict[int, str] | None = None,
    conf: float | None = None,
    iou: float | None = None,
    tracker_config_path: Path | None = None,
) -> TrackerState:
    """YOLO 모델 로드 + 빈 TrackerState 반환.

    카메라마다 1회 호출 (앱 startup 시점). 무거운 작업(모델 가중치 로드) 이라
    매 프레임 호출하지 말 것.

    model_path: 학습된 best.pt 경로. 없으면 FileNotFoundError.
    class_map: 모델 native class index → 표준 라벨 (예: {0: "forklift", 1: "person"}).
        None 이면 DEFAULT_CLASS_MAP 사용 (forklift_v1.pt 호환).
    conf: YOLO 검출 conf 임계값. None 이면 DETECT_CONF (0.1) 사용.
        학습 코드 권장값: forklift_v1.pt=0.3, yolo11n.pt=0.72.
    iou: NMS IoU 임계값. None 이면 DETECT_IOU (0.45) 사용.
        학습 코드 권장값: forklift_v1.pt=0.03, yolo11n.pt=0.4.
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

    effective_class_map = dict(class_map) if class_map else dict(DEFAULT_CLASS_MAP)
    effective_conf = conf if conf is not None else DETECT_CONF
    effective_iou = iou if iou is not None else DETECT_IOU

    logger.info("YOLO 모델 로드: %s", model_path)
    logger.info("BoT-SORT 설정: %s", config)
    logger.info("class_map: %s", effective_class_map)
    logger.info("conf=%.2f iou=%.2f", effective_conf, effective_iou)
    model = YOLO(str(model_path))
    return TrackerState(
        model=model,
        tracker_config=str(config),
        class_map=effective_class_map,
        conf=effective_conf,
        iou=effective_iou,
    )


def run_tracking(frame: Any, state: TrackerState) -> list[Track]:
    """frame (cv2 ndarray) 한 장으로 추적 결과 Track 리스트 반환.

    원본 학습 스크립트의 메인 루프 1 iteration 에 해당. 시각화·mp4 저장 제거.

    내부 흐름:
        1. model.track() — YOLO 검출 + BoT-SORT 매칭/예측
        2. result.boxes — 매칭 성공한 트랙을 Track 으로 변환
           (화이트리스트 통과 ID 만; STRICT_CONF 처음 넘으면 등록)
        3. tracker.lost_stracks — 검출 누락 트랙의 Kalman 예측 위치도 Track 으로 변환
           (Lost 표시 대신 confidence=0 로 표기 — frontend 가 점선 처리)

    반환되는 Track 의 risk / predicted_path 는 비어 있음. 이후 단계
    (TTC 계산, extrapolation) 에서 채워야 한다.
    """
    # classes=[...] — 카메라별 class_map 의 key 만 검출하도록 YOLO 단에서 필터링.
    # 이게 없으면 yolo11n.pt 같은 COCO 사전학습 모델이 80 클래스 다 검출 → bicycle,
    # bus 같은 무관 객체가 "unknown" 박스로 화면에 그려지는 오탐 발생.
    # 학습 스크립트 (real_inference.py) 의 `classes=ALLOWED_CLASSES` 패턴.
    results = state.model.track(
        source=frame,
        persist=True,  # 같은 model 객체로 호출 간 추적 ID 유지
        iou=state.iou,  # 카메라별 (forklift_v1=0.03, yolo11n=0.4)
        conf=state.conf,  # 카메라별 (forklift_v1=0.3, yolo11n=0.72)
        vid_stride=VID_STRIDE,  # N 프레임마다 1회 실추론
        classes=list(state.class_map.keys()),  # 카메라별 매핑된 class index 만 검출
        tracker=state.tracker_config,
        verbose=False,
    )
    # ultralytics YOLO 는 batch 처리 가능 — 단일 frame 이지만 results[0] 가 첫(유일) frame.
    result = results[0]
    # BoT-SORT 객체 직접 접근 — Kalman state (속도 vx/vy) 같은 *YOLO 가 안 내주는* 정보 추출용.
    tracker = state.model.predictor.trackers[0]

    # 이번 frame 의 최종 Track 목록을 누적할 리스트.
    tracks: list[Track] = []
    # 이미 [1] 분기에서 처리한 track_id 집합 — [2] 분기에서 *같은 id 중복* 방지.
    # (BoT-SORT 가 같은 객체를 tracked + lost 둘 다 잠시 갖고 있는 edge 케이스 보호.)
    seen_ids: set[int] = set()

    # ════════════════════════════════════════════════════════════════════════
    # [1] result.boxes — *이 frame 에서 YOLO 가 검출한* 트랙. "active" 상태.
    # ════════════════════════════════════════════════════════════════════════
    # result.boxes.id 가 None 이면 매칭된 트랙이 아예 없음 — 분기 자체 건너뜀.
    if result.boxes.id is not None:
        # BoT-SORT 내부 STrack 객체를 track_id 로 찾을 수 있게 dict 로 매핑.
        # 이걸로 strack.mean[4], strack.mean[5] (= Kalman 추정 vx, vy) 에 접근.
        # BOTrack.mean = [cx, cy, w, h, vx, vy, vw, vh]  (단위: px, px/frame)
        strack_by_id = {s.track_id: s for s in tracker.tracked_stracks}

        # GPU → CPU 텐서 변환 + numpy. result.boxes 는 한꺼번에 처리하는 게 빠름.
        boxes_xyxy = result.boxes.xyxy.cpu().numpy()  # [N, 4]  (x1, y1, x2, y2)
        ids_arr = result.boxes.id.cpu().numpy().astype(int)  # [N]
        cls_arr = result.boxes.cls.cpu().numpy().astype(int)  # [N]  클래스 인덱스
        conf_arr = result.boxes.conf.cpu().numpy()  # [N]  YOLO 신뢰도 (0~1)

        # 각 검출 box 를 순회하며 Track 객체로 변환.
        for box, obj_id, cls_id, conf in zip(boxes_xyxy, ids_arr, cls_arr, conf_arr, strict=False):
            # numpy scalar → 파이썬 int/float (Pydantic 직렬화 안전).
            obj_id_int = int(obj_id)
            cls_int = int(cls_id)
            conf_float = float(conf)

            # ── 화이트리스트 게이트 (오탐 차단) ──────────────────────────
            # STRICT_CONF (예: 0.5) 이상이면 "확실히 진짜" — 영구 화이트리스트 등록.
            # 한 번 등록된 ID 는 이후 저신뢰 검출도 통과 (가림 발생 시 끊김 방지).
            if conf_float >= STRICT_CONF:
                state.confirmed_ids.add(obj_id_int)
            elif obj_id_int not in state.confirmed_ids:
                # 화이트리스트 미등록 + 저신뢰 검출 → 무시 (오탐 차단).
                continue

            # xyxy → xywh 변환을 위해 풀어둠.
            x1, y1, x2, y2 = (float(v) for v in box)

            # ── 진행방향(vx, vy) 추출 ───────────────────────────────────
            # BoT-SORT 의 Kalman state 에서 직접 가져옴. None 가능 (첫 frame 등).
            direction: Direction | None = None
            strack = strack_by_id.get(obj_id_int)
            if strack is not None and strack.mean is not None:
                vx = float(strack.mean[4])  # px/frame
                vy = float(strack.mean[5])  # px/frame
                # round(2) — frontend 표시/디버깅용 소수점 정리.
                direction = Direction(vx=round(vx, 2), vy=round(vy, 2))

            tracks.append(
                Track(
                    track_id=obj_id_int,
                    class_name=state.class_map.get(cls_int, "unknown"),
                    bbox=BBox(x=x1, y=y1, width=x2 - x1, height=y2 - y1),
                    direction=direction,
                    confidence=conf_float,
                    risk=None,  # Track.risk 는 server.py 가 alerts 평가 후 집계해서 채움.
                    predicted_path=[],  # forklift 만 server.py 가 채움.
                    # "active" = 이번 frame YOLO 가 직접 검출 → frontend 가 실선 박스로 표시.
                    state="active",
                )
            )
            seen_ids.add(obj_id_int)
            # 다음 lost 분기에서 drift 거리 계산에 쓰일 마지막 활성 위치 캐시.
            # 이 값을 기준으로 Kalman 외삽이 얼마나 흘러갔는지 측정 (MAX_PREDICT_DRIFT_PX).
            state.last_seen_xy[obj_id_int] = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    # ════════════════════════════════════════════════════════════════════════
    # [2] lost_stracks — *이 frame 검출 안 됨* 이지만 Kalman 으로 위치 예측 중. "predict" 상태.
    # ════════════════════════════════════════════════════════════════════════
    # track_buffer (botsort.yaml = 60 frame, 30fps 기준 ~2초) 동안 유지.
    # 가림 (사람이 지나가는 동안 forklift 일시 미검출) 발생 시 ID 끊김 방지 목적.
    for lost in tracker.lost_stracks:
        # mean 없으면 Kalman state 자체가 없음 — 표시할 수 없음.
        # confirmed_ids 에 없으면 한 번도 신뢰 검출 안 된 트랙 — 표시 안 함 (오탐 가능성).
        if lost.mean is None or lost.track_id not in state.confirmed_ids:
            continue
        # 이미 [1] 분기에서 처리한 id 면 중복 방지 — skip.
        if lost.track_id in seen_ids:
            continue

        # Kalman state 그대로 사용 — BOTrack.mean[:4] = [cx, cy, w, h]
        cx_l, cy_l, w_l, h_l = (float(lost.mean[i]) for i in range(4))
        # mean[4], mean[5] = vx, vy.
        vx_l = float(lost.mean[4])
        vy_l = float(lost.mean[5])
        cls_l = int(lost.cls)

        # ── drift 거리 필터 (ADR 0004) ──────────────────────────────────
        # Kalman 외삽이 마지막 active 검출 위치에서 너무 멀어졌다면
        # "옛 속도로 흘러간 유령" 으로 판정 — predict 박스 그리지 않음.
        # 짧은 가림은 drift 가 작아서 통과 → 정상 박스 복원 효과 유지.
        # 0 이면 필터 비활성.
        if MAX_PREDICT_DRIFT_PX > 0:
            last = state.last_seen_xy.get(int(lost.track_id))
            if last is not None:
                dx = cx_l - last[0]
                dy = cy_l - last[1]
                drift_px = (dx * dx + dy * dy) ** 0.5
                if drift_px > MAX_PREDICT_DRIFT_PX:
                    continue

        tracks.append(
            Track(
                track_id=int(lost.track_id),
                class_name=state.class_map.get(cls_l, "unknown"),
                # bbox 좌상단 좌표는 cx, cy 에서 너비/높이 절반씩 빼서 계산.
                bbox=BBox(
                    x=cx_l - w_l / 2,
                    y=cy_l - h_l / 2,
                    width=w_l,
                    height=h_l,
                ),
                direction=Direction(vx=round(vx_l, 2), vy=round(vy_l, 2)),
                confidence=0.0,  # Lost — YOLO 검출 신뢰도 없음 (Kalman 만으로 추정).
                risk=None,
                predicted_path=[],
                # "predict" = 가림 등으로 검출 누락 + Kalman 외삽 중 → frontend 가 점선 박스로 표시.
                state="predict",
            )
        )

    return tracks
