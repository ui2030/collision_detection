#!/bin/sh
# 통합 테스트 종료 후 컨테이너, 네트워크, 테스트 볼륨, 로컬 image 보존 정책을 처리하는 스크립트

set +e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
INTEGRATION_COMPOSE_FILE="${INTEGRATION_COMPOSE_FILE:-docker-compose.integration.yml}"

# 실패한 현재 build image를 삭제할지 여부.
# Jenkinsfile에서 통합 테스트 실패 시 true로 넘긴다.
REMOVE_CURRENT_IMAGES="${REMOVE_CURRENT_IMAGES:-false}"

# 성공한 main 통합 테스트 image 보존 개수.
# 성공 시 cleanup-integration-docker.sh에서 사용한다.
KEEP_RECENT="${KEEP_RECENT:-2}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty. Skip cleanup to avoid deleting wrong resources."
  exit 0
fi

echo "[integration-cleanup] compose project: ${COMPOSE_PROJECT_NAME}"
echo "[integration-cleanup] remove current images: ${REMOVE_CURRENT_IMAGES}"
echo "[integration-cleanup] keep recent successful images: ${KEEP_RECENT}"

# 현재 통합 테스트 project에 속한 컨테이너, 네트워크, 테스트 DB volume만 삭제한다.
# - 컨테이너/네트워크/테스트 volume은 매 실행마다 새로 시작해야 테스트 오염을 막을 수 있다.
# - Jenkins home volume, 운영 DB volume, 운영 데이터 volume은 이 project name에 속하지 않으므로 삭제 대상이 아니다.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${INTEGRATION_COMPOSE_FILE}" \
  down -v --remove-orphans || true

# 통합 테스트가 실패한 경우 현재 build image를 삭제한다.
# 이유:
# - image build는 성공했지만 health/log 검증에서 실패한 image가 남을 수 있다.
# - 실패 image를 다음 검증에서 재사용하면 같은 문제가 반복될 수 있다.
# - build cache는 삭제하지 않으므로 다음 build 속도 개선 여지는 남긴다.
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
# main 통합 테스트에서 성공한 로컬 image만 최근 KEEP_RECENT개 build로 제한한다.
# 이 스크립트는 Registry image를 건드리지 않고, Jenkins 서버 로컬 Docker image만 정리한다.
if [ -f scripts/integration/cleanup-integration-docker.sh ]; then
  KEEP_RECENT="${KEEP_RECENT}" sh scripts/integration/cleanup-integration-docker.sh || true
fi

echo "[integration-cleanup] done"

exit 0