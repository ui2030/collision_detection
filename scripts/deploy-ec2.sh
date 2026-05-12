#!/usr/bin/env bash
# EC2 서버에서 main 브랜치 최신 코드를 받아 애플리케이션 컨테이너를 재배포하는 스크립트
set -euo pipefail

APP_DIR="/opt/collision_detection"

cd "$APP_DIR"

# main 최신 코드 반영.
git fetch origin
git checkout main
git pull origin main

# 운영 compose 조합 검증.
docker compose -f docker-compose.yml -f docker-compose.prod.yml config

# 운영 컨테이너 재빌드 및 재시작.
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# 사용하지 않는 dangling 이미지 정리.
docker image prune -f