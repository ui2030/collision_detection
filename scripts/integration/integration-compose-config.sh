#!/bin/sh
# 통합 테스트 Compose 최종 설정을 검증하는 스크립트

set -e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
INTEGRATION_COMPOSE_FILE="${INTEGRATION_COMPOSE_FILE:-docker-compose.integration.yml}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty."
  exit 1
fi

echo "[integration-config] compose project: ${COMPOSE_PROJECT_NAME}"

docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${INTEGRATION_COMPOSE_FILE}" \
  config