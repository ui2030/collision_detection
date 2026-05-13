#!/bin/sh
# 통합 테스트에서 backend와 inference health endpoint를 재시도 방식으로 검증하는 스크립트

set -e

APP_COMPOSE_FILE="${APP_COMPOSE_FILE:-docker-compose.yml}"
INTEGRATION_COMPOSE_FILE="${INTEGRATION_COMPOSE_FILE:-docker-compose.integration.yml}"

if [ -z "${COMPOSE_PROJECT_NAME:-}" ]; then
  echo "COMPOSE_PROJECT_NAME is empty."
  exit 1
fi

echo "[integration-health] compose project: ${COMPOSE_PROJECT_NAME}"

check_health() {
  SERVICE_NAME="$1"
  URL="$2"

  echo "[integration-health] check ${SERVICE_NAME}: ${URL}"

  # 컨테이너는 started 상태여도 애플리케이션 서버가 아직 listen 중이 아닐 수 있다.
  # 그래서 1회 요청으로 판단하지 않고 최대 30회까지 재시도한다.
  for i in $(seq 1 30); do
    if docker compose \
      -p "${COMPOSE_PROJECT_NAME}" \
      -f "${APP_COMPOSE_FILE}" \
      -f "${INTEGRATION_COMPOSE_FILE}" \
      exec -T "${SERVICE_NAME}" \
      python -c "import urllib.request; r=urllib.request.urlopen('${URL}', timeout=5); print(r.status, r.read().decode())"; then
      echo "[integration-health] ${SERVICE_NAME} health passed"
      return 0
    fi

    echo "[integration-health] ${SERVICE_NAME} not ready. retry ${i}/30"
    sleep 2
  done

  echo "[integration-health] ${SERVICE_NAME} health failed"
  return 1
}

# backend 준비 확인.
# backend 컨테이너 내부에서 127.0.0.1:8080으로 자기 자신의 FastAPI health endpoint를 확인한다.
check_health backend "http://127.0.0.1:8080/health"

# inference 준비 확인.
# inference 컨테이너 내부에서 127.0.0.1:8000으로 자기 자신의 FastAPI health endpoint를 확인한다.
check_health inference "http://127.0.0.1:8000/health"