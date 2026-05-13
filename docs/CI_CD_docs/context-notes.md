<!-- Jenkins CI 수정 중 결정한 이유와 맥락을 기록하는 문서 -->

# CI 수정 Context Notes

## 2026-05-13

### Jenkins만 CI로 사용한다.

GitHub Actions와 Jenkins를 동시에 CI로 사용하면 팀원이 어떤 CI 결과를 기준으로 판단해야 하는지 혼동할 수 있다.
현재 프로젝트는 Jenkins 학습과 운영 서버 분리 구조를 목표로 하므로 Jenkins를 공식 CI로 둔다.

### PostgreSQL은 CI에 포함한다.

backend는 startup 시점에 `init_db()`를 실행한다.
따라서 backend health check를 하려면 PostgreSQL이 필요하다.
CI에서 사용하는 PostgreSQL은 테스트용 임시 DB이므로 CI 종료 시 volume까지 삭제한다.

### CI에서 host port를 열지 않는다.

Jenkins health check는 컨테이너 내부에서 실행된다.
따라서 host port 매핑은 필요하지 않다.
host port를 제거하면 로컬 개발 서버, 다른 브랜치 CI, 운영 컨테이너와 포트 충돌할 가능성이 줄어든다.

### 기본 CI와 무거운 integration 검증을 분리한다.

YOLO, DeepSORT, RTSP 검증은 중요하지만 매 push마다 돌리기에는 무겁다.
기본 CI는 compose config, smoke test, backend build, backend health check 중심으로 유지한다.
실제 모델 검증은 별도 integration test로 분리한다.

## lightweight inference 기본 CI 기준

기본 CI에서 inference를 제거하지 않는다.
대신 inference 서버를 lightweight mode로 실행한다.

기본 CI에서 확인하는 것은 inference FastAPI 서버 기동과 health endpoint 응답이다.
RTSP loop, YOLO 실제 추론, DeepSORT tracking은 기본 CI에서 실행하지 않는다.

운영용 `services/inference/Dockerfile`은 그대로 유지한다.
기본 CI에서는 `services/inference/Dockerfile.ci`를 사용한다.

이렇게 분리하는 이유는 기본 CI 속도를 유지하면서도 backend와 inference 서버의 최소 기동 상태를 함께 검증하기 위해서다.


## lightweight inference 기본 CI 수정

### 배경

기본 CI에서 inference 서버는 검증해야 하지만, 실제 RTSP loop와 무거운 YOLO/DeepSORT 검증은 실행하지 않는다.

기존 Jenkins 로그에서는 기본 CI에서 운영용 inference Dockerfile이 빌드되어 `torch`, `ultralytics`, `deep-sort-realtime`, CUDA/NVIDIA 계열 패키지가 설치되었다.
이로 인해 기본 CI가 지나치게 오래 걸렸다.

### 수정 내용

`services/inference/server.py`에 환경변수 기반 실행 제어를 추가한다.

- `ENABLE_RTSP_LOOP`
- `ENABLE_BACKEND_PUSH`
- `ENABLE_MODEL_LOAD`

기본값은 모두 `true`로 유지한다.
따라서 로컬/운영 실행은 기존과 동일하다.

Jenkins 기본 CI에서는 다음 값을 사용한다.

- `ENABLE_RTSP_LOOP=false`
- `ENABLE_BACKEND_PUSH=false`
- `ENABLE_MODEL_LOAD=false`

또한 `services/inference/Dockerfile.ci`를 추가하여 실제 `server.py`를 경량 의존성으로 실행한다.

### 검증 기준

- backend `/health` 응답 확인.
- inference `/health` 응답 확인.
- Jenkins 기본 CI에서 `pip install -e ".[inference]"`가 실행되지 않는지 확인.
- 실제 YOLO/DeepSORT/RTSP 검증은 통합 테스트로 분리한다.


## 2026-05-13 기본 CI 검증 완료

### 검증 브랜치

- `fix/CI`

### 검증 커밋

- `80571e6 fix: 기본 CI에 lightweight inference 검증 추가`

### 검증 결과

Jenkins 기본 CI가 성공했다.

확인된 항목은 다음과 같다.

- Compose Config Check 통과.
- Python Smoke Test 통과.
- backend image build 통과.
- lightweight inference image build 통과.
- postgres/backend/inference 컨테이너 실행 성공.
- backend `/health` 응답 성공.
- inference `/health` 응답 성공.
- CI cleanup 성공.
- 최종 결과: `Finished: SUCCESS`.

### 확인한 핵심 사항

