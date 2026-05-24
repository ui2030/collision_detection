#!/bin/sh
# 운영 서버에서 IMAGE_TAG를 이전 값으로 되돌리고 컨테이너를 재기동하는 스크립트

set -e

ENV_FILE="${ENV_FILE:-.env.prod}"
PROD_COMPOSE_FILE="${PROD_COMPOSE_FILE:-docker-compose.prod.yml}"

# 되돌릴 image tag를 명시하지 않으면 rollback 대상이 불명확하므로 중단.
if [ -z "${ROLLBACK_IMAGE_TAG:-}" ]; then
  echo "ERROR: ROLLBACK_IMAGE_TAG is required."
  echo "Usage: ROLLBACK_IMAGE_TAG=main-abcdef1 sh scripts/deploy/rollback-prod.sh"
  exit 1
fi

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

# .env.prod의 IMAGE_TAG를 rollback 대상 tag로 변경.
if grep -q '^IMAGE_TAG=' "${ENV_FILE}"; then
  sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=${ROLLBACK_IMAGE_TAG}/" "${ENV_FILE}"
else
  echo "IMAGE_TAG=${ROLLBACK_IMAGE_TAG}" >> "${ENV_FILE}"
fi

# rollback image pull.
docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  pull

# rollback image로 컨테이너 재기동.
docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  up -d

# rollback 후 health check.
sh scripts/deploy/check-prod-health.sh