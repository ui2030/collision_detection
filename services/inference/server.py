"""
File: services/inference/server.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
inference 컨테이너의 FastAPI 진입점. RTSP 스트림에서 프레임을 읽어 메모리에
보관하고, 외부에 MJPEG 스트림 + (예정) 배치 추론 endpoint 를 노출한다.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- backend 와 분리된 별개 컨테이너 — torch / ultralytics / opencv 같은 무거운
  ML deps 를 이쪽에만 격리. backend 는 가볍게 유지.
- 실시간 RTSP 입력을 지속적으로 읽으면서 동시에 HTTP / MJPEG 응답 — asyncio
  단일 이벤트 루프로 처리. background task (rtsp_loop) + 요청 핸들러가 같은
  메모리 (frame_slot) 를 공유.
- (예정) YOLO + DeepSORT 통합 후 위험도 계산까지 이 컨테이너에서 수행 →
  backend WebSocket 으로 결과 전달 (현재는 backend 의 더미가 대신).

어디에 쓰이는가 (Where)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/Dockerfile 의 CMD 가 이 파일의 `app` 객체를 uvicorn 으로 실행.
- docker-compose.yml: inference 서비스, 포트 8000.
- backend 의 INFERENCE_URL 환경변수가 이 서비스를 가리킴 (http://inference:8000).
- 브라우저: http://localhost:8000/stream.mjpg 로 라이브 영상 직접 확인 가능.

엔드포인트 목록
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GET  /health         컨테이너 헬스체크
GET  /stream.mjpg    실시간 MJPEG 영상 스트림 (browser <img src="..."> 로 직접 재생)
POST /infer          (stub) 영상 파일 경로를 받아 배치 분석 — 현재 빈 결과 반환

자동 생성:
GET  /docs           Swagger UI

또한 backend 의 /internal/ingest 로 매 프레임 DetectionFrame 을 push (outbound).

어떤 상황 (When — 런타임 흐름)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. uvicorn 시작 → lifespan startup →
     - asyncio.create_task(rtsp_loop())       (RTSP → frame_slot)
     - asyncio.create_task(backend_pusher())  (큐 → backend WS)
2. rtsp_loop 가 mock-camera (mediamtx) 의 RTSP 스트림에 연결 → 매 프레임:
     - jpeg 인코딩해서 frame_slot 에 저장 (MJPEG 용)
     - DetectionFrame (현재는 dummy track 1개) 만들어서 detection_queue 에 put
3. backend_pusher 가 detection_queue 에서 빼서 ws://backend/internal/ingest 로 send.
   연결 끊기면 RECONNECT_DELAY 후 재연결.
4. 외부에서 GET /stream.mjpg 요청 → mjpeg_generator 가 frame_slot 폴링하며
   multipart 응답으로 스트리밍
5. uvicorn 종료 → lifespan shutdown → rtsp_loop / backend_pusher task cancel +
   cv2.VideoCapture release.

사용법 (How — 로컬 실행)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
docker compose up inference  # 표준 — mock-camera 같이 띄워야 RTSP 연결 가능

확인:
  curl http://localhost:8000/health
  open http://localhost:8000/stream.mjpg   # 브라우저에서 영상 자동재생

설계 노트 — 단일 슬롯 패턴 (FrameSlot)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
큐가 아닌 단일 슬롯을 쓰는 이유:
- 라이브 스트리밍 시나리오 → 늦은 프레임은 가치 없음. 최신 프레임만 보면 됨.
- 큐 (deque, asyncio.Queue) 는 소비자가 느리면 메모리 폭발 위험.
- 슬롯 + version 카운터 → 소비자가 "내가 본 게 최신인가?" 비교만으로 새 프레임 감지.

Frame producer (rtsp_loop) 가 빠르고 consumer (mjpeg_generator) 가 느려도 메모리
부담 없음 — 늦은 consumer 는 그냥 중간 프레임을 건너뜀 (라이브 스트리밍 정상 동작).

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/Dockerfile  ← 빌드/실행 정의 (torch + ultralytics + opencv-headless)
- services/backend/main.py       ← INFERENCE_URL 로 이 서비스 호출 예정
- infra/mediamtx/                ← RTSP 소스 (mock-camera)
- docs/proposals/01-edge-load-reduction.md ← 추론 빈도/비용 설계

미구현 / TODO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- random risk_score 는 dummy — Phase 3 에서 진짜 YOLO 추론 + DeepSORT + 위험도 계산.
- /infer 엔드포인트 stub — 영상 파일 batch 분석 구현 필요 (backend POST /videos 와 연동).
- 다중 RTSP 소스 (다중 카메라) 지원 — 현재 단일 RTSP_URL 하드코딩.
- DetectionFrame 의 tracks 는 현재 1개 dummy. Phase 3 에서 실제 YOLO+DeepSORT 결과로 교체.
"""

import asyncio
import logging
import math
import os
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import websockets
import yaml
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from nonlinear import Predictor, make_predictor
from pydantic import BaseModel
from risk import evaluate_pair
from schemas import (
    BBox,
    CollisionAlert,
    DetectionFrame,
    Direction,
    FrameSize,
    PredictedPoint,
    Track,
)
from tracker import DEFAULT_CLASS_MAP, TrackerState, init_tracker, run_tracking
from websockets.exceptions import ConnectionClosed

# `docker logs` 에 INFO 레벨까지 보이게 명시 설정.
# uvicorn 은 access/error 만 자체 핸들러로 설정하고 application logger 는 손대지 않아서,
# basicConfig 없으면 root logger 가 WARNING 이상만 통과 → logger.info(...) 출력이 묵음 처리됨.
# LOG_LEVEL env 로 런타임 조정 (docker-compose.yml 에서 주입).
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)

logger = logging.getLogger(__name__)

# ── 설정 ──────────────────────────────────────────────────────────────────

# 연결 실패 시 재시도 간격 (초). 너무 짧으면 reconnect 폭주, 너무 길면 복구 지연.
# env 로 튜닝 가능 — docker-compose.yml 또는 .env 에서 RECONNECT_DELAY=N.
RECONNECT_DELAY = int(os.getenv("RECONNECT_DELAY", "3"))

# MJPEG generator 가 frame_slot 을 폴링하는 주기 (Hz).
# 30 = 33ms 간격. 영상 fps 와 비슷하게 맞추면 끊김 없이 스무스.
# 브라우저 부담 ↑ 시 15 로 낮추면 화면 깨짐 완화 (CPU 효과는 작음).
# env 로 튜닝 가능 — STREAM_POLL_HZ=15 같이.
STREAM_POLL_HZ = int(os.getenv("STREAM_POLL_HZ", "30"))

# backend ingest endpoint. docker-compose 가 BACKEND_WS_URL 환경변수로 주입.
# 컨테이너 내부 DNS 로 서비스명(backend) 해석. 호스트에서 직접 실행 시
# ws://localhost:8080/internal/ingest 로 변경 필요 (default 가 그것).
BACKEND_WS_URL = os.getenv("BACKEND_WS_URL", "ws://localhost:8080/internal/ingest")


def _env_bool(name: str, default: bool) -> bool:
    """환경변수 boolean 값 변환."""

    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() == "true"


# RTSP loop 실행 여부.
ENABLE_RTSP_LOOP = _env_bool("ENABLE_RTSP_LOOP", True)

# backend push loop 실행 여부.
ENABLE_BACKEND_PUSH = _env_bool("ENABLE_BACKEND_PUSH", True)

# 모델 로드 제어값. 실제 모델 로드 단계에서 사용.
ENABLE_MODEL_LOAD = _env_bool("ENABLE_MODEL_LOAD", True)

# 실추론 사용 여부. False (기본) = dummy DetectionFrame 사용 — backwards compat.
# True 로 설정 + MODEL_PATH 가 존재하면 YOLO+BoT-SORT 실추론 사용.
# 모델 파일 없으면 자동으로 dummy fallback (warning 로그).
USE_REAL_INFERENCE = _env_bool("USE_REAL_INFERENCE", False)

