# mediamtx 이미지는 scratch 기반 (쉘 없음) → Alpine에서 ffmpeg 설치 후 바이너리 복사
FROM alpine:3.19
RUN apk add --no-cache ffmpeg
COPY --from=bluenviron/mediamtx:latest /mediamtx /mediamtx
ENTRYPOINT ["/mediamtx"]
