#!/bin/sh
# 성공한 main 통합 테스트 로컬 Docker 이미지를 최신 1개만 남기고 정리하는 스크립트

set -e

# 최신 성공 build 1개만 보존한다.
# 목적은 다음 main 통합 테스트 build 속도 개선이며, 디스크 사용량 증가는 최소화한다.
KEEP_RECENT="${KEEP_RECENT:-1}"

# 통합 테스트 image 이름 접두어.
# Jenkinsfile에서 INTEGRATION_PROJECT_NAME을 collision-integration-main-<BUILD_NUMBER> 형태로 만든다.
IMAGE_PREFIX="${INTEGRATION_IMAGE_PREFIX:-collision-integration-main}"

echo "[integration-docker-cleanup] keep recent successful build groups: ${KEEP_RECENT}"
echo "[integration-docker-cleanup] image prefix: ${IMAGE_PREFIX}"

# Jenkins main 통합 테스트에서 생성된 로컬 Docker image만 찾는다.
# 예시.
# collision-integration-main-15-backend:latest
# collision-integration-main-15-inference:latest
# collision-integration-main-15-mock-camera:latest
#
# 이 스크립트는 Jenkins 서버 로컬 Docker image만 정리한다.
# Registry image, Jenkins home volume, 운영 volume, 운영 image는 삭제하지 않는다.
IMAGES="$(
  docker images --format '{{.Repository}}:{{.Tag}}' \
    | grep "^${IMAGE_PREFIX}-[0-9]\+-\(backend\|inference\|mock-camera\):latest$" \
    || true
)"

if [ -z "${IMAGES}" ]; then
  echo "[integration-docker-cleanup] no main integration images found"
  exit 0
fi

# image 이름에서 Jenkins build number만 추출한다.
# 예시.
# collision-integration-main-15-inference:latest -> 15
BUILD_NUMBERS="$(
  echo "${IMAGES}" \
    | sed -E "s/^${IMAGE_PREFIX}-([0-9]+)-(backend|inference|mock-camera):latest$/\1/" \
    | sort -nr \
    | uniq
)"

echo "[integration-docker-cleanup] found build numbers"
echo "${BUILD_NUMBERS}"

# 최신 성공 build number 1개만 보존 대상으로 선정한다.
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

  docker rmi "${IMAGE_PREFIX}-${BUILD_NO}-backend:latest" || true
  docker rmi "${IMAGE_PREFIX}-${BUILD_NO}-inference:latest" || true
  docker rmi "${IMAGE_PREFIX}-${BUILD_NO}-mock-camera:latest" || true
done

echo "[integration-docker-cleanup] done"