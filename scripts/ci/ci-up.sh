#!/bin/sh
# Jenkins 기본 CI에서 postgres, lightweight inference, backend를 실행하는 스크립트

set -e

: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# --wait: postgres healthy + backend/inference running 확인 후 리턴.
# postgres 초기화가 느릴 때 health-check 스크립트가 미리 실행되는 문제 방지.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  up -d --wait postgres inference backend