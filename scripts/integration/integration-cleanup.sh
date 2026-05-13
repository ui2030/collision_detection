#!/bin/sh
# 통합 테스트 종료 후 컨테이너, 네트워크, 테스트 볼륨, 성공 image 보존 정책을 처리하는 스크립트

set +e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
INTEGRATION_COMPOSE_FILE="${INTEGRATION_COMPOSE_FILE:-docker-compose.integration.yml}"

# 통합 테스트 실패 시 현재 build image를 삭제할지 여부.
# Jenkinsfile에서 실패와 중단 상황에 true로 넘긴다.
REMOVE_CURRENT_IMAGES="${REMOVE_CURRENT_IMAGES:-false}"

# 성공한 main 통합 테스트 image 보존 개수.
# 현재 정책은 최신 성공 image 1개만 보존한다.
KEEP_RECENT="${KEEP_RECENT:-1}"

# 통합 테스트 image 이름 접두어.
# Jenkins main build에서 collision-integration-main-<BUILD_NUMBER> 형태를 사용한다.
INTEGRATION_IMAGE_PREFIX="${INTEGRATION_IMAGE_PREFIX:-collision-integration-main}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty. Skip cleanup to avoid deleting wrong resources."
  exit 0
fi

echo "[integration-cleanup] compose project: ${COMPOSE_PROJECT_NAME}"
echo "[integration-cleanup] remove current images: ${REMOVE_CURRENT_IMAGES}"
echo "[integration-cleanup] keep recent successful images: ${KEEP_RECENT}"
echo "[integration-cleanup] image prefix: ${INTEGRATION_IMAGE_PREFIX}"

# 현재 통합 테스트 project에 속한 컨테이너, 네트워크, 테스트 DB volume만 삭제한다.
# 테스트 실행 상태는 다음 실행에 영향을 주면 안 되므로 매번 삭제한다.
# Jenkins home volume, 운영 DB volume, 운영 데이터 volume은 이 project name에 속하지 않으므로 삭제 대상이 아니다.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${INTEGRATION_COMPOSE_FILE}" \
  down -v --remove-orphans || true

# 통합 테스트가 실패한 경우 현재 build image를 삭제한다.
# image build는 성공했더라도 health/log 검증에서 실패한 image는 신뢰하지 않는다.
# build cache는 삭제하지 않으므로 다음 build 속도 개선 여지는 남긴다.
if [ "${REMOVE_CURRENT_IMAGES}" = "true" ]; then
  echo "[integration-cleanup] remove current failed build images"

  docker rmi "${COMPOSE_PROJECT_NAME}-backend:latest" || true
  docker rmi "${COMPOSE_PROJECT_NAME}-inference:latest" || true
  docker rmi "${COMPOSE_PROJECT_NAME}-mock-camera:latest" || true

  echo "[integration-cleanup] current failed images removed"
else
  echo "[integration-cleanup] keep current successful build images"
fi

# 성공 image 보존 정책 적용.
# 성공한 main 통합 테스트 로컬 image는 최신 1개만 남기고 오래된 image를 자동 삭제한다.
# 이 정리는 Jenkins 서버 로컬 Docker image 전용이며 Registry image는 건드리지 않는다.
if [ -f scripts/integration/cleanup-integration-docker.sh ]; then
  INTEGRATION_IMAGE_PREFIX="${INTEGRATION_IMAGE_PREFIX}" \
  KEEP_RECENT="${KEEP_RECENT}" \
  sh scripts/integration/cleanup-integration-docker.sh || true
fi

echo "[integration-cleanup] done"

exit 0