#!/bin/sh
# Jenkins 기본 CI에서 frontend, backend, lightweight inference 이미지를 빌드하는 스크립트

set -e

# Compose project name 누락 방지.
# 이 값이 없으면 cleanup 대상이 꼬일 수 있어 바로 실패시킴.
: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# 기본 CI 검증 대상 빌드.
# frontend: React TypeScript build와 Nginx runtime image 생성 확인.
# backend: FastAPI backend image 생성 확인.
# inference: CI용 lightweight inference image 생성 확인.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  build frontend backend inference