- 기본 CI에서 `services/inference/Dockerfile.ci`가 사용되었다.
- 기본 CI에서 `torch`, `ultralytics`, `deep-sort-realtime`, CUDA/NVIDIA 계열 패키지를 설치하지 않았다.
- `ENABLE_RTSP_LOOP=false`, `ENABLE_BACKEND_PUSH=false`, `ENABLE_MODEL_LOAD=false`는 `docker-compose.ci.yml`에서만 주입된다.
- `services/inference/server.py`의 기본값은 모두 `true`이므로 기본 로컬/운영 실행은 기존 동작을 유지한다.

### 다음 작업

- 1단계 기본 CI 작업을 PR로 정리한다.
- 이후 2단계 통합 테스트 구조를 설계한다.


## Docker CI 용량관리 보완

### 확인한 문제

Docker 용량 확인 결과 CI 이미지가 계속 쌓이고 있었다.

특히 과거 기본 CI에서 운영용 inference Dockerfile을 사용해 만든 이미지가 크게 남아 있었다.

```text
collision-ci-fix-ci-2-inference   8.89GB
collision-ci-fix-ci-3-inference   8.89GB
```


## 통합 테스트 작업 시작

### 브랜치

- `feat/integration-ci`

### 현재 코드 기준

현재 inference는 실제 YOLO/DeepSORT가 아니라 dummy DetectionFrame 기반이다.
`server.py`의 `_build_dummy_detection_frame()`이 dummy track을 생성하고, `rtsp_loop()`가 mock RTSP를 읽어 DetectionFrame을 backend로 push한다.

### 1차 통합 테스트 범위

이번 통합 테스트는 다음을 검증한다.

- 실제 inference Dockerfile build.
- mock RTSP 입력 수신.
- inference health check.
- backend health check.
- backend WebSocket ingest 연결.
- dummy DetectionFrame push 흐름.
- cleanup.

### 제외 범위

- 실제 YOLO 탐지 검증.
- 실제 DeepSORT tracking 검증.
- 실제 risk_score 알고리즘 검증.
- 실제 CCTV 장시간 검증.

해당 항목은 코드가 구현된 뒤 확장한다.

### 로그 검증 기준

현재 1차 로컬 검증에서는 `RTSP 연결 성공`, `WebSocket /internal/ingest`, `connection open` 로그 기준으로 통합 테스트를 확인했다.
Jenkins에서 한글 로그 grep 문제가 실제로 발생하면, 그때 실제 로그를 확인한 뒤 영어 로그 추가 여부를 판단한다.
이 변경은 동작 변경이 아니라 통합 테스트 검증 안정성을 위한 로그 추가다.

## 통합 테스트 image 보존 정책 확정

### 배경

1차 통합 테스트에서 실제 inference Dockerfile build가 약 20분 걸렸다.
image build는 성공했지만 이후 health check에서 실패할 수 있으므로, image build 성공과 통합 테스트 성공을 분리해서 봐야 한다.

### 확정 정책

- 통합 테스트 성공 image만 보존한다.
- 통합 테스트 실패 image는 삭제한다.
- 성공한 main 통합 테스트 image는 최신 1개 build만 보존한다.
- 컨테이너, 네트워크, 테스트 DB volume은 항상 삭제한다.
- Docker build cache는 보존한다.
- Registry image는 이 스크립트로 관리하지 않는다.

### 이유

실패 image가 다음 검증에 재사용될 위험을 줄이면서, 성공 image와 build cache를 활용해 다음 main 통합 테스트 build 시간을 줄이기 위함이다.

## feat/integration-ci 로컬 통합 테스트 검증 결과

### 실행 환경

- 브랜치: `feat/integration-ci`
- 실행 방식: PowerShell에서 Git Bash `bash -lc`로 수동 실행
- Compose project name: `collision-integration-local`

### 검증 결과

- `integration-build.sh` 성공
- build 소요 시간: 약 224.3초
- `integration-up.sh` 성공
- postgres, mock-camera, inference, backend 컨테이너 실행 확인
- backend `/health` 응답: 200
- inference `/health` 응답: 200
- inference 로그에서 mock RTSP 연결 성공 확인
- backend 로그에서 `/internal/ingest` WebSocket accepted 확인
- backend 로그에서 `connection open` 확인
- `integration-log-check.sh` 통과
- cleanup 후 컨테이너, 네트워크, 테스트 DB volume이 남지 않음
- 성공 image는 로컬 재검증 속도를 위해 보존됨

### 비고

초기 inference 로그에 `backend_pusher` timeout 및 DNS 관련 경고가 있었으나,
backend에서 `/internal/ingest` WebSocket accepted 및 connection open이 확인되어
현재 1차 통합 테스트 기준에서는 통과로 판단했다.

현재 통합 테스트는 실제 YOLO/DeepSORT 검증이 아니라 dummy DetectionFrame 기반 mock RTSP 파이프라인 연결 검증이다.
