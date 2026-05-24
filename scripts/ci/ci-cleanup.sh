#!/bin/sh
# Jenkins CI가 만든 임시 컨테이너, 네트워크, 볼륨을 정리하는 스크립트

set +e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty. Skip cleanup to avoid deleting wrong resources."
  exit 0
fi

echo "[cleanup] compose project: ${COMPOSE_PROJECT_NAME}"

# CI 컨테이너, 네트워크, 테스트 DB 볼륨 정리.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  down -v --remove-orphans || true

# 이번 CI build에서 생성된 compose 이미지 정리.
docker rmi "${COMPOSE_PROJECT_NAME}-frontend:latest" || true
docker rmi "${COMPOSE_PROJECT_NAME}-backend:latest" || true
docker rmi "${COMPOSE_PROJECT_NAME}-inference:latest" || true

# 임시 Dockerfile 정리.
rm -f .ci-smoke.Dockerfile || true
rm -f .ci-python-lint.Dockerfile || true

echo "[cleanup] done"

# cleanup 단계 자체는 항상 성공으로 종료.
exit 0