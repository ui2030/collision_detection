#!/bin/sh
# Jenkins 기본 CI에서 backend와 lightweight inference 이미지를 빌드하는 스크립트

set -e

: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# 기본 CI 검증 대상 빌드.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  build backend inference