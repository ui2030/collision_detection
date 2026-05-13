#!/bin/sh
# Jenkins 기본 CI에서 backend와 inference health endpoint를 검증하는 스크립트

set -e

: "${COMPOSE_PROJECT_NAME:?COMPOSE_PROJECT_NAME is required}"

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
CI_COMPOSE_FILE="${CI_COMPOSE_FILE:-docker-compose.ci.yml}"

# 서비스 기동 대기.
sleep 10

# backend health 확인 — 최대 60초 재시도 (postgres 초기화 지연 대응).
echo "Waiting for backend /health ..."
WAITED=0
until docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  exec -T backend \
  python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=5); print(r.status, r.read().decode())" 2>/dev/null; do
  sleep 3
  WAITED=$((WAITED + 3))
  echo "  backend not ready yet (${WAITED}s elapsed) ..."
  if [ "$WAITED" -ge 60 ]; then
    echo "ERROR: backend health check timed out after 60s"
    exit 1
  fi
done

# inference health 확인.
echo "Waiting for inference /health ..."
WAITED=0
until docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${CI_COMPOSE_FILE}" \
  exec -T inference \
  python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5); print(r.status, r.read().decode())" 2>/dev/null; do
  sleep 3
  WAITED=$((WAITED + 3))
  echo "  inference not ready yet (${WAITED}s elapsed) ..."
  if [ "$WAITED" -ge 60 ]; then
    echo "ERROR: inference health check timed out after 60s"
    exit 1
  fi
done