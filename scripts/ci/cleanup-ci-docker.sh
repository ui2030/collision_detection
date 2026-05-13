#!/bin/sh
# Jenkins CI에서 누적된 Docker 이미지와 build cache를 안전하게 정리하는 스크립트

set +e

echo "[cleanup-ci-docker] docker usage before cleanup"
docker system df

echo "[cleanup-ci-docker] CI containers check"
docker ps -a --filter "name=collision-ci"

echo "[cleanup-ci-docker] CI volumes check"
docker volume ls | grep "collision-ci" || true

echo "[cleanup-ci-docker] CI networks check"
docker network ls | grep "collision-ci" || true

echo "[cleanup-ci-docker] remove CI build images"

# CI 빌드별 backend/inference 이미지 정리.
docker images --format "{{.Repository}}:{{.Tag}}" \
  | grep "^collision-ci-.*-\(backend\|inference\):latest$" \
  | xargs -r docker rmi

echo "[cleanup-ci-docker] remove smoke test images"

# build 번호별 smoke 이미지 정리.
docker images --format "{{.Repository}}:{{.Tag}}" \
  | grep "^collision-ci-smoke:" \
  | xargs -r docker rmi

echo "[cleanup-ci-docker] remove dangling images"

# 이름 없는 이미지 정리.
docker image prune -f

echo "[cleanup-ci-docker] remove unused build cache"

# 사용하지 않는 build cache 정리.
docker builder prune -f

echo "[cleanup-ci-docker] docker usage after cleanup"
docker system df

echo "[cleanup-ci-docker] done"

exit 0