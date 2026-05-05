# 영상 클립 저장 전략 — ±5초 Pre/Post Buffer

> 위험 발생 시 사고 전후 영상을 클립으로 저장 — 사후 분석 + 학습 데이터.
> 어떻게 "과거 5초" 를 저장할지가 핵심 기술 과제.

---

## 1. 왜 단순 파일 저장이 안 되나

### 문제
충돌 위험 감지 시점 t 에서 t-5s ~ t+5s 영상이 필요.
- t+5s 는 미래 — 트리거 후 5초 더 기다리면 됨 (쉬움)
- **t-5s 는 과거** — 이미 지나간 frame 어떻게 저장? **이게 어려움**

### 단순 접근 (❌)
"위험 감지되면 그때부터 저장 시작" → t-5s 가 빠짐. 사고 발생 순간만 저장됨, 직전 상황 유실.

### 정답 패턴
**항상 최근 N초 frame 을 어딘가에 buffer 해두고**, 트리거 시 buffer + post-buffer 합쳐서 클립화.

---

## 2. 3가지 저장 전략 비교

| 전략 | 위치 | 메모리 | 디스크 | 본 pipeline I/O | 다중 카메라 |
|---|---|---|---|---|---|
| **A. Memory Ring Buffer** | RAM | 큼 (~1GB/카메라/10s) | 0 | 0 | 어려움 |
| **B. Disk Segment (ffmpeg)** | Disk | 0 | 회전 (자동 정리) | 별도 프로세스 | ✅ 강함 |
| **C. Hybrid (Redis Stream)** | Redis | 중간 | 가능 | 작음 | ✅ 강함 |

→ **B (ffmpeg segment) 가 NVR/dashcam 산업 표준**. 우리도 Phase 4+ 부터 이걸로.

---

## 3. A. Memory Ring Buffer (MVP 용)

### 작동
최근 N초 frame 을 deque 에 보관. 트리거 시 deque 내용 + 이후 frame → 영상 인코딩.

```python
from collections import deque
import cv2
import time
import threading

class MemoryRingBuffer:
    def __init__(self, fps=15, pre_seconds=5, post_seconds=5):
        self.maxlen = fps * pre_seconds
        self.buffer = deque(maxlen=self.maxlen)
        self.fps = fps
        self.post_seconds = post_seconds

    def push(self, frame, timestamp):
        self.buffer.append((timestamp, frame.copy()))  # 주의: copy 필수

    def trigger_save(self, output_path: str):
        """위험 감지 시 호출. pre-buffer 즉시 저장 + post-buffer 백그라운드 수집"""
        pre_frames = list(self.buffer)
        threading.Thread(
            target=self._collect_and_save,
            args=(pre_frames, output_path),
            daemon=True
        ).start()

    def _collect_and_save(self, pre_frames, output_path):
        # post-buffer 수집 (post_seconds 동안 새 frame 받기)
        post_frames = []
        start = time.time()
        # ... 별도 큐에서 post 수집 로직 필요 (생략) ...

        all_frames = pre_frames + post_frames

        # mp4 인코딩
        h, w = all_frames[0][1].shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        writer = cv2.VideoWriter(output_path, fourcc, self.fps, (w, h))
        for ts, frame in all_frames:
            writer.write(frame)
        writer.release()
```

### 장단점
**장점**:
- 단순. 의존성 0 (cv2 만)
- 즉시 추출 (디스크 I/O 없음)

**단점**:
- **메모리 폭발 위험**: 1080p × 30fps × 10초 ≈ **2 GB / 카메라**
- 카메라 N대 → N × 2GB
- 본 pipeline 과 같은 프로세스 → frame copy 부하
- 프로세스 죽으면 buffer 사라짐

### 권장
- **카메라 1대 + 720p + 10fps + 5초 버퍼** 정도까지 OK (~150MB)
- **MVP 검증용**. Phase 4 가면 B 로 전환.

---

## 4. B. Disk Segment (ffmpeg, 산업 표준) ⭐

### 작동

```
1. 별도 ffmpeg 프로세스가 RTSP 받아서 5초 segment mp4 로 계속 저장
   → buffer/seg_00001.mp4, seg_00002.mp4, ...
2. cron 또는 ring 으로 오래된 segment 자동 삭제 (최근 2분만 보존)
3. 본 pipeline 은 frame 만 처리, 저장은 신경 X
4. 위험 감지 시 t 기록 → worker 가 t±5s segment 골라서 ffmpeg concat
```

### ffmpeg segment 명령

```bash
ffmpeg -i rtsp://camera-ip/stream \
       -c copy \
       -f segment \
       -segment_time 5 \
       -reset_timestamps 1 \
       -strftime 1 \
       buffer/cam01_%Y%m%d_%H%M%S.mp4
```

