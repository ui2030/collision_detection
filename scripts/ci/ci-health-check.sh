#!/bin/sh
# Jenkins 기본 CI에서 backend와 inference health endpoint를 검증하는 스크립트

set -e

: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# 서비스 기동 대기.
sleep 10

# backend health 확인.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  exec -T backend \
  python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=10); print(r.status, r.read().decode())"

# inference health 확인.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  exec -T inference \
  python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=10); print(r.status, r.read().decode())"