import asyncio
import random
from contextlib import asynccontextmanager, suppress

import cv2
from fastapi import FastAPI
from pydantic import BaseModel

RTSP_URL = "rtsp://mock-camera:8554/test-cam"
RECONNECT_DELAY = 3  # seconds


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
                ret, _frame = cap.read()
                if not ret:
                    print("[cam] 프레임 읽기 실패 — 재연결")
                    break
                frame_count += 1
                risk_score = random.randint(0, 100)
                print(f"[cam] frame={frame_count} risk={risk_score}")
                await asyncio.sleep(0)  # 이벤트 루프 양보
        finally:
            cap.release()

        await asyncio.sleep(RECONNECT_DELAY)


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


@app.post("/infer")
def infer(req: InferRequest) -> dict:
    return {"events": [], "total_frames": 0, "fps": 0.0, "video_path": req.video_path}