# 학습된 YOLO 모델 (best.pt) 경로. 컨테이너 기준 /app/models/.
# docker-compose.yml 이 host 의 ./models → 컨테이너 /app/models 로 마운트.
MODEL_PATH = os.getenv("MODEL_PATH", "/app/models/forklift_v1.pt")

# 영상 fps — predicted_path 의 frame_offset 계산용.
# 실 카메라 fps 는 환경 의존. mock-camera 기준 30 으로 기본값 설정.
# 향후 cv2.VideoCapture.get(cv2.CAP_PROP_FPS) 로 자동 감지 가능.
MOCK_VIDEO_FPS = int(os.getenv("MOCK_VIDEO_FPS", "30"))

# 미래 위치 예측기 선택. "linear" = 기존 직선 외삽 (default, 동작 변경 0).
# "imm" = IMM 비선형 예측 (commit 2 에서 추가). 운영 중 사고 시 linear 로 즉시 롤백 가능.
# nonlinear 패키지의 factory 가 미지원 이름이면 ValueError → 환경변수 오타 즉시 발견.
PREDICTOR_NAME = os.getenv("PREDICTOR", "linear")
PREDICTOR: Predictor = make_predictor(PREDICTOR_NAME)
logger.info("Predictor = %s (%s)", PREDICTOR_NAME, type(PREDICTOR).__name__)

# DetectionFrame 큐 사이즈. 라이브 스트리밍 정책 — 가득 차면 새 프레임은 drop
# (최신 정보가 오래된 정보보다 가치 있음). 너무 작으면 burst 시 잦은 drop.
DETECTION_QUEUE_MAXSIZE = 50

# inference 가 backend 로 송출하는 빈도 (Hz). 30fps RTSP 에서 매 프레임 보내면
# 30 메시지/초 — frontend 가 부담스럽고 검증 가독성도 나쁨. 1/N 샘플링.
# 30fps 에서 PUSH_EVERY_N_FRAMES=2 → 15 메시지/초.
# CPU 부담 ↑ 시 4 (7.5Hz) 또는 6 (5Hz) 로 올려 절충. env 로 즉시 튜닝:
#   PUSH_EVERY_N_FRAMES=4 docker compose up -d --force-recreate inference
# (이전 6 = 5 msg/sec 였는데 박스 이동이 시각적으로 끊겨 보여 2 로 낮춤.)
PUSH_EVERY_N_FRAMES = int(os.getenv("PUSH_EVERY_N_FRAMES", "2"))

# 더미 DetectionFrame 의 영상 해상도 — frontend App.tsx 의 VIDEO_WIDTH/HEIGHT 와 일치 필요.
# 일치 안 하면 박스가 영상 위가 아닌 엉뚱한 위치에 그려짐.
DUMMY_VIDEO_WIDTH = 1280
DUMMY_VIDEO_HEIGHT = 720


# ── FrameSlot — RTSP 루프와 MJPEG 핸들러가 공유하는 메모리 ───────────────


@dataclass
class FrameSlot:
    """단일 슬롯 최신 프레임 저장소.

    역할:
        - rtsp_loop (producer) 가 매 프레임 jpeg 인코딩 후 여기에 덮어씀.
        - mjpeg_generator (consumer) 가 version 비교로 새 프레임 감지 후 송출.

    왜 단일 슬롯인가:
        - 라이브 스트리밍은 "최신만" 의미 있음. 오래된 프레임 보낼 가치 X.
        - 큐를 쓰면 consumer 가 느릴 때 메모리 폭발 위험.
        - version 카운터로 "이 프레임 이미 봤음?" 만 체크 → O(1) 추적.

    동시성:
        - asyncio 단일 이벤트 루프라 race condition 없음.
        - 멀티스레드/프로세스 환경이면 lock 또는 atomic 변수 필요.
    """

    jpeg: bytes | None = None  # 최신 프레임의 JPEG 바이트. None = 아직 첫 프레임 안 들어옴.
    version: int = 0  # 매 프레임마다 +1. consumer 가 새 프레임 감지에 사용.


@dataclass(frozen=True)
class CameraConfig:
    """카메라 1대의 정적 설정 (inference_cameras.yaml 에서 1회 로드).

    런타임 상태 (FrameSlot / ring buffer / EpisodeState / TrackerState) 는 별도
    dict 로 유지 — 이 dataclass 는 *불변 설정* 만 담는다.

    Fields:
        cam_id: 카메라 식별자 ("cam-01", "cam-02"). frontend / DB / 로그 통일.
        source: 영상 출처. RTSP URL ("rtsp://...") 또는 mp4 파일 경로 ("/video/...").
            rtsp_loop 가 prefix 로 자동 감지 — mp4 면 파일 끝에서 자동 loop seek.
        model_path: 카메라별 YOLO 가중치 (.pt) 파일 경로.
        class_map: 모델 native class index → 표준 라벨 (str) 매핑.
            모델마다 학습 시 클래스 순서 달라서 카메라별로 따로 지정.
        conf: YOLO 검출 confidence 임계값. None 이면 tracker.py 의 DETECT_CONF (0.1) 사용.
            승보형 학습 권장: forklift_v1.pt=0.3, yolo11n.pt=0.72 (COCO 는 보수적).
        iou: NMS IoU 임계값. None 이면 tracker.py 의 DETECT_IOU (0.45) 사용.
            승보형 학습 권장: forklift_v1.pt=0.03 (가까운 객체 별개로), yolo11n.pt=0.4.

    미래 동적 카메라 추가:
        지금은 yaml 1회 로드 (앱 시작 시점 고정). 미래에 "CCTV 추가" 버튼 + POST
        /api/cameras endpoint 도입 시, 이 dataclass 그대로 받아서 CAMERA_CONFIGS
        dict 에 추가하면 됨. 모든 카메라 dict 가 mutable 이라 동적 추가 친화적.
    """

    cam_id: str
    source: str
    model_path: str
    class_map: dict[int, str] = field(default_factory=lambda: dict(DEFAULT_CLASS_MAP))
    conf: float | None = None
    iou: float | None = None


# inference_cameras.yaml 경로.
# Dockerfile 이 services/inference/ 전체를 /app/svc/ 로 COPY 하므로 yaml 도 거기에 들어감.
# docker-compose volume mount 가 호스트 yaml 을 같은 경로에 덮어씌움 (호스트 수정 즉시 반영).
# env override 가능 — 다른 yaml 로 테스트하고 싶을 때.
CAMERAS_YAML_PATH = Path(os.getenv("CAMERAS_YAML", "/app/svc/inference_cameras.yaml"))


def _load_cameras_yaml(path: Path) -> tuple[dict[str, CameraConfig], str | None]:
    """inference_cameras.yaml 읽어서 (CAMERA_CONFIGS, active_cam_id) 반환.

    Returns:
        configs: {cam_id: CameraConfig} dict
        active_cam_id: yaml 의 active_cam_id 필드. None 이면 모든 카메라 추론.

    yaml 파일 없거나 비어있으면 빈 dict + None 반환 (rtsp_loop 가 skip).
    잘못된 형식이면 yaml.YAMLError 또는 KeyError 발생 — fail-fast (시작 시점에 발견).
    """
    if not path.exists():
        logger.warning("inference_cameras.yaml 없음 (%s) — 카메라 0 대로 시작", path)
        return {}, None

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    configs: dict[str, CameraConfig] = {}
    for cam in data.get("cameras", []):
        # yaml dict 의 key 는 int 로 파싱됨 (예: 0, 7) — Python dict 그대로 사용.
        # 다만 명시적으로 int 변환 — 누가 yaml 에 "0" 같이 문자열로 적어도 동작.
        class_map = {int(k): str(v) for k, v in cam.get("class_map", {}).items()}
        # conf/iou 는 yaml 미지정 시 None → tracker.py 의 DETECT_CONF / DETECT_IOU default 사용.
        # 숫자형으로 강제 변환 (yaml 에 "0.3" 처럼 문자열로 적혀도 동작).
        conf_raw = cam.get("conf")
        iou_raw = cam.get("iou")
        cfg = CameraConfig(
            cam_id=cam["cam_id"],
            source=cam["source"],
            model_path=cam["model_path"],
            class_map=class_map if class_map else dict(DEFAULT_CLASS_MAP),
            conf=float(conf_raw) if conf_raw is not None else None,
            iou=float(iou_raw) if iou_raw is not None else None,
        )
        configs[cfg.cam_id] = cfg

    active = data.get("active_cam_id")
    if active:
        active = str(active)  # int 로 적혔어도 string 으로 통일

    return configs, active


