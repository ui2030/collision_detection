#!/bin/sh
# 운영 서버 배포 후 backend와 inference health endpoint를 확인하는 스크립트

set -e

ENV_FILE="${ENV_FILE:-.env.prod}"
PROD_COMPOSE_FILE="${PROD_COMPOSE_FILE:-docker-compose.prod.yml}"

# 운영 환경 변수 파일 확인.
if [ ! -f "${ENV_FILE}" ]; then
  echo "ERROR: ${ENV_FILE} file not found."
  exit 1
fi

# 운영 Compose 파일 확인.
if [ ! -f "${PROD_COMPOSE_FILE}" ]; then
  echo "ERROR: ${PROD_COMPOSE_FILE} file not found."
  exit 1
fi

echo "Waiting for backend /health ..."
WAITED=0

# backend 컨테이너 내부에서 health endpoint 확인.
# host port가 닫혀 있어도 컨테이너 내부 검사는 가능.
until docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  exec -T backend \
  python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=5); print(r.status, r.read().decode())" 2>/dev/null; do
  sleep 3
  WAITED=$((WAITED + 3))
  echo "  backend not ready yet (${WAITED}s elapsed) ..."

  # backend가 90초 안에 준비되지 않으면 배포 실패로 판단.
  if [ "${WAITED}" -ge 90 ]; then
    echo "ERROR: backend health check timed out after 90s"
    exit 1
  fi
done

echo "Waiting for inference /health ..."
WAITED=0

# inference 컨테이너 내부에서 health endpoint 확인.
until docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  exec -T inference \
  python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5); print(r.status, r.read().decode())" 2>/dev/null; do
  sleep 3
  WAITED=$((WAITED + 3))
  echo "  inference not ready yet (${WAITED}s elapsed) ..."

  # inference가 90초 안에 준비되지 않으면 배포 실패로 판단.
  if [ "${WAITED}" -ge 90 ]; then
    echo "ERROR: inference health check timed out after 90s"
    exit 1
  fi
done

echo "Production health check passed."