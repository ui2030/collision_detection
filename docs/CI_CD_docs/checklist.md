<!-- Jenkins CI 수정 작업의 진행 상태를 체크하는 문서 -->

# CI 수정 체크리스트

## 작업 전 확인

- [ ] 현재 브랜치가 `fix/CI`인지 확인한다.
- [ ] `git status`로 작업 트리가 깨끗한지 확인한다.
- [ ] `docker compose version`으로 Compose 사용 가능 여부를 확인한다.

## 파일 정리

- [ ] `.github/workflows/ci.yml`을 삭제하거나 비활성화한다.
- [ ] `docs/ci-jenkins-docs.md`를 삭제한다.
- [ ] `docs/CI_CD_docs/jenkins-ci-guide.md`를 새로 작성한다.

## CI 구조 수정

- [ ] `docker-compose.ci.yml`에서 host port 노출을 제거한다.
- [ ] `docker-compose.ci.yml`에서 CI용 PostgreSQL 설정을 명확히 한다.
- [ ] `Jenkinsfile`에 build별 `COMPOSE_PROJECT_NAME`을 적용한다.
- [ ] Jenkins cleanup을 `down -v --remove-orphans` 방식으로 변경한다.
- [ ] 기본 CI에서 inference 무거운 검증을 제외하거나 조건부로 분리한다.

## 검증

- [ ] `docker compose -f docker-compose.yml -f docker-compose.ci.yml config`를 실행한다.
- [ ] Jenkins에서 `fix/CI` 브랜치 빌드를 실행한다.
- [ ] backend health check가 성공하는지 확인한다.
- [ ] CI 종료 후 잔여 컨테이너와 볼륨이 남지 않는지 확인한다.

## lightweight inference 기본 CI 수정

- [ ] `services/inference/server.py`에 CI 플래그를 추가한다.
- [ ] `ENABLE_RTSP_LOOP=false`일 때 RTSP loop를 시작하지 않도록 수정한다.
- [ ] `ENABLE_BACKEND_PUSH=false`일 때 backend push loop를 시작하지 않도록 수정한다.
- [ ] `services/inference/Dockerfile.ci`를 추가한다.
- [ ] `docker-compose.ci.yml`에서 inference가 Dockerfile.ci를 사용하도록 수정한다.
- [ ] `scripts/ci/ci-build.sh`에서 backend와 lightweight inference를 빌드한다.
- [ ] `scripts/ci/ci-up.sh`에서 postgres, inference, backend를 실행한다.
- [ ] `scripts/ci/ci-health-check.sh`에서 backend와 inference health check를 모두 수행한다.
- [ ] Jenkins 재빌드 후 `pip install -e ".[inference]"` 로그가 사라졌는지 확인한다.


## lightweight inference 기본 CI 수정

- [x] `services/inference/server.py`에 CI 플래그를 추가한다.
- [x] `ENABLE_RTSP_LOOP=false`일 때 RTSP loop를 시작하지 않도록 수정한다.
- [x] `ENABLE_BACKEND_PUSH=false`일 때 backend push loop를 시작하지 않도록 수정한다.
- [x] `services/inference/Dockerfile.ci`를 추가한다.
- [x] `docker-compose.ci.yml`에서 inference가 Dockerfile.ci를 사용하도록 수정한다.
- [x] `scripts/ci/ci-build.sh`에서 backend와 lightweight inference를 빌드한다.
- [x] `scripts/ci/ci-up.sh`에서 postgres, inference, backend를 실행한다.
- [x] `scripts/ci/ci-health-check.sh`에서 backend와 inference health check를 모두 수행한다.
- [x] Jenkins 재빌드 후 기본 CI 성공을 확인한다.


## Docker CI 용량관리 보완

- [ ] `scripts/ci/cleanup-ci-docker.sh`를 추가한다.
- [ ] `docs/CI_CD_docs/storage-policy.md`를 추가한다.
- [ ] `ci-cleanup.sh`에서 현재 build의 backend/inference 이미지를 삭제한다.
- [ ] `ci-smoke-test.sh`에서 smoke image tag를 `latest`로 고정한다.
- [ ] 기존 `collision-ci-fix-ci-*` 이미지 정리 전 목록을 확인한다.
- [ ] 기존 `collision-ci-smoke:*` 이미지 정리 전 목록을 확인한다.
- [ ] Jenkins home volume은 삭제하지 않는다.
- [ ] `docker system df`로 정리 전후 용량을 비교한다.
- [ ] Jenkins 기본 CI를 다시 실행해 cleanup이 정상 동작하는지 확인한다.


## Integration CI 구성

- [ ] `docs/CI_CD_docs/integration-test-plan.md`를 작성한다.
- [ ] `docker-compose.integration.yml`을 추가한다.
- [ ] `scripts/integration/integration-compose-config.sh`를 추가한다.
- [ ] `scripts/integration/integration-build.sh`를 추가한다.
- [ ] `scripts/integration/integration-up.sh`를 추가한다.
- [ ] `scripts/integration/integration-health-check.sh`를 추가한다.
- [ ] `scripts/integration/integration-log-check.sh`를 추가한다.
- [ ] `scripts/integration/integration-cleanup.sh`를 추가한다.
- [ ] `integration-log-check.sh`에서 mock RTSP 연결 로그를 확인한다.
- [ ] 실제 inference Dockerfile을 사용해 build되는지 확인한다.
- [ ] mock RTSP 연결 로그를 확인한다.
- [ ] backend ingest WebSocket 연결 로그를 확인한다.
- [ ] cleanup 후 integration 리소스가 남지 않는지 확인한다.
- [ ] Jenkinsfile에 main 전용 Integration Test stage를 추가한다.