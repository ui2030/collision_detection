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

# inference가 mock RTSP를 읽고 backend에 WebSocket으로 연결할 시간을 준다.
# 현재 1차 통합 테스트는 dummy DetectionFrame 기반이므로 결과 API 대신 로그로 흐름을 확인한다.
sleep 20

INFERENCE_LOG="$(docker compose -p "${COMPOSE_PROJECT_NAME}" -f "${APP_COMPOSE_FILE}" -f "${INTEGRATION_COMPOSE_FILE}" logs --no-color inference)"
BACKEND_LOG="$(docker compose -p "${COMPOSE_PROJECT_NAME}" -f "${APP_COMPOSE_FILE}" -f "${INTEGRATION_COMPOSE_FILE}" logs --no-color backend)"

echo "[integration-log] inference log tail"
echo "${INFERENCE_LOG}" | tail -n 80

echo "[integration-log] backend log tail"
echo "${BACKEND_LOG}" | tail -n 80

# mock RTSP 수신 확인.
# server.py의 rtsp_loop가 mock-camera에 연결되면 이 로그가 출력된다.
# 한글 grep이 불안정하면 server.py에 영어 로그를 추가한 뒤 "rtsp_loop connected"로 바꾼다.
echo "${INFERENCE_LOG}" | grep "RTSP 연결 성공"

# backend ingest endpoint 연결 확인.
# 현재 backend는 Uvicorn WebSocket accept 로그로 /internal/ingest 연결을 확인할 수 있다.
echo "${BACKEND_LOG}" | grep "WebSocket /internal/ingest"

# backend WebSocket 연결 open 확인.
# inference producer와 backend의 WebSocket 연결이 실제로 열렸는지 확인한다.
echo "${BACKEND_LOG}" | grep "connection open"

echo "[integration-log] mock RTSP pipeline check passed"