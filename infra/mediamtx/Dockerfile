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

# data/video/ 의 모든 mp4 를 image 의 /video/ 로 복사.
# 와일드카드 — 어떤 mp4 든 (test5.mp4, test6.mp4 등) 자동 포함.
# dev: docker-compose.override.yml 의 bind-mount 가 이걸 덮어쓰니 무관.
# prod: 이 COPY 가 image 안에 mp4 영구 박음 (image 만으로 자기완결적 배포).
# 빌드 시점에 data/video/ 안에 mp4 가 최소 1개는 있어야 함 (없으면 빌드 실패 — 의도된 가드).
COPY data/video/*.mp4 /video/

ENTRYPOINT ["/mediamtx"]