# {cam_id: CameraConfig} — 컨테이너 시작 시 1회 로드. mutable (미래 동적 추가 친화).
# active_cam_id 는 yaml 의 default → env (ACTIVE_CAM_ID) override 가능.
CAMERA_CONFIGS, _yaml_active_cam_id = _load_cameras_yaml(CAMERAS_YAML_PATH)

# env override 가 있으면 그것 우선, 없으면 yaml 의 active_cam_id.
# 빈 문자열 ("") 도 None 으로 처리 — "모든 카메라 추론" 의미.
ACTIVE_CAM_ID: str | None = os.getenv("ACTIVE_CAM_ID") or _yaml_active_cam_id or None
if ACTIVE_CAM_ID and ACTIVE_CAM_ID not in CAMERA_CONFIGS:
    logger.warning(
        "ACTIVE_CAM_ID=%s 가 CAMERA_CONFIGS 에 없음 — None (모든 카메라 추론) 으로 fallback",
        ACTIVE_CAM_ID,
    )
    ACTIVE_CAM_ID = None

for _cfg in CAMERA_CONFIGS.values():
    logger.info(
        "[cam %s] source=%s model=%s classes=%s conf=%s iou=%s",
        _cfg.cam_id,
        _cfg.source,
        _cfg.model_path,
        _cfg.class_map,
        _cfg.conf if _cfg.conf is not None else "(default)",
        _cfg.iou if _cfg.iou is not None else "(default)",
    )
logger.info(
    "ACTIVE_CAM_ID = %s (%s)",
    ACTIVE_CAM_ID,
    "모든 카메라 추론" if ACTIVE_CAM_ID is None else f"{ACTIVE_CAM_ID} 만 추론",
)

# {cam_id: FrameSlot} — 카메라마다 독립 슬롯.
CAMERA_SLOTS: dict[str, FrameSlot] = {cam_id: FrameSlot() for cam_id in CAMERA_CONFIGS}

