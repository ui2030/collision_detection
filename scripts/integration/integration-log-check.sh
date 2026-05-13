#!/bin/sh
# mock RTSP 입력과 backend ingest 연결 로그를 검증하는 스크립트

set -e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
INTEGRATION_COMPOSE_FILE="${INTEGRATION_COMPOSE_FILE:-docker-compose.integration.yml}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty."
  exit 1
fi

echo "[integration-log] compose project: ${COMPOSE_PROJECT_NAME}"

# RTSP 송출, inference 재시도, backend WebSocket 연결 로그가 쌓일 시간을 준다.
# 현재 1차 통합 테스트는 dummy DetectionFrame 기반이므로 결과 API 대신 로그로 흐름을 확인한다.
sleep 30

echo "[integration-log] compose ps"
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${INTEGRATION_COMPOSE_FILE}" \
  ps

MOCK_CAMERA_LOG="$(docker compose -p "${COMPOSE_PROJECT_NAME}" -f "${APP_COMPOSE_FILE}" -f "${INTEGRATION_COMPOSE_FILE}" logs --no-color mock-camera)"
INFERENCE_LOG="$(docker compose -p "${COMPOSE_PROJECT_NAME}" -f "${APP_COMPOSE_FILE}" -f "${INTEGRATION_COMPOSE_FILE}" logs --no-color inference)"
BACKEND_LOG="$(docker compose -p "${COMPOSE_PROJECT_NAME}" -f "${APP_COMPOSE_FILE}" -f "${INTEGRATION_COMPOSE_FILE}" logs --no-color backend)"

echo "[integration-log] mock-camera log tail"
echo "${MOCK_CAMERA_LOG}" | tail -n 120

echo "[integration-log] inference log tail"
echo "${INFERENCE_LOG}" | tail -n 120

echo "[integration-log] backend log tail"
echo "${BACKEND_LOG}" | tail -n 120

# mock-camera 컨테이너가 테스트 시점에 살아 있는지 확인한다.
# 컨테이너가 내려가면 Docker DNS에서 mock-camera 이름이 사라질 수 있다.
docker compose \
  -p "${COMPOSE_PROJECT_NAME}" \
  -f "${APP_COMPOSE_FILE}" \
  -f "${INTEGRATION_COMPOSE_FILE}" \
  ps mock-camera | grep "Up"

# mock RTSP 수신 확인.
# 현재 server.py는 RTSP 연결 성공 시 아래 로그를 출력한다.
echo "${INFERENCE_LOG}" | grep "RTSP 연결 성공"

# backend ingest endpoint 연결 확인.
# 현재 backend는 Uvicorn WebSocket accept 로그로 /internal/ingest 연결을 확인할 수 있다.
echo "${BACKEND_LOG}" | grep "WebSocket /internal/ingest"

# backend WebSocket 연결 open 확인.
echo "${BACKEND_LOG}" | grep "connection open"

echo "[integration-log] mock RTSP pipeline check passed"