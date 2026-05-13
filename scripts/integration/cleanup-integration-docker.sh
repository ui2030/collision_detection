#!/bin/sh
# 성공한 main 통합 테스트 로컬 Docker 이미지를 최근 N개 build만 남기고 정리하는 스크립트

set -e

# 보존할 성공 build 개수.
# 기본값 1개: 최신 성공 image와 직전 성공 image를 남겨 실패 분석 여지를 둔다.
KEEP_RECENT="${KEEP_RECENT:-1}"

echo "[integration-docker-cleanup] keep recent successful build groups: ${KEEP_RECENT}"

# Jenkins main 통합 테스트에서 생성된 로컬 image만 찾는다.
# 예:
# - collision-ci-main-12-backend:latest
# - collision-ci-main-12-inference:latest
# - collision-ci-main-12-mock-camera:latest
#
# 중요:
# - 이 스크립트는 Jenkins 서버의 로컬 Docker image만 정리한다.
# - AWS ECR, GHCR, Docker Hub 같은 Registry image는 삭제하지 않는다.
# - Jenkins home volume, 운영 volume, 운영 image는 삭제하지 않는다.
IMAGES="$(
  docker images --format '{{.Repository}}:{{.Tag}}' \
    | grep '^collision-ci-main-[0-9]\+-\(backend\|inference\|mock-camera\):latest$' \
    || true
)"

if [ -z "${IMAGES}" ]; then
  echo "[integration-docker-cleanup] no main integration images found"
  exit 0
fi

# image 이름에서 Jenkins build number만 추출한다.
# 예: collision-ci-main-12-inference:latest → 12
BUILD_NUMBERS="$(
  echo "${IMAGES}" \
    | sed -E 's/^collision-ci-main-([0-9]+)-(backend|inference|mock-camera):latest$/\1/' \
    | sort -nr \
    | uniq
)"

echo "[integration-docker-cleanup] found build numbers"
echo "${BUILD_NUMBERS}"

# 최신 build number KEEP_RECENT개만 보존 대상으로 선정한다.
KEEP_BUILDS="$(
  echo "${BUILD_NUMBERS}" \
    | head -n "${KEEP_RECENT}"
)"

echo "[integration-docker-cleanup] keep build numbers"
echo "${KEEP_BUILDS}"

# 보존 대상이 아닌 오래된 main 통합 테스트 image만 삭제한다.
echo "${BUILD_NUMBERS}" | while read -r BUILD_NO; do
  if echo "${KEEP_BUILDS}" | grep -qx "${BUILD_NO}"; then
    echo "[integration-docker-cleanup] keep build ${BUILD_NO}"
    continue
  fi

  echo "[integration-docker-cleanup] remove old successful build ${BUILD_NO}"

  docker rmi "collision-ci-main-${BUILD_NO}-backend:latest" || true
  docker rmi "collision-ci-main-${BUILD_NO}-inference:latest" || true
  docker rmi "collision-ci-main-${BUILD_NO}-mock-camera:latest" || true
done

echo "[integration-docker-cleanup] done"