# ring buffer 크기 — 이벤트 발생 직전 N초치 추론 결과를 보관.
# PUSH_EVERY_N_FRAMES=6, 30fps → 5 프레임/초. RING_BUFFER_SEC=10 → maxlen=50.
RING_BUFFER_SEC = int(os.getenv("RING_BUFFER_SEC", "10"))
_RING_MAXLEN = max(1, RING_BUFFER_SEC * 30 // PUSH_EVERY_N_FRAMES)

# {cam_id: deque} — 카메라마다 독립 ring buffer. 꽉 차면 가장 오래된 프레임 자동 제거.
CAMERA_RING_BUFFERS: dict[str, deque] = {
    cam_id: deque(maxlen=_RING_MAXLEN) for cam_id in CAMERA_CONFIGS
}

# ── 충돌 에피소드 감지 파라미터 ───────────────────────────────────────────
#
# [왜 ON/OFF 임계값을 따로 두나?]
# 단일 임계값(예: 0.5)만 쓰면 risk 가 경계 근처(0.49 ↔ 0.51)를 오갈 때
# "시작→종료→시작→종료"가 수십 번 반복된다 (chattering).
# ON(0.6)은 높게, OFF(0.3)은 낮게 분리하면 → 한번 켜지면 확실히 낮아질 때만 꺼진다.
#
# [ring_buffer는 언제 저장하나?]
# 에피소드가 끝날 때(risk < OFF 임계값) 한 번만 저장한다.
# 이유: 끝날 때 저장하면 ring_buffer 안에 "충돌 직전 → 충돌 순간 → 충돌 후 잠깐"이
# 모두 담긴다. 시작 시점에 저장하면 충돌 후 데이터가 빠진다.
#
# [merge_gap이란?]
# risk 가 잠깐 낮아졌다가 5초 안에 다시 높아지면 같은 사고로 간주한다.
# 예: 지게차가 충돌 직후 0.5초 멈췄다가 다시 접근 → 별개 사고가 아니라 동일 사고.
# 5초가 지나고 나서 또 높아지면 → 새로운 사고 에피소드로 기록한다.
#
# 동작 흐름 예시 (기본값 기준):
#   risk 0.0  →  에피소드 없음, ring_buffer 계속 롤링(최신 10초치 유지)
#   risk 0.7  →  ON(0.6) 초과 → 에피소드 시작
#   risk 0.55 →  OFF(0.3) 이상 → 에피소드 유지, 저장 안 함
#   risk 0.2  →  OFF 미만 → 에피소드 종료 → ring_buffer(10초치) DB 저장
#   3초 후 risk 0.7 →  merge_gap(5초) 이내 → 동일 사고로 간주, 새 에피소드 시작 안 함
#   10초 후 risk 0.7 → merge_gap 초과 → 새 에피소드 시작, 다음 종료 시 또 저장
ALERT_THRESHOLD_ON = float(os.getenv("ALERT_THRESHOLD_ON", "0.6"))
ALERT_THRESHOLD_OFF = float(os.getenv("ALERT_THRESHOLD_OFF", "0.3"))
EPISODE_MERGE_GAP_SEC = float(os.getenv("EPISODE_MERGE_GAP_SEC", "5.0"))

# 충돌 트랙의 predict 박스 잔상 차단 임계값.
# 한 번이라도 risk ≥ 이 값 넘은 트랙이 검출 누락되면 그 트랙의 predict (점선 박스) 를
# frontend 로 emit 안 함. "충돌 후 유령 박스 떠다니는" 시각 노이즈 차단.
#
# 1.0 (기본) — risk == 1.0 (충돌 확정, PROX_DANGER_RATIO 미만) 인 트랙만 잔상 차단.
#   일반 경고 (0.6~0.99) 트랙은 잔상 그대로 유지 (가림 복원 효과 살림).
# 1.01 — 사실상 비활성 (risk 최대 1.0 이라 어떤 트랙도 못 넘음 → 기존 동작 그대로).
# 0.9 — 충돌 직전까지 포함해서 차단 (더 적극적).
# 0.6 — alert 발생한 모든 트랙의 predict 박스 차단 (가장 적극적).
HIGH_RISK_HIDE_THRESHOLD = float(os.getenv("HIGH_RISK_HIDE_THRESHOLD", "1.0"))


@dataclass
class EpisodeState:
    """카메라 1대의 충돌 에피소드 상태.

    is_active: 현재 충돌 에피소드가 진행 중인지 여부.
    last_alert_ts: 마지막 alert 프레임의 unix 시각(초).
        - 에피소드 진행 중에는 매 alert 프레임마다 갱신.
        - 에피소드 종료 시 종료 시각으로 고정 → 다음 에피소드 시작 시 merge_gap 계산에 사용.
    episode_id: 현재(또는 직전) 에피소드의 UUID.
        - 에피소드 시작 시 새 UUID 생성 → 종료 직후 프레임까지 같은 ID 사용.
        - 에피소드에 속하는 모든 CollisionEvent 가 같은 ID → DB 에서 GROUP BY 가능.
        - 에피소드가 없을 때는 빈 문자열.
    """

    is_active: bool = False
    last_alert_ts: float = 0.0
    episode_id: str = field(default_factory=str)


# {cam_id: EpisodeState} — 카메라마다 독립 에피소드 추적.
CAMERA_EPISODE_STATES: dict[str, EpisodeState] = {
    cam_id: EpisodeState() for cam_id in CAMERA_CONFIGS
}

# {cam_id: TrackerState | None} — 카메라마다 독립 추적 상태 (YOLO 모델 + 화이트리스트).
# 빈 dict 로 시작 — _get_or_init_tracker() 가 첫 호출 시 lazy 초기화.
# None 캐싱 = init 실패 (모델 없음 등). 컨테이너 재시작까지 dummy 로 fallback.
CAMERA_TRACKERS: dict[str, TrackerState | None] = {}

# DetectionFrame JSON 큐 — producer: rtsp_loop, consumer: backend_pusher.
# bounded → 가득 차면 put_nowait 가 QueueFull 발생 → producer 가 drop 결정.
# 라이브 스트리밍에선 "최신만 가치" — 큐가 쌓인다는 건 backend 가 안 받는다는 뜻
# → drop 하고 다음 프레임으로 넘어가는 게 맞음 (메모리 폭발 방지).
detection_queue: asyncio.Queue[str] = asyncio.Queue(maxsize=DETECTION_QUEUE_MAXSIZE)


# ════════════════════════════════════════════════════════════════════════════
# 실추론 (Phase 3) — YOLO + BoT-SORT 경로
# ════════════════════════════════════════════════════════════════════════════
#
# 이 섹션의 역할
# ────────────────────────────────────────────────────────────────────────────
# rtsp_loop 가 매 N 프레임마다 호출하는 _build_detection_frame() 의 실추론 분기.
# 다음 3개 함수가 핵심:
#
#   1) _get_or_init_tracker(cam_id)
#      카메라별로 YOLO 모델을 처음 1회만 메모리에 로드 (lazy init).
#      모델 파일이 없으면 None 반환 → 호출자가 dummy 로 fallback.
#
#   2) _build_real_detection_frame(frame, frame_id, state)
#      실제 frame (cv2 ndarray) 받아서 추적 결과(Track 리스트)로 DetectionFrame 생성.
#      forklift 트랙엔 미래 위치 (predicted_path) 까지 채움.
#
#   3) _build_detection_frame(frame, frame_id, cam_id)
#      위 두 함수와 dummy 사이의 분기 게이트. rtsp_loop 가 이것만 호출.
#      USE_REAL_INFERENCE=false → 즉시 dummy.
#      USE_REAL_INFERENCE=true  → real 시도, 실패 시 dummy.
#
# 왜 이런 구조인가
# ────────────────────────────────────────────────────────────────────────────
# - 점진적 도입: 기본 False 라 모델 없는 환경에서도 컨테이너 정상 기동
#   (개발/CI 환경에서 모델 가중치 안 받아도 작업 가능).
# - 카메라별 격리: confirmed_ids 화이트리스트가 카메라마다 독립 (한 카메라의
#   잘못된 검출이 다른 카메라 추적을 오염시키지 않음).
# - 실패 격리: 한 프레임 추론 실패가 rtsp_loop 전체 중단으로 이어지지 않음
#   (try/except 로 잡고 dummy fallback).
# ════════════════════════════════════════════════════════════════════════════


def _get_or_init_tracker(cam_id: str) -> TrackerState | None:
    """카메라별 TrackerState 를 lazy 가져오기/초기화.

    "Lazy" 는 "필요할 때 처음 1회만 만들어 둔다" 패턴이다.
    - 매번 새로 만들면 비용 큼 (YOLO 가중치 ~1-3초 로딩)
    - 앱 시작 시점에 미리 만들면 모델 없을 때 컨테이너 자체가 안 뜸 → fragile
    - 대신 첫 추론 시점에 만들고 결과를 dict 에 저장
      → 두 번째 호출부터는 dict lookup (O(1)) 으로 즉시 반환

    반환 의미:
    - TrackerState 객체 = 성공. 호출자가 run_tracking() 에 그대로 사용.
    - None             = 실패 또는 모델 미존재. 호출자가 dummy 로 fallback.

    실패 시 None 을 "캐싱" 하는 이유:
    - 모델 없는 환경에서 매 프레임 init_tracker 시도하면 매번 warning 로그 폭주
    - "한 번 시도해봤더니 안 되더라" 정보를 dict 에 None 으로 기록
    - 다음 호출부터는 if cam_id in CAMERA_TRACKERS 가 True 라 즉시 None 반환
    - 재시도하려면 컨테이너 재시작 (CAMERA_TRACKERS 가 휘발성 메모리 dict)
    """
    # ── 1) 캐시 확인 ─────────────────────────────────────────────────────
    # dict 에 키가 있으면 이전에 시도했다는 뜻. 성공이든 실패든 결과 그대로 반환.
    # 중요: `in` 으로 키 존재만 체크 — value 가 None 이어도 "이미 시도함" 의미라
    # 다시 init_tracker 호출하지 않는다.
    if cam_id in CAMERA_TRACKERS:
        return CAMERA_TRACKERS[cam_id]

    # ── 2) CameraConfig 조회 — cam_id 별 model_path + class_map 가져오기 ───
    # inference_cameras.yaml 에 정의된 cam_id 만 통과. 없으면 (예: 잘못된 cam_id)
    # 처리 불가 → None 캐싱하고 dummy 로 fallback.
    config = CAMERA_CONFIGS.get(cam_id)
    if config is None:
        logger.warning(
            "[cam %s] CameraConfig 없음 — inference_cameras.yaml 확인 필요. dummy fallback.",
            cam_id,
        )
        CAMERA_TRACKERS[cam_id] = None
        return None

    # ── 3) 처음 호출 — YOLO 모델 로드 시도 ───────────────────────────────
    # init_tracker 는 tracker.py 에 정의돼 있다.
    # 내부에서 Path(model_path).exists() 체크 + YOLO(...) 생성자 호출.
    # class_map 도 같이 넘겨서 카메라별 다른 모델의 클래스 인덱스 차이 흡수.
    try:
        state = init_tracker(
            Path(config.model_path),
            class_map=config.class_map,
            conf=config.conf,
            iou=config.iou,
        )
    except (FileNotFoundError, ImportError, RuntimeError) as e:
        # ── 4) 실패 — 3 가지 원인 케이스 ─────────────────────────────────
        #   FileNotFoundError: model_path 위치에 .pt 없음 (가장 흔함 — 초기 셋업)
        #   ImportError:       ultralytics 패키지가 컨테이너에 없음 (deps 누락)
        #   RuntimeError:      torch 디바이스 초기화 실패 (CUDA 환경 문제)
        # 세 가지 모두 "이 환경에선 실추론 불가" 의 동일한 결말 → 같은 처리.
        logger.warning(
            "[cam %s] tracker 초기화 실패 (%s: %s) — dummy 로 fallback",
            cam_id,
            type(e).__name__,  # 'FileNotFoundError' 같은 짧은 클래스 이름
            e,  # 실제 에러 메시지 (어느 경로가 없는지 등)
        )
        # 실패도 캐싱 — 다음 호출 시 위 if 분기에서 즉시 None 반환됨
        CAMERA_TRACKERS[cam_id] = None
        return None

    # ── 5) 성공 — state 캐시에 저장하고 반환 ─────────────────────────────
    CAMERA_TRACKERS[cam_id] = state
    logger.info(
        "[cam %s] TrackerState 초기화 완료 (model=%s, classes=%s)",
        cam_id,
        config.model_path,
        config.class_map,
    )
    return state


def _build_real_detection_frame(
    frame,
    frame_id: int,
    cam_id: str,
    frame_w: int,
    frame_h: int,
    state: TrackerState,
) -> DetectionFrame:
    """실 YOLO+BoT-SORT 추론 결과로 DetectionFrame 생성.

    호출 흐름:
        rtsp_loop 의 frame (cv2 ndarray, BGR)
            → run_tracking(frame, state)              [tracker.py]
            → list[Track]  (track_id / bbox / direction / confidence)
            → forklift 트랙만 compute_predicted_path()  [extrapolation.py]
            → DetectionFrame 패키징

    왜 forklift 만 predicted_path 채우나
    ────────────────────────────────────────────────────────────────────────
    1) 위험 주체가 forklift 이라 frontend 가 forklift 의 미래 경로만 강조 표시
    2) person 까지 외삽하면 화면이 점선으로 가득 차서 가독성 ↓
    3) 추후 person 의 예측이 필요하면 (예: 보행자도 alarm) 이 조건 풀면 됨

    충돌 위험 (CollisionAlert)
    ────────────────────────────────────────────────────────────────────────
    forklift 가 한 쪽 이상 포함된 트랙 쌍만 risk.evaluate_pair() 로 평가.
    이유: 미션 게이트 (docs/proposals/10) — forklift 가 위험 주체. person↔person
    쌍은 미션상 의미 없음 (작업장 보행자 끼리의 단순 근접은 알림 가치 ↓).

    미구현 (다음 PR 에서 추가)
    ────────────────────────────────────────────────────────────────────────
    - Track.risk (현재 None) — 트랙 단위 위험 점수. alert 와 별개로 트랙에
      "이 트랙이 위험 상태" 색상 매핑하려면 필요.
    - prediction_confidence — IMM covariance trace 로 채우기 (PR 4).
    - dummy 경로의 Hysteresis / episode 로직과 정합 — 실추론 alerts 도 같은
      메커니즘으로 episode 시작/종료 판단해야 함.
    """
    # 1) YOLO + BoT-SORT 한 프레임 처리 — 무거운 작업이지만 GIL 안에서 sync.
    #    rtsp_loop 의 다른 asyncio task (mjpeg_generator 등) 를 잠시 막을 수 있음.
    #    향후 asyncio.to_thread 로 분리 검토 (현재는 30fps mock 이라 OK).
    tracks = run_tracking(frame, state)

    # 2) forklift 트랙에 predicted_path 채우기 — 위험 주체만 선별
    for track in tracks:
        # direction is None: 트랙 첫 등장 (Kalman vx/vy 미수렴) → 외삽 불가
        if track.class_name == "forklift" and track.direction is not None:
            # BBox 는 좌상단(x,y) + width/height 형태 → 중심 좌표 계산
            cx = track.bbox.x + track.bbox.width / 2
            cy = track.bbox.y + track.bbox.height / 2
            # 모듈 레벨 PREDICTOR (linear / imm) 가 동일 인터페이스로 미래 위치 반환.
            # stateful 구현(IMM, commit 2)은 track_id 로 객체별 EKF 상태를 관리 — 인터페이스 동일.
            # PREDICTOR=linear (기본) 경로에선 LinearPredictor → compute_predicted_path 위임 → 동작 변경 0.
            # Pydantic 모델 mutable 이라 in-place 대입 가능.
            track.predicted_path = PREDICTOR.predict(
                track_id=track.track_id,
                cx=cx,
                cy=cy,
                vx=track.direction.vx,
                vy=track.direction.vy,
                fps=MOCK_VIDEO_FPS,
            )

    # 3) 충돌 위험 평가 — forklift 가 한 쪽 이상 포함된 쌍만 검사 (위 docstring 참고).
    #    O(N²) 이지만 작업장 환경에서 N (트랙 수) 는 보통 < 10 이라 무시 가능.
    alerts: list[CollisionAlert] = []
    for i, t1 in enumerate(tracks):
        for t2 in tracks[i + 1 :]:
            if t1.class_name != "forklift" and t2.class_name != "forklift":
                continue
            alert = evaluate_pair(t1, t2, fps=MOCK_VIDEO_FPS)
            if alert is not None:
                alerts.append(alert)

    # 4) Track.risk 집계 — alert.risk 의 *트랙별 max*. 트랙 단위 위험도 노출.
    #    frontend 가 bbox 색상 분기 (안전/주의/위험) 에 사용.
    #    예: forklift 가 person A 와 risk=0.9, person B 와 risk=0.7 alert
    #        → forklift.risk = 0.9 (둘 중 더 큰 값).
    #    alert 한 번도 없는 트랙은 risk=None 유지 (기본값).
    track_max_risk: dict[int, float] = {}
    for alert in alerts:
        for tid in alert.track_ids:
            track_max_risk[tid] = max(track_max_risk.get(tid, 0.0), alert.risk)
    for track in tracks:
        if track.track_id in track_max_risk:
            track.risk = round(track_max_risk[track.track_id], 4)

    # 5) 충돌 임계 넘은 트랙 영구 등록 — risk ≥ HIGH_RISK_HIDE_THRESHOLD 였던 track_id 기억
    #    이 set 은 컨테이너 lifetime 동안 누적 (재시작 시 초기화).
    for track in tracks:
        if track.risk is not None and track.risk >= HIGH_RISK_HIDE_THRESHOLD:
            state.high_risk_ids.add(track.track_id)

    # 6) 고위험 트랙의 predict 잔상 차단 — 충돌 발생한 트랙이 검출 누락되면
    #    BoT-SORT 가 predict (점선 박스) 로 보내는데 그게 frontend 에서 "유령처럼 떠다님".
    #    state="active" 트랙은 그대로 유지 (검출 중인 거니까), state="predict" 만 필터.
    #    일반 트랙 (risk 안 넘은) 의 predict 잔상은 그대로 — 잠깐 가림 복원 효과 유지.
    tracks = [t for t in tracks if not (t.state == "predict" and t.track_id in state.high_risk_ids)]

    # 7) DetectionFrame 패키징 — backend 가 받는 WebSocket 메시지 모양
    return DetectionFrame(
        cam_id=cam_id,
        frame_id=frame_id,
        timestamp=int(time.time() * 1000),  # epoch milliseconds (스키마 약속)
        frame_size=FrameSize(w=frame_w, h=frame_h),
        tracks=tracks,
        alerts=alerts,
    )


def _build_detection_frame(
    frame, frame_id: int, cam_id: str, frame_w: int, frame_h: int
) -> DetectionFrame:
    """USE_REAL_INFERENCE 플래그에 따라 real / dummy 경로 분기.

    rtsp_loop 가 매 N 프레임마다 이 함수만 호출 — real/dummy 선택 로직을
    여기에 모아두면 rtsp_loop 코드는 변경 없이 깔끔하게 유지된다.

    동작 흐름 (3-way fallback)
    ────────────────────────────────────────────────────────────────────────
        USE_REAL_INFERENCE=False
            → 즉시 dummy (모델 로드 시도조차 안 함)

        USE_REAL_INFERENCE=True, but tracker init 실패 (모델 없음 등)
            → _get_or_init_tracker 가 None 반환 → dummy

        USE_REAL_INFERENCE=True, tracker OK, 추론 중 예외
            → except 절이 잡아서 logger.exception 으로 stack trace 남김
            → dummy fallback (한 프레임 실패가 rtsp_loop 전체 중단 X)

    중요: dummy fallback 시 frame_id 만 사용 — 영상 frame 무시.
    실제 화면과 dummy 트랙 위치가 안 맞아 보일 수 있지만, 데이터 파이프라인
    검증이 목적이라 의도된 트레이드오프.
    """
    if USE_REAL_INFERENCE:
        state = _get_or_init_tracker(cam_id)
        if state is not None:
            try:
                return _build_real_detection_frame(frame, frame_id, cam_id, frame_w, frame_h, state)
            except Exception as e:  # noqa: BLE001 — 광범위 catch 의도: task 격리
                # logger.exception = ERROR 레벨 + 자동으로 stack trace 첨부
                # (logger.error 와 달리 traceback 까지 로그에 포함)
                logger.exception("[cam %s] 실추론 실패: %s — dummy fallback", cam_id, e)
    return _build_dummy_detection_frame(frame_id, cam_id, frame_w, frame_h)


# ── 더미 DetectionFrame 생성 (실추론 비활성/실패 시 fallback) ──────────────


def _build_dummy_detection_frame(
    frame_id: int, cam_id: str, frame_w: int, frame_h: int
) -> DetectionFrame:
    """frame_id 를 받아 시각적으로 움직이는 dummy DetectionFrame 생성.

    트랙 2개가 서로 반대 방향으로 천천히 이동하다 중앙 부근에서 만나면
    CollisionAlert 를 발생시킨다. backend 파이프라인 전체(inference→backend→DB→frontend)
    를 검증하기 위한 더미 데이터.

    cycle 600 frame = PUSH_EVERY_N_FRAMES(6) 기준 약 20 초. 느리게 설정해 시각적으로
    박스 이동이 잘 보이도록 했다.
    """
    # cycle 600 = 30fps 기준 20 초. 한 바퀴 도는 데 20 초.
    cycle = frame_id % 600

    # track 1: 좌→우 이동
    cx1 = int((cycle / 600) * DUMMY_VIDEO_WIDTH)
    cy1 = DUMMY_VIDEO_HEIGHT // 3 + int(30 * math.sin(frame_id / 60))
    vx1 = DUMMY_VIDEO_WIDTH / 600

    # track 2: 우→좌 이동 (역방향)
    cx2 = DUMMY_VIDEO_WIDTH - cx1
    cy2 = (DUMMY_VIDEO_HEIGHT * 2) // 3 + int(30 * math.sin(frame_id / 60 + math.pi))
    vx2 = -vx1

    half = 35

    t1 = Track(
        track_id=1,
        class_name="forklift",
        bbox=BBox(
            x=float(cx1 - half), y=float(cy1 - half), width=float(half * 2), height=float(half * 2)
        ),
        direction=Direction(vx=round(vx1, 2), vy=round(0.5 * math.cos(frame_id / 60), 2)),
        confidence=0.91,
        risk=None,
        predicted_path=[],
    )
    t2 = Track(
        track_id=2,
        class_name="person",
        bbox=BBox(
            x=float(cx2 - half), y=float(cy2 - half), width=float(half * 2), height=float(half * 2)
        ),
        direction=Direction(vx=round(vx2, 2), vy=round(-0.5 * math.cos(frame_id / 60), 2)),
        confidence=0.89,
        risk=None,
        predicted_path=[],
    )

    # 두 트랙 중심 거리 기반 근접 경고
    dist = math.hypot(cx1 - cx2, cy1 - cy2)
    threshold = 250.0
    alerts: list[CollisionAlert] = []
    if dist < threshold:
        pair_risk = round(1.0 - dist / threshold, 3)
        ttc = round(dist / max(abs(vx1) + abs(vx2), 0.1), 1)
        alerts.append(
            CollisionAlert(
                track_ids=(1, 2),
                risk=pair_risk,
                reason="proximity",
                ttc_seconds=ttc if ttc < 30 else None,
                predicted_point=PredictedPoint(
                    x=round((cx1 + cx2) / 2, 1),
                    y=round((cy1 + cy2) / 2, 1),
                    frame_offset=max(1, int(ttc)),
                ),
            )
        )

    return DetectionFrame(
        cam_id=cam_id,
        frame_id=frame_id,
        timestamp=int(time.time() * 1000),
        frame_size=FrameSize(w=frame_w, h=frame_h),
        tracks=[t1, t2],
        alerts=alerts,
    )


# ── 백그라운드 task ─────────────────────────────────────────────────────


async def backend_pusher() -> None:
    """detection_queue 에서 DetectionFrame JSON 꺼내 backend WS 로 push.

    동작:
        1. ws://backend:8080/internal/ingest 에 WS 연결 시도
        2. 연결 성공 시 큐에서 무한히 빼서 send_text
        3. 연결 끊김/거부 시 RECONNECT_DELAY 후 재시도

    재연결 전략:
        - 단순 고정 delay. exponential backoff 미적용 — backend 가 곧 다시 뜰 거라 가정.
        - production 에선 1초 → 2 → 4 → 최대 30 같은 backoff 권장. 우선 단순.

    큐 비어있을 때:
        asyncio.Queue.get() 은 비어있으면 await — busy loop 안 됨. backend 죽었을
        때 다음 프레임이 큐에 들어와도 send 가 실패하면 끊김 감지 → 재연결.

    msg 가 queue 에서 빠진 채 send 실패하면 그 메시지는 잃음 (재전송 안 함).
        라이브 스트리밍 정책: 1 프레임 잃어도 다음 프레임이 곧 옴 → reliable 큐 불필요.
    """
    while True:
        try:
            logger.info("backend_pusher: connecting to %s", BACKEND_WS_URL)
            async with websockets.connect(BACKEND_WS_URL) as ws:
                logger.info("backend_pusher: connected")
                while True:
                    msg = await detection_queue.get()
                    await ws.send(msg)
        except asyncio.CancelledError:
            # lifespan shutdown 시 정상 취소 — 깔끔히 종료.
            logger.info("backend_pusher: cancelled")
            raise
        except (OSError, ConnectionClosed) as e:
            # OSError: ws 연결 거부 (backend 안 뜸/끊김), ConnectionClosed: 정상 종료된 후 send
            logger.warning(
                "backend_pusher: disconnected (%s) — reconnect in %ds", e, RECONNECT_DELAY
            )
            await asyncio.sleep(RECONNECT_DELAY)
        except Exception as e:  # noqa: BLE001 — task 격리: 예기치 못한 예외에도 재연결 시도
            logger.exception(
                "backend_pusher: unexpected error: %s — reconnect in %ds", e, RECONNECT_DELAY
            )
            await asyncio.sleep(RECONNECT_DELAY)


async def rtsp_loop(
    cam_id: str, url: str, slot: FrameSlot, ring_buf: deque, episode: EpisodeState
) -> None:
    """RTSP 스트림에 연결해서 프레임을 계속 읽어 frame_slot 에 저장.

    동작:
        1. cv2.VideoCapture 로 RTSP URL 연결 시도
        2. 성공 시 무한 루프로 cap.read() — 매 프레임 jpeg 인코딩 → frame_slot 갱신
        3. 연결 실패 / 프레임 읽기 실패 시 재연결 (RECONNECT_DELAY 후)
        4. lifespan shutdown 시 task cancel → 안전하게 cv2 release

    asyncio.sleep(0):
        cv2.VideoCapture.read() 는 blocking I/O. await 없이 무한루프 돌면
        다른 코루틴 (HTTP 핸들러, mjpeg_generator) 이 실행 못 함.
        sleep(0) 으로 이벤트 루프 양보 → 다른 task 가 실행 기회 확보.

    TODO: cap.read() 는 진짜 blocking — asyncio 친화적이 아님.
        production 에선 별도 thread (asyncio.to_thread) 또는 multiprocessing
        고려. 현재는 30fps mock 이라 부담 적음.

    risk_score:
        현재는 random — Phase 3 에서 진짜 YOLO 추론 + DeepSORT + 위험도 계산
        결과로 교체. console 출력은 디버깅 용 (logger 로 교체 예정).
    """
    # 영상 소스가 mp4 파일인지 RTSP 스트림인지 자동 감지.
    # - "rtsp://" / "http://" / "https://" 시작 → 네트워크 스트림 (끊김 시 재연결)
    # - 그 외 ("/video/...") → 로컬 파일 (끝에서 처음으로 seek, 끊김 없는 무한 반복)
    is_file_source = not url.lower().startswith(("rtsp://", "http://", "https://"))
    source_kind = "mp4 file" if is_file_source else "RTSP"

    frame_count = 0
    while True:
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            logger.warning(
                "[cam %s] %s connect failed — retry in %ds: %s",
                cam_id,
                source_kind,
                RECONNECT_DELAY,
                url,
            )
            await asyncio.sleep(RECONNECT_DELAY)
            continue

        logger.info("[cam %s] %s 연결 성공: %s", cam_id, source_kind, url)

        # 원본 해상도 — 연결 직후 한 번 읽어두고 DetectionFrame.frame_size 채울 때 사용.
        # cv2 가 frame width/height 못 가져오면 (mp4/RTSP 메타 누락 등) DUMMY_VIDEO_* 로 fallback.
        # frontend SVG viewBox 가 이 값 기준으로 설정 → 박스 위치 정확.
        cap_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or DUMMY_VIDEO_WIDTH
        cap_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or DUMMY_VIDEO_HEIGHT
        logger.info("[cam %s] frame size: %dx%d", cam_id, cap_w, cap_h)

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    if is_file_source:
                        # mp4 파일 끝 도달 → 처음 프레임으로 seek 후 계속 (끊김 없는 loop).
                        # VideoCapture 새로 만들지 않아 디코더 재초기화 비용 0.
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    # RTSP 끊김 → 바깥 while 로 빠져나가서 재연결.
                    logger.warning("[cam %s] frame read failed — reconnecting: %s", cam_id, url)
                    break
                frame_count += 1

                # JPEG 인코딩 — 원본 numpy array 보다 ~10배 작아져서 네트워크 송출에 유리.
                ok, jpg = cv2.imencode(".jpg", frame)
                if ok:
                    slot.jpeg = jpg.tobytes()
                    slot.version += 1

                # 매 N 프레임마다 DetectionFrame 만들어서 backend 로 push (PUSH_EVERY_N_FRAMES).
                # USE_REAL_INFERENCE=true + 모델 파일 존재 → 실 YOLO+BoT-SORT.
                # 그 외(기본) → dummy. _build_detection_frame() 안에서 자동 분기.
                #
                # ACTIVE_CAM_ID 분기 (CPU 절감 핵심):
                #   None         → 모든 카메라 추론 (디버그/개발용)
                #   == cam_id   → 이 카메라 active, 추론 진행
                #   != cam_id   → 다른 카메라 active, 이 카메라는 추론 skip
                #                  (위에서 디코딩 + MJPEG 송출은 이미 함 → 화면은 계속 보임)
                # 전환 순간 빈 DetectionFrame 1회 push 는 PUT /api/active-cam endpoint 가 처리.
                inference_active = ACTIVE_CAM_ID is None or cam_id == ACTIVE_CAM_ID

                if inference_active and frame_count % PUSH_EVERY_N_FRAMES == 0:
                    detection_frame = _build_detection_frame(
                        frame, frame_count, cam_id, cap_w, cap_h
                    )

                    # ── ring_buf 에 이번 프레임 스냅샷 추가 ──────────────────
                    # ring_buf 는 deque(maxlen=N). 꽉 차면 가장 오래된 항목 자동 제거.
                    # 항상 최신 N초치만 유지 → 사고 발생 시 "방금 전까지" 데이터가 여기에 있음.
                    ring_buf.append(
                        {
                            "frame_id": detection_frame.frame_id,
                            "timestamp": detection_frame.timestamp,
                            "tracks": [
                                {
                                    "track_id": t.track_id,
                                    "class_name": t.class_name,
                                    "bbox": t.bbox.model_dump() if t.bbox else None,
                                    "risk": t.risk,
                                    "vx": t.direction.vx if t.direction else None,
                                    "vy": t.direction.vy if t.direction else None,
                                }
                                for t in detection_frame.tracks
                            ],
                        }
                    )

                    # ── Hysteresis + Merge Gap 상태 머신 ─────────────────────
                    # max_risk: 이번 프레임 alerts 중 가장 높은 위험도.
                    # alerts 가 없으면 0.0 (안전한 상태).
                    max_risk = max((a.risk for a in detection_frame.alerts), default=0.0)
                    now = time.time()
                    ring_buffer_payload: list | None = None
                    episode_ending = False  # 이번 프레임이 에피소드 종료 프레임인지

                    if episode.is_active:
                        # 에피소드 진행 중
                        if max_risk >= ALERT_THRESHOLD_OFF:
                            # 아직 위험 → 에피소드 계속 유지. last_alert_ts 갱신.
                            episode.last_alert_ts = now
                        else:
                            # risk 가 OFF 임계값 아래로 떨어짐 → 에피소드 종료.
                            # ring_buf 에는 이미 "직전 N초 + 충돌 + 지금" 이 담겨 있음 → 통째로 저장.
                            ring_buffer_payload = list(ring_buf)
                            episode.is_active = False
                            episode.last_alert_ts = now  # 종료 시각 기록 (merge_gap 기준점)
                            episode_ending = True
                            logger.info(
                                "[cam] 충돌 에피소드 종료 (id=%s) → ring_buffer %d frames 저장 예약",
                                episode.episode_id,
                                len(ring_buffer_payload),
                            )
                    else:
                        # 에피소드 비활성 상태
                        if max_risk >= ALERT_THRESHOLD_ON:
                            gap = now - episode.last_alert_ts
                            # 처음 에피소드이거나 merge_gap 이상 지났으면 → 새 에피소드 시작.
                            # merge_gap 이내(= 방금 끝난 에피소드의 여진)이면 → 무시.
                            if episode.last_alert_ts == 0.0 or gap >= EPISODE_MERGE_GAP_SEC:
                                episode.is_active = True
                                episode.episode_id = str(uuid.uuid4())
                                logger.info(
                                    "[cam] 새 충돌 에피소드 시작 (id=%s, 이전 종료 후 %.1fs 경과)",
                                    episode.episode_id,
                                    gap,
                                )
                            else:
                                logger.debug(
                                    "[cam] merge_gap 이내 재발 (%.1fs < %.1fs) — 동일 충돌로 간주",
                                    gap,
                                    EPISODE_MERGE_GAP_SEC,
                                )

                    # DetectionFrame 에 첨부할 필드 조합.
                    # - episode 활성 중이거나 종료 프레임: episode_id 포함 → 같은 사고 row들이 DB에서 묶임.
                    # - 에피소드 종료 프레임: ring_buffer 도 함께 첨부.
                    update_fields: dict = {}
                    if episode.is_active or episode_ending:
                        update_fields["episode_id"] = episode.episode_id
                    if ring_buffer_payload is not None:
                        update_fields["ring_buffer"] = ring_buffer_payload
                    if update_fields:
                        detection_frame = detection_frame.model_copy(update=update_fields)

                    # 에피소드 종료 후 episode_id 초기화 (다음 에피소드와 혼용 방지).
                    if episode_ending:
                        episode.episode_id = ""

                    # exclude_none=True — frontend 의 'risk?: number' optional 타입과 정합.
                    payload = detection_frame.model_dump_json(exclude_none=True)
                    try:
                        detection_queue.put_nowait(payload)
                    except asyncio.QueueFull:
                        # 라이브 스트리밍 정책 — 큐 가득 차면 (= backend 가 못 받는 중) 새 프레임 drop.
                        # 재전송 안 함 — 다음 프레임이 곧 옴.
                        logger.debug("detection_queue full — drop frame %d", frame_count)

                if frame_count % 30 == 0:  # 30프레임마다 1회 (1초 주기) — 로그 폭주 방지.
                    logger.info("[cam] frame=%d queue=%d", frame_count, detection_queue.qsize())
                await asyncio.sleep(0)  # 이벤트 루프 양보 — 다른 task 실행 기회.
        finally:
            cap.release()  # 자원 누수 방지 — 항상 실행되도록 finally.

        await asyncio.sleep(RECONNECT_DELAY)


async def mjpeg_generator(slot: FrameSlot) -> AsyncIterator[bytes]:
    """MJPEG (multipart/x-mixed-replace) 응답 본문 생성기.

    동작:
        - frame_slot 을 STREAM_POLL_HZ 주기로 폴링.
        - version 이 마지막 본 것보다 크면 새 프레임 감지 → multipart boundary
          + JPEG 바이트 yield.
        - 클라이언트가 끊으면 FastAPI 가 generator 정리 → 자동 종료.

    multipart 포맷:
        --frame
        Content-Type: image/jpeg

        <JPEG bytes>
        --frame
        Content-Type: image/jpeg

        <JPEG bytes>
        ...

    브라우저는 이 응답을 받으면 <img> 태그 안에서 자동으로 프레임을 갱신해서
    영상처럼 재생 (multipart/x-mixed-replace 가 그 마법).
    """
    last_seen = -1
    interval = 1.0 / STREAM_POLL_HZ
    while True:
        if slot.version != last_seen and slot.jpeg is not None:
            last_seen = slot.version
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + slot.jpeg + b"\r\n")
        await asyncio.sleep(interval)


