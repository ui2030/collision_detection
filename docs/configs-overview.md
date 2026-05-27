# Configs Overview — yaml 파일별 정의 범위

이 프로젝트엔 yaml 파일이 여러 개 있다. **같은 yaml 형식이지만 각각 다른 시스템이 읽고 다른 목적**이라 어디를 만져야 할지 헷갈리기 쉬움. 한 표로 정리.

> 새 팀원 / 시연 직전 / 운영 진입 시점에 "어디서 뭘 만지지?" 헤매지 않도록.

---

## 한 표 요약

| 파일 | 누가 읽나 | 무엇 정의 | schema 결정 |
|------|----------|---------|------------|
| `docker-compose.yml` (루트) | **Docker Compose** | 어떤 컨테이너 어떻게 띄울지 (image, port, env, volume, network, depends_on) | Docker 가 강제 |
| `docker-compose.gpu.yml` (루트) | Docker Compose | GPU 변형 (NVIDIA, `--gpus` 옵션) | Docker 가 강제 |
| `docker-compose.ci.yml` (루트) | Docker Compose | CI 변형 (RTSP loop 끔, port 노출 안 함) | Docker 가 강제 |
| `infra/mediamtx/mediamtx.yml` | **mediamtx (mock-camera 컨테이너)** | RTSP 서버 — 어느 mp4 를 어느 RTSP path 로 흘릴지 | mediamtx 가 강제 |
| `services/inference/botsort.yaml` | **ultralytics 의 BoT-SORT 트래커** | 트래커 튜닝 (track_buffer, match_thresh, ReID 등) | ultralytics 가 강제 |
| `services/inference/inference_cameras.yaml` | **우리 inference 서버** | 카메라 N대 설정 (source, model_path, class_map, active_cam_id) | **우리가 자유 정의** |

---

## 분리 기준 (누가 읽는가)

가장 단순한 원칙. 시스템 1개 = 자기 yaml 1개. 그래서 위처럼 파일이 늘어남.

```
시스템 1개 → 자기 설정 파일 1개
```

| 시스템 | 자기 파일 | 그 안에 들어가는 것 |
|--------|----------|------------------|
| Docker | docker-compose.yml | 컨테이너 정의 (image / port / volume / env / network) |
| mediamtx (RTSP 서버) | mediamtx.yml | RTSP path 정의 (어느 mp4 → 어느 path) |
| ultralytics BoT-SORT | botsort.yaml | 트래커 임계값 (match_thresh 등) |
| 우리 inference 서버 | inference_cameras.yaml | 카메라 N대 (source / model / class_map / active_cam_id) |

새 시스템이 추가될 때마다 자기 yaml 가지는 게 자연 패턴.

---

## 파일별 주요 옵션

### 1. `docker-compose.yml` (Docker 가 읽음)

**컨테이너 정의 + 환경변수 + 마운트.** 인프라 설정.

자주 만지는 옵션 (inference 서비스 기준):

| 옵션 | 무엇 | 변경 시점 |
|------|------|----------|
| `USE_REAL_INFERENCE=true/false` | YOLO 실추론 vs dummy | dev 는 false, 시연/운영 true |
| `ACTIVE_CAM_ID=cam-XX` | 한 번에 한 카메라만 추론 (비우면 yaml 의 active_cam_id) | env 로 yaml override 하고 싶을 때 |
| `PUSH_EVERY_N_FRAMES=2` | YOLO 호출 빈도 (2=15Hz, 4=7.5Hz, 6=5Hz) | CPU 부족 시 ↑ ([learning/31](learning/31-inference-performance-tuning.md) §3) |
| `STREAM_POLL_HZ=30` | MJPEG 영상 송출 주기 | 화면 깨짐 발생 시 15 로 ↓ |
| `LOG_LEVEL=INFO` | 로그 레벨 | 디버깅 시 DEBUG |
| `BACKEND_WS_URL=...` | inference → backend WS 주소 | 환경별 (dev/prod) 다름 |
| `PREDICTOR=linear/imm` | 예측기 선택 | linear 기본, IMM 실험 시 imm |
| `DB_ALERT_THROTTLE_SEC=1.0` | 같은 pair alert 폭주 방지 | 환경별 튜닝 |
| `PROX_DANGER_RATIO=1.0` | 위험 임계 (객체 크기 비율) | 카메라 시야 따라 |

**volume mount 자주 만지는 것**:
- `./models:/app/models` — 모델 파일 (.pt) 추가/교체 시 호스트 ./models 만 갱신
- `./data/video:/video:ro` — mp4 직접 읽기용
- `./services/inference/inference_cameras.yaml:/app/svc/inference_cameras.yaml:ro` — 호스트 yaml 수정 즉시 반영용

