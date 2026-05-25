#!/usr/bin/env bash
# 카메라 한 대 추가 스크립트.
#
# 사용법:
#   ./scripts/deploy/add-camera.sh /path/to/video.mp4
#
# 실행하면 자동으로:
#   1. data/video/ 에 영상 파일 복사 (cam{N}.mp4 으로 이름 통일)
#   2. infra/mediamtx/mediamtx.yml 에 RTSP 경로 2줄 추가
#   3. docker-compose.yml / docker-compose.prod.yml 의 RTSP_URLS 에 URL 추가

set -euo pipefail

VIDEO_FILE="${1:?사용법: $0 <video.mp4>}"

if [ ! -f "$VIDEO_FILE" ]; then
  echo "오류: 파일을 찾을 수 없습니다 — $VIDEO_FILE" >&2
  exit 1
fi

# 스크립트 위치 기준 → 프로젝트 루트로 이동
cd "$(dirname "$0")/../.."

# 현재 등록된 카메라 수로 다음 번호 결정
# mediamtx.yml 에서 "  test-cam" 으로 시작하는 줄 개수 = 현재 카메라 수
CAM_COUNT=$(grep -c "^  test-cam" infra/mediamtx/mediamtx.yml 2>/dev/null || echo 0)
NEXT_NUM=$((CAM_COUNT + 1))
CAM_NAME="test-cam${NEXT_NUM}"
VIDEO_NAME="cam${NEXT_NUM}.mp4"
RTSP_URL="rtsp://mock-camera:8554/${CAM_NAME}"

echo "▶ 카메라 ${NEXT_NUM}번 추가 중..."
echo "   영상: $(basename "$VIDEO_FILE") → data/video/${VIDEO_NAME}"
echo "   RTSP: ${RTSP_URL}"
echo ""

# ── 1. 영상 파일 복사 ───────────────────────────────────────────────────────
mkdir -p data/video
cp "$VIDEO_FILE" "data/video/${VIDEO_NAME}"
echo "✔ [1/3] data/video/${VIDEO_NAME} 복사 완료"

# ── 2. mediamtx.yml 경로 추가 ──────────────────────────────────────────────
cat >> infra/mediamtx/mediamtx.yml << EOF
  ${CAM_NAME}:
    runOnInit: "ffmpeg -re -stream_loop -1 -i /video/${VIDEO_NAME} -c copy -f rtsp rtsp://localhost:8554/${CAM_NAME}"
    runOnInitRestart: yes
EOF
echo "✔ [2/3] mediamtx.yml 에 ${CAM_NAME} 경로 추가 완료"

# ── 3. RTSP_URLS 에 새 URL 추가 ────────────────────────────────────────────
# docker-compose.yml  → RTSP_URLS=${RTSP_URLS:-url1,url2}  형식
# docker-compose.prod.yml → RTSP_URLS=url1,url2             형식
# 두 형식 모두 처리: } 앞 또는 줄 끝에 ,newurl 추가
NEW_URL="$RTSP_URL" python3 -c "
import os, sys

new_url = os.environ['NEW_URL']
files = ['docker-compose.yml', 'docker-compose.prod.yml']

for fname in files:
    try:
        lines = open(fname).readlines()
    except FileNotFoundError:
        continue
    out = []
    for line in lines:
        if 'RTSP_URLS=' in line and 'rtsp://' in line:
            stripped = line.rstrip('\n')
            tail = stripped.rstrip()
            if tail.endswith('}'):
                line = tail[:-1] + ',' + new_url + '}\n'
            else:
                line = tail + ',' + new_url + '\n'
        out.append(line)
    open(fname, 'w').writelines(out)
    print(f'✔ [3/3] {fname} RTSP_URLS 업데이트 완료')
"

echo ""
echo "✅ 카메라 ${NEXT_NUM}번 추가 완료!"
echo ""
echo "남은 작업:"
echo "  1. mock-camera 이미지 빌드 + 푸시 (mediamtx.yml 바뀜):"
echo "     docker buildx build --platform linux/amd64 \\"
echo "       -t yunseok716/collision-mock-camera:main-<git-short-sha> \\"
echo "       -f infra/mediamtx/Dockerfile . --push"
echo ""
echo "  2. EC2 에 영상 동기화 + 컨테이너 재시작:"
echo "     ./scripts/deploy/sync-videos.sh"