# ── lifespan — 앱 시작/종료 시 RTSP 루프 task 관리 ───────────────────────


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """앱 시작 시 백그라운드 task 시작, 종료 시 graceful cancel.

    기본값은 기존 동작과 동일하게 RTSP loop와 backend push loop를 모두 실행한다.
    Jenkins 기본 CI에서는 환경변수로 두 loop를 끄고 실제 FastAPI 서버 기동만 검증한다.
    """
    tasks: list[asyncio.Task] = []

    if ENABLE_RTSP_LOOP:
        for cam_id, cfg in CAMERA_CONFIGS.items():
            tasks.append(
                asyncio.create_task(
                    rtsp_loop(
                        cam_id,
                        cfg.source,
                        CAMERA_SLOTS[cam_id],
                        CAMERA_RING_BUFFERS[cam_id],
                        CAMERA_EPISODE_STATES[cam_id],
                    ),
                    name=f"rtsp_loop_{cam_id}",
                )
            )
        logger.info(
            "rtsp_loop started for %d camera(s): %s",
            len(CAMERA_CONFIGS),
            list(CAMERA_CONFIGS.keys()),
        )
    else:
        logger.info("rtsp_loop skipped by ENABLE_RTSP_LOOP=false")

    if ENABLE_BACKEND_PUSH:
        # backend WebSocket 송출 시작.
        tasks.append(asyncio.create_task(backend_pusher(), name="backend_pusher"))
        logger.info("backend_pusher started")
    else:
        logger.info("backend_pusher skipped by ENABLE_BACKEND_PUSH=false")

    # 모델 로드 플래그 확인용. 실제 모델 로드 분기는 Phase 3에서 연결.
    logger.info("ENABLE_MODEL_LOAD=%s", str(ENABLE_MODEL_LOAD).lower())

    try:
        yield
    finally:
        for task in tasks:
            task.cancel()

        # 시작된 task만 종료 대기.
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


