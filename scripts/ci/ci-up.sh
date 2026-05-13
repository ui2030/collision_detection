#!/bin/sh
# Jenkins 기본 CI에서 postgres, lightweight inference, backend를 실행하는 스크립트

set -e

: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# backend 의존성 순서에 맞춰 기본 CI 서비스 실행.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  up -d postgres inference backend