옵션 의미:
- `-c copy`: re-encode X (CPU 0). RTSP 스트림 그대로 저장
- `-f segment`: segment muxer 사용
- `-segment_time 5`: 5초 단위 분할
- `-reset_timestamps 1`: 각 segment 의 timestamp 0초부터 다시 시작 (concat 시 매끄러움)
- `-strftime 1`: 파일명에 시간 포맷 사용

### Concat 명령

```bash
# list.txt 작성:
# file 'cam01_20251204_103025.mp4'
# file 'cam01_20251204_103030.mp4'
# file 'cam01_20251204_103035.mp4'

ffmpeg -f concat -safe 0 -i list.txt -c copy out.mp4
```

`-c copy` 라 빠름 (re-encode 없음).

### Python 워커 패턴

```python
import asyncio
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

class FFmpegSegmentWorker:
    def __init__(self, camera_id, rtsp_url, segment_dir, retention_minutes=2):
        self.camera_id = camera_id
        self.rtsp_url = rtsp_url
        self.segment_dir = Path(segment_dir)
        self.retention = retention_minutes
        self.segment_dir.mkdir(parents=True, exist_ok=True)
        self.process = None

    async def start(self):
        cmd = [
            "ffmpeg", "-i", self.rtsp_url,
            "-c", "copy",
            "-f", "segment", "-segment_time", "5",
            "-reset_timestamps", "1", "-strftime", "1",
            str(self.segment_dir / f"{self.camera_id}_%Y%m%d_%H%M%S.mp4"),
        ]
        self.process = await asyncio.create_subprocess_exec(
            *cmd, stderr=asyncio.subprocess.PIPE
        )

    async def cleanup_loop(self):
        while True:
            cutoff = datetime.now() - timedelta(minutes=self.retention)
            for f in self.segment_dir.glob(f"{self.camera_id}_*.mp4"):
                ts = self._parse_ts(f.name)
                if ts and ts < cutoff:
                    f.unlink()
            await asyncio.sleep(30)

    def _parse_ts(self, name):
        m = re.match(rf"{self.camera_id}_(\d{{8}}_\d{{6}})", name)
        return datetime.strptime(m.group(1), "%Y%m%d_%H%M%S") if m else None

    async def make_clip(self, event_time: datetime, output_path: str):
        """event_time ±5s 범위의 segment 들 합쳐 클립 생성"""
        # post-buffer 가 만들어질 때까지 대기 (event 시점 + 5초 + 약간)
        await asyncio.sleep(7)

        # event 시점 ±5초 segment 선택
        start = event_time - timedelta(seconds=5)
        end = event_time + timedelta(seconds=5)
        segments = sorted(
            f for f in self.segment_dir.glob(f"{self.camera_id}_*.mp4")
            if (ts := self._parse_ts(f.name)) and start <= ts <= end
        )

        # concat list 작성
        list_file = Path(f"/tmp/{self.camera_id}_{event_time.timestamp()}.txt")
        list_file.write_text("\n".join(f"file '{s.absolute()}'" for s in segments))

        # ffmpeg concat
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(list_file), "-c", "copy", output_path,
            stderr=asyncio.subprocess.PIPE
        )
        await proc.wait()
        list_file.unlink()
```

### 장단점
**장점**:
- **메모리 ~0** — 본 pipeline 영향 X
- **다중 카메라 / 다중 알람 동시 처리 가능**
- segment 자체가 백업 데이터 (NVR 효과)
- Crash 시 데이터 살아있음 (디스크니까)
- 산업 표준 — NVR / dashcam 모두 이 방식

**단점**:
- ffmpeg 프로세스 lifecycle 관리 (재시작/감시)
- 디스크 사용량 모니터링 필요
- Concat 시 short delay (post-buffer 만들어질 때까지)

### 디스크 사용량 계산
- 1080p H.264 RTSP ≈ 4 Mbps = 0.5 MB/s
- 2분 보존 → 60 MB / 카메라
- 10대 = 600 MB 상시 점유

→ 디스크 1GB 만 있어도 충분.

---

## 5. C. Hybrid — Redis Stream + Disk

### 언제
- 다중 카메라 (10대+)
- inference worker 풀 (각 worker 가 frame 처리)
- 한 카메라 frame 이 여러 곳에 사용됨 (recording + inference + 다른 분석)

### 작동
- Producer (frame ingest): RTSP → Redis Stream 에 frame 메타+ref push
  - 실제 frame 자체는 disk 또는 shared memory 에 (Redis 에 raw bytes 안 넣음 — 너무 큼)
- Consumer (inference + recorder): 별도 워커들이 같은 stream 구독
  - inference worker: 추론
  - recorder worker: ffmpeg segment 와 동일 역할

