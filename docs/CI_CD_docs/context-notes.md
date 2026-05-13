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