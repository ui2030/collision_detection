#!/bin/sh
# 운영 서버에서 Docker Hub 이미지를 pull하고 컨테이너를 갱신하는 스크립트

set -e

ENV_FILE="${ENV_FILE:-.env.prod}"
PROD_COMPOSE_FILE="${PROD_COMPOSE_FILE:-docker-compose.prod.yml}"

# 운영 환경 변수 파일 존재 확인.
# 이 파일이 없으면 DB 비밀번호와 IMAGE_TAG를 알 수 없어 배포를 중단.
if [ ! -f "${ENV_FILE}" ]; then
  echo "ERROR: ${ENV_FILE} file not found."
  exit 1
fi

# 운영 Compose 파일 존재 확인.
if [ ! -f "${PROD_COMPOSE_FILE}" ]; then
  echo "ERROR: ${PROD_COMPOSE_FILE} file not found."
  exit 1
fi

# 운영 서버는 build하지 않고 Registry image만 pull.
docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  pull

# pull한 image 기준으로 컨테이너 갱신.
docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  up -d

# 배포 상태 확인.
docker compose \
  --env-file "${ENV_FILE}" \
  -f "${PROD_COMPOSE_FILE}" \
  ps