# ── FastAPI 앱 + 엔드포인트 ──────────────────────────────────────────────


app = FastAPI(title="Collision Detection Inference", lifespan=lifespan)


class InferRequest(BaseModel):
    """POST /infer 요청 본문.

    video_path: backend 가 저장한 영상 파일의 경로 (컨테이너 내부 경로).
                예: "/app/data/uploads/abc-123.mp4"
    """

    video_path: str


@app.get("/health")
def health() -> dict:
    """컨테이너 헬스체크. backend / docker-compose healthcheck / 운영 모니터링이 사용."""
    return {"status": "ok", "service": "inference"}


@app.get("/stream.mjpg")
def stream_mjpg() -> StreamingResponse:
    """하위 호환용 단일 스트림 엔드포인트 (첫 카메라 자동 선택).

    /stream/{첫 cam_id}.mjpg 와 동일. 기존 nginx.conf / 프론트엔드 코드가 이 URL 을
    사용할 때 깨지지 않도록 유지. 신규 코드는 /stream/{cam_id}.mjpg 를 직접 사용 권장.

    "첫 카메라" = inference_cameras.yaml 의 cameras 리스트 첫 번째 항목 (보통 cam-01).
    """
    from fastapi import HTTPException

    if not CAMERA_SLOTS:
        raise HTTPException(status_code=503, detail="등록된 카메라 없음")
    first_cam_id = next(iter(CAMERA_SLOTS))
    return StreamingResponse(
        mjpeg_generator(CAMERA_SLOTS[first_cam_id]),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/stream/{cam_id}.mjpg")
def stream_cam(cam_id: str) -> StreamingResponse:
    """카메라 별 MJPEG 라이브 스트림.

    cam_id: CAMERA_CONFIGS 의 키와 일치 ("cam-01", "cam-02", ...).
            inference_cameras.yaml 의 cameras 리스트 각 항목의 cam_id 그대로.

    존재하지 않는 cam_id 는 404 반환.
    브라우저에서 <img src="/stream/cam-02.mjpg"> 로 바로 재생 가능.
    """
    slot = CAMERA_SLOTS.get(cam_id)
    if slot is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=404,
            detail=f"Camera '{cam_id}' not found. Available: {list(CAMERA_SLOTS.keys())}",
        )
    return StreamingResponse(
        mjpeg_generator(slot),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/active-cam")
def get_active_cam() -> dict:
    """현재 active 카메라 조회.

    응답 예시:
        {"active_cam_id": "cam-01", "available": ["cam-01", "cam-02"]}
        {"active_cam_id": null,     "available": ["cam-01", "cam-02"]}   # 모든 카메라 추론 모드

    frontend 가 시작 시 호출해서 현재 active 카메라 표시 + 사용 가능 목록 확인.
    """
    return {
        "active_cam_id": ACTIVE_CAM_ID,
        "available": list(CAMERA_CONFIGS.keys()),
    }


@app.put("/api/active-cam/{cam_id}")
def set_active_cam(cam_id: str) -> dict:
    """active 카메라 변경 — frontend 가 사용자 카메라 클릭 시 호출.

    동작:
        1. ACTIVE_CAM_ID 를 새 값으로 교체
        2. 이전 active 카메라의 rtsp_loop 가 다음 프레임부터 추론 + push 중단
           (디코딩 + MJPEG 송출은 계속 — 화면은 보임)
        3. 새 active 카메라의 rtsp_loop 가 다음 프레임부터 추론 + push 재개
        4. 이전 active 카메라의 "비어있음" 을 알리는 빈 DetectionFrame 1회 push
           → backend 가 DB 에 null tracks/alerts 로 기록 (전환 순간 명시).

    cam_id 가 존재하지 않으면 404.
    """
    from fastapi import HTTPException

    if cam_id not in CAMERA_CONFIGS:
        raise HTTPException(
            status_code=404,
            detail=f"Camera '{cam_id}' not found. Available: {list(CAMERA_CONFIGS.keys())}",
        )

    global ACTIVE_CAM_ID
    prev = ACTIVE_CAM_ID
    ACTIVE_CAM_ID = cam_id
    logger.info("active_cam 변경: %s → %s", prev, cam_id)

    # ── 전환 순간 — 이전 active 카메라의 빈 DetectionFrame 1회 push ──────
    # downstream (backend / DB) 가 "이 카메라는 더 이상 active 아님 — 데이터 없음"
    # 인식하도록. tracks=[] alerts=[] 이라 DB row 에 null 들어감.
    # ACTIVE_CAM_ID 가 None 이었거나 같은 카메라로 변경하면 skip.
    if prev and prev != cam_id and prev in CAMERA_CONFIGS:
        empty = DetectionFrame(
            cam_id=prev,
            frame_id=0,
            timestamp=int(time.time() * 1000),
            frame_size=FrameSize(w=DUMMY_VIDEO_WIDTH, h=DUMMY_VIDEO_HEIGHT),
            tracks=[],
            alerts=[],
        )
        try:
            detection_queue.put_nowait(empty.model_dump_json(exclude_none=True))
            logger.info("[cam %s] 빈 DetectionFrame 1회 push (active 전환)", prev)
        except asyncio.QueueFull:
            logger.warning("[cam %s] 빈 frame push 실패 (queue full)", prev)

    return {"active_cam_id": ACTIVE_CAM_ID, "previous": prev}


@app.delete("/api/active-cam")
def clear_active_cam() -> dict:
    """active 모드 해제 — 모든 카메라 추론 (디버그/CPU 여유 시).

    주의: Mac 4코어 환경에선 카메라 2대 동시 추론 사실상 불가 (frame drop).
    NVIDIA GPU 환경에서만 실용. 보통 시연 중엔 PUT 으로 카메라 전환만 사용.
    """
    global ACTIVE_CAM_ID
    prev = ACTIVE_CAM_ID
    ACTIVE_CAM_ID = None
    logger.info("active_cam 해제: %s → None (모든 카메라 추론)", prev)
    return {"active_cam_id": None, "previous": prev}


@app.post("/infer")
def infer(req: InferRequest) -> dict:
    """영상 파일 batch 분석 (현재 stub).

    TODO Phase 3:
        1. video_path 에서 cv2.VideoCapture 로 영상 읽기
        2. 각 프레임 YOLO 검출 + DeepSORT 트래킹
        3. 두 트랙간 거리/속도/방향으로 위험도 계산
        4. CollisionEvent 목록 반환 (services/backend/schemas.py 의 batch 스키마)
    """
    return {"events": [], "total_frames": 0, "fps": 0.0, "video_path": req.video_path}
