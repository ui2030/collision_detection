#!/bin/sh
# Jenkins CI에서 Docker Compose 최종 설정을 검증하는 스크립트

set -e

# Compose project name 누락 방지.
: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# 기본 compose와 CI override를 합친 결과 확인.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  config