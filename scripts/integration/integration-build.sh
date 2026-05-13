#!/bin/sh
# 통합 테스트에서 사용할 실제 backend/inference 이미지를 빌드하는 스크립트

set -e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
INTEGRATION_COMPOSE_FILE="${INTEGRATION_COMPOSE_FILE:-docker-compose.integration.yml}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty."
  exit 1
fi

echo "[integration-build] compose project: ${COMPOSE_PROJECT_NAME}"

# frontend는 이번 통합 테스트 범위에서 제외한다.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${INTEGRATION_COMPOSE_FILE}" \
  build backend inference mock-camera