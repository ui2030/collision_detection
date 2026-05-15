# mediamtx 이미지 — ffmpeg + mediamtx 바이너리 + 영상 파일을 한 이미지에 포함.
# docker compose up 하나로 영상 스트리밍까지 동작.
#
# 빌드 컨텍스트는 프로젝트 루트(.)로 지정해야 data/video/ 에 접근 가능:
#   docker buildx build --platform linux/amd64 \
#     -t leo4study/collision-mock-camera:latest \
#     -f infra/mediamtx/Dockerfile . --push
FROM alpine:3.19
RUN apk add --no-cache ffmpeg
COPY --from=bluenviron/mediamtx:latest /mediamtx /mediamtx
COPY infra/mediamtx/mediamtx.yml /mediamtx.yml
COPY data/video/test.mp4 /video/test.mp4
COPY data/video/test3.mp4 /video/test3.mp4
ENTRYPOINT ["/mediamtx"]