### 2. `infra/mediamtx/mediamtx.yml` (mediamtx 가 읽음)

**RTSP 서버 path 정의.** 시연 / 개발용 mock-camera 가 mp4 를 어느 RTSP 주소로 흘릴지.

자주 만지는 옵션:

```yaml
paths:
  test-cam:                                       # ← /test-cam path (rtsp://mock-camera:8554/test-cam)
    runOnInit: "ffmpeg -re -stream_loop -1
                -i /video/test5.mp4               # ← 이 mp4 를 흘림. 다른 영상이면 여기 수정
                -c copy -f rtsp rtsp://localhost:8554/test-cam"
    runOnInitRestart: yes
```

**바꿔야 할 때**:
- 영상 파일 교체 → `data/video/test5.mp4` 만 덮어쓰고 `docker compose restart mock-camera` (yaml 안 만짐)
- 카메라 ↔ 영상 매핑 변경 → 위 `-i /video/XXX.mp4` 의 파일명 수정
- 새 RTSP path 추가 → `paths:` 아래 새 항목 + runOnInit

**운영 진입 시** — mock-camera 컨테이너 제거. 진짜 IP 카메라가 RTSP 서버 역할. 이 yaml 자체가 사라짐.

### 3. `services/inference/botsort.yaml` (ultralytics 가 읽음)

**BoT-SORT 트래커 튜닝값.** 학습 트랙에서 튜닝한 값 운영에 반영.

자주 만지는 옵션:

| 옵션 | 의미 | 튜닝 가이드 |
|------|------|------------|
| `track_high_thresh: 0.25` | 1차 매칭 conf 임계 | 검출 약하면 ↓, 오탐 많으면 ↑ |
| `track_low_thresh: 0.01` | 2차 매칭 conf 임계 (BYTE) | 약한 검출도 활용하려면 낮게 |
| `new_track_thresh: 0.65` | 새 트랙 등록 conf | 트랙 자주 끊기면 ↓, 가짜 트랙 많으면 ↑ |
| `track_buffer: 10` | Lost 유지 frame 수 | 가림 길면 ↑ (30~90 권장) |
| `match_thresh: 0.9` | 매칭 점수 임계 | ID swap 줄이려면 ↑ |
| `with_reid: True` | ReID 사용 여부 | False 면 임베딩 비교 안 함 (속도 ↑) |

**보통 시연 직전엔 안 만짐.** 검출 정확도 / 추적 끊김 문제 발생 시 검토.

### 4. `services/inference/inference_cameras.yaml` (우리 코드가 읽음)

**카메라 N대 설정.** feat/per-camera-config 에서 신규 도입. **가장 자주 만지는 yaml**.

자주 만지는 옵션:

```yaml
cameras:
  - cam_id: cam-01
    source: rtsp://mock-camera:8554/test-cam     # ← RTSP 또는 mp4 경로 (자동 감지)
    model_path: /app/models/forklift_v1.pt        # ← 모델 갈아치우기
    class_map:                                    # ← 모델 native idx → 표준 라벨
      0: forklift
      1: person

active_cam_id: cam-01                             # ← 어느 카메라만 추론할지 (CPU 절감)
```

**바꿔야 할 때**:
- 카메라 모델 변경 → `model_path` 수정 + `class_map` 도 확인 (다른 base 모델은 인덱스 다름)
- RTSP → mp4 전환 (안정성 보험) → `source` 를 `/video/test5.mp4` 같이
- 활성 카메라 default 변경 → `active_cam_id` 수정 (또는 env `ACTIVE_CAM_ID` 로 override)
- 카메라 추가 → `cameras:` 리스트에 새 항목 추가 (지금은 2대 고정, 미래 N대)

**런타임 변경 (서버 재시작 없이)**:
- 활성 카메라만 — `PUT /api/active-cam/{cam_id}` endpoint (yaml 안 만짐)
- 그 외 (source / model / class_map) — yaml 수정 후 `docker compose restart inference` 필요

---

## 자주 혼동되는 케이스

### RTSP URL / 영상 변경 위치

세 가지 경우가 있다. 자주 발생하는 순:

| 경우 | 만져야 할 곳 |
|------|------------|
| 영상 내용만 교체 (같은 RTSP path 로 다른 mp4) | `data/video/test5.mp4` (또는 `test6.mp4`) 파일 덮어쓰기. yaml 안 만짐. |
| inference 가 RTSP 거치지 않고 mp4 직접 읽도록 (mock-camera 우회) | `services/inference/inference_cameras.yaml` 의 `source:` 를 `/video/foo.mp4` 로 |
| RTSP path 이름 변경 (예: `test-cam` → `forklift-cam`) | `infra/mediamtx/mediamtx.yml` + `services/inference/inference_cameras.yaml` 둘 다 |