### 장점
- inference / recording 워커 분리 → 각자 scale-out
- Redis 가 backpressure 자동 처리 (XADD MAXLEN 옵션)
- 카메라 1대 frame 을 N consumer 가 동시 사용 가능

### 단점
- 인프라 복잡 ↑ (Redis 추가 + worker pool)
- Phase 5+ 학습 가치 영역

---

## 6. 우리 프로젝트 단계별 적용

### Phase 1~3 (MVP)
**A. Memory Ring Buffer**.
- 720p, 10fps, 5초 pre-buffer
- 메모리 ~80MB
- 단일 카메라 검증.

### Phase 4 (운영 진입)
**B. ffmpeg Segment**. 표준 패턴으로 전환.
- 별도 컨테이너 (recorder) 가 ffmpeg 운영
- inference 컨테이너는 RTSP 직접 read (ffmpeg 거치지 않고)
- 트리거 시 backend 가 recorder 컨테이너에 concat 요청

### Phase 5+ (다중 카메라)
**C. Redis Stream + worker pool**. 분산 처리.

---

## 7. 우리 docker-compose 에 어떻게 들어가나

### Phase 4 추가 컨테이너

```yaml
# docker-compose.yml 에 추가
services:
  recorder:
    build:
      context: .
      dockerfile: services/recorder/Dockerfile
    container_name: cd-recorder
    environment:
      - SEGMENT_DIR=/data/segments
      - RETENTION_MINUTES=2
    volumes:
      - ./data/segments:/data/segments
      - ./data/clips:/data/clips
    networks:
      - cd-net
    restart: unless-stopped
```

`services/recorder/main.py` 가 ffmpeg subprocess 관리 + cleanup loop + concat 워커.

inference 컨테이너에서 위험 감지 시:
```python
# inference 가 recorder 호출
async def request_clip(event_time, camera_id):
    async with httpx.AsyncClient() as client:
        await client.post(
            "http://recorder:9000/clip",
            json={"event_time": event_time.isoformat(), "camera_id": camera_id}
        )
```

recorder 가 t+5s 후 concat 작업 실행 → 결과를 `/data/clips/` 에 저장 → DB 의 `events.clip_path` 업데이트.

---

## 8. RTSP 직접 read vs Web URL — 형 질문

> "영상을 바로 가져와서 추론하던지, Web url을 가져다가 추론하던지"

### 직접 RTSP read (권장)

```python
cap = cv2.VideoCapture("rtsp://camera-ip/stream")
ret, frame = cap.read()  # 직접 frame
```

**장점**: latency 최소 (200~500ms), 표준 패턴
**단점**: cv2 의 RTSP 안정성 한계 (재연결 로직 필수)

### Web URL (HTTP 또는 HLS)

```python
# HLS m3u8 파싱
cap = cv2.VideoCapture("https://server/cam1/stream.m3u8")
```

**장점**: 방화벽 친화 (HTTP 80/443), 브라우저에서도 재생 가능
**단점**: latency 5~30초 (HLS chunk buffer), 재인코딩 비용

→ **추론은 RTSP 직접, frontend 재생은 HLS** 가 현업 표준.

```
[카메라] ──RTSP──→ [inference 컨테이너] (직접 추론)
            └────→ [ffmpeg segment + HLS 변환] ──→ [frontend 재생]
```

같은 RTSP 스트림을 두 군데서 받는 게 아니라, **ffmpeg 가 하나 받아서 segment + HLS 둘 다 출력**.

---

## 9. Mock RTSP 에서 mp4 잘라서 보내기 — mediamtx 가 자동

> "mp4 파일 있으면 조금씩 잘라서 보내주는 역할 하는 기능 만들긴 해야하려나"

mediamtx 가 알아서 함. 이미 [10-dev-test-environments.md](10-dev-test-environments.md) 의 셋업.

`infra/mediamtx/mediamtx.yml`:
```yaml
paths:
  test-cam:
    runOnInit: |
      ffmpeg -re -stream_loop -1 -i /sample.mp4 \
             -c copy -f rtsp rtsp://localhost:8554/test-cam
```

- `-re`: 실시간 속도로 read (RTSP 흉내)
- `-stream_loop -1`: 무한 반복
- `-c copy`: re-encode X
- `-f rtsp`: RTSP output

→ **추가 코드 0줄**. ffmpeg 옵션만으로 mp4 → 무한 RTSP 스트림.

---

## 결론

- **Memory ring buffer**: MVP 검증용
- **ffmpeg segment**: 산업 표준, Phase 4 부터 전환
- **Redis Stream**: 다중 카메라 / 워커 풀, Phase 5+
- **RTSP 직접 read** + (선택) ffmpeg 가 HLS 도 함께 출력 → frontend 가 HLS 재생
- Mock RTSP 는 mediamtx + ffmpeg `-stream_loop` 옵션으로 끝
