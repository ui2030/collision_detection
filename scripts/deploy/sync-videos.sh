#!/usr/bin/env bash
# EC2 로 영상 파일을 동기화하고 mock-camera 컨테이너를 재시작하는 스크립트.
#
# 사용법:
#   EC2_HOST=ubuntu@1.2.3.4 PEM_KEY=/path/to/key.pem ./scripts/deploy/sync-videos.sh
#   EC2_HOST=ubuntu@1.2.3.4 PEM_KEY=/path/to/key.pem RESTART=false ./scripts/deploy/sync-videos.sh
#
# 환경변수:
#   EC2_HOST  — EC2 접속 주소. 예: ubuntu@1.2.3.4
#   PEM_KEY   — SSH 개인키 파일 경로. 예: ~/.ssh/prod.pem
#   VIDEO_DIR — 로컬 영상 디렉토리. 기본: data/video
#   RESTART   — 업로드 후 mock-camera 재시작 여부. 기본: true

set -euo pipefail

# EC2_HOST="${EC2_HOST:-ubuntu@13.125.86.8}"
# PEM_KEY="${PEM_KEY:-docker_test_pem.pem}"
EC2_HOST="${EC2_HOST:-}"
PEM_KEY="${PEM_KEY:-}"
VIDEO_DIR="${VIDEO_DIR:-data/video}"
RESTART="${RESTART:-true}"

# 운영 서버 주소는 명령 실행 시 명시.
if [ -z "$EC2_HOST" ]; then
  echo "오류: EC2_HOST 환경변수가 필요합니다. 예: EC2_HOST=ubuntu@1.2.3.4" >&2
  exit 1
fi

# SSH 개인키 경로는 명령 실행 시 명시.
if [ -z "$PEM_KEY" ]; then
  echo "오류: PEM_KEY 환경변수가 필요합니다. 예: PEM_KEY=~/.ssh/prod.pem" >&2
  exit 1
fi

# 잘못된 키 경로로 rsync가 실패하기 전에 먼저 확인.
if [ ! -f "$PEM_KEY" ]; then
  echo "오류: SSH 키 파일을 찾을 수 없습니다 — $PEM_KEY" >&2
  exit 1
fi

# 스크립트 위치 기준 → 프로젝트 루트로 이동
cd "$(dirname "$0")/../.."

echo "▶ 영상 파일 동기화: $VIDEO_DIR → $EC2_HOST:~/video/"

# rsync: 변경된 파일만 전송 (-u), 진행 표시 (--progress), 삭제된 파일 반영 (--delete)
rsync -avz --progress --delete \
  -e "ssh -i $PEM_KEY -o StrictHostKeyChecking=accept-new" \
  "$VIDEO_DIR/" \
  "$EC2_HOST:~/video/"

echo "✔ 동기화 완료"

if [ "$RESTART" = "true" ]; then
  echo "▶ mock-camera 재시작..."
  ssh -i "$PEM_KEY" -o StrictHostKeyChecking=accept-new "$EC2_HOST" \
    "docker compose -f docker-compose.prod.yml up -d --force-recreate mock-camera"
  echo "✔ mock-camera 재시작 완료"
fi