마지막 경우만 두 파일을 만지는 이유 — mediamtx 가 RTSP path 를 만들고 inference 가 그걸 구독하는 구조라 RTSP path 이름이 양쪽 yaml 의 계약. 한 파일로 합치지 못하는 건 두 yaml 을 읽는 프로그램이 다르기 때문 (mediamtx 바이너리 vs inference 서버).

경우별 restart 명령:

```bash
# 영상만 교체
cp /path/to/new.mp4 data/video/test5.mp4
docker compose restart mock-camera

# RTSP 우회하고 mp4 직접 읽기 — inference_cameras.yaml 수정 후
docker compose restart inference

# RTSP path 이름 변경 — 두 yaml 수정 후
docker compose restart mock-camera inference
```

### 모델 파일 경로 변경 위치

**A**: `services/inference/inference_cameras.yaml` 의 `model_path` 한 곳. 기존엔 docker-compose.yml 에 `MODEL_PATH` env 도 있었는데 feat/per-camera-config 에서 제거 (카메라마다 다른 모델 쓸 수 있어야 해서).

### GPU 환경 설정 위치

**A**: [`docker-compose.gpu.yml`](../docker-compose.gpu.yml) (프로젝트 루트, 40줄 헤더에 *override 가 정확히 뭘 바꾸는지* + 사용법 / 사전조건 / 검증 / 트러블 다 적혀 있음) 을 *추가로* 얹어서 띄움:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

기본 `docker-compose.yml` 위에 GPU 관련 설정만 덮어씌움 — 두 가지 변화:
1. inference 빌드 Dockerfile → [`services/inference/Dockerfile.gpu`](../services/inference/Dockerfile.gpu) (CUDA 12.1 + torch cu121)
2. NVIDIA Container Toolkit 의 GPU device passthrough 선언 (`deploy.resources.reservations.devices`)

**진입점**:
- 명령·검증·사전조건 (GPU 종류별 가능 여부 포함) → [README.md §GPU 활용](../README.md#gpu-활용-nvidia-한정--다른-gpu-는-cpu-모드로)
- Windows WSL2 단계별 절차 / EC2 G·P 인스턴스 / 트러블슈팅 → [docs/first-run.md §GPU 활용](first-run.md#gpu-활용-nvidia-container-toolkit-필요)

### .env vs docker-compose.yml env 우선순위

**A**: docker-compose.yml 의 `${VAR:-default}` 패턴은 — 같은 디렉토리의 `.env` 파일에 `VAR=값` 있으면 그 값, 없으면 `default`. 즉 **`.env` 가 docker-compose.yml 의 default 보다 우선**.

배포 환경별로 `.env.example` / `.env.prod.example` / `.env.ci.example` 가 있음 — 각각 환경별 override 예시. 실제 `.env` 는 gitignore (개인 환경 값).

---

## env 와 yaml 의 사용 기준 (참고)

| 잣대 | env (docker-compose.yml) | yaml (별도 파일) |
|------|------------------------|------------------|
| 변하는 빈도/범위 | 환경마다 다름 (dev/prod, 사람마다) | 모든 환경 공통 (도메인 사실) |
| 민감도 | 비밀번호, 토큰, API 키 (.env gitignore) | 안 민감, git checkin OK |
| 구조 복잡도 | flat key-value (단순 string/숫자/bool) | nested dict, list (구조화) |
| 누가/언제 만지나 | 운영자, 배포 단계 | 개발자, 코드 변경 단계 |

예:
- `USE_REAL_INFERENCE=true` (단순 toggle, 환경별 다름) → **env**
- `LOG_LEVEL=INFO` (단순 string, 디버깅 시 변경) → **env**
- 카메라 N대 dict (source/model/class_map 중첩 구조) → **yaml**

---

## 관련 문서

- [HANDOFF.md](../HANDOFF.md) — 환경변수 전체 표 + 카메라 설정 변경 워크플로우
- [README.md](../README.md) — 빠른 시작 + 카메라 설정 발췌
- [docs/learning/31-inference-performance-tuning.md](learning/31-inference-performance-tuning.md) — 성능 튜닝 노브 / 측정 / 함정
- [docs/first-run.md](first-run.md) — 첫 실행 체크리스트
- [docs/troubleshooting.md](troubleshooting.md) — 운영 트러블슈팅
