import asyncio
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

import cv2
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

RTSP_URL = "rtsp://mock-camera:8554/test-cam"
RECONNECT_DELAY = 3  # seconds
STREAM_POLL_HZ = 30  # MJPEG generator 폴링 주기


@dataclass
class FrameSlot:
    """단일 슬롯 최신 프레임 저장소. RTSP 루프가 쓰고, MJPEG 핸들러가 읽음."""

    jpeg: bytes | None = None
    version: int = 0


frame_slot = FrameSlot()


async def rtsp_loop() -> None:
    frame_count = 0
    while True:
        cap = cv2.VideoCapture(RTSP_URL)
        if not cap.isOpened():
            print(f"[cam] 연결 실패 — {RECONNECT_DELAY}초 후 재시도")
            await asyncio.sleep(RECONNECT_DELAY)
            continue

        print(f"[cam] RTSP 연결 성공: {RTSP_URL}")
        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    print("[cam] 프레임 읽기 실패 — 재연결")
                    break
                frame_count += 1
                risk_score = random.randint(0, 100)

                ok, jpg = cv2.imencode(".jpg", frame)
                if ok:
                    frame_slot.jpeg = jpg.tobytes()
                    frame_slot.version += 1

                print(f"[cam] frame={frame_count} risk={risk_score}")
                await asyncio.sleep(0)  # 이벤트 루프 양보
        finally:
            cap.release()

        await asyncio.sleep(RECONNECT_DELAY)


async def mjpeg_generator() -> AsyncIterator[bytes]:
    last_seen = -1
    interval = 1.0 / STREAM_POLL_HZ
    while True:
        if frame_slot.version != last_seen and frame_slot.jpeg is not None:
            last_seen = frame_slot.version
            yield (b"--frame\r\n" b"Content-Type: image/jpeg\r\n\r\n" + frame_slot.jpeg + b"\r\n")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(rtsp_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Collision Detection Inference", lifespan=lifespan)


class InferRequest(BaseModel):
    video_path: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "inference"}


@app.get("/stream.mjpg")
def stream_mjpg() -> StreamingResponse:
    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/infer")
def infer(req: InferRequest) -> dict:
    return {"events": [], "total_frames": 0, "fps": 0.0, "video_path": req.video_path}
