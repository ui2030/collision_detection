# 02 — EC2 스펙 / 모델 선택 계획

> 작성: 2026-05-27
> 출처: 대화 정리 + [01-inference-load-test-plan.md](01-inference-load-test-plan.md) + [learning/31-inference-performance-tuning.md](../learning/31-inference-performance-tuning.md) + [ec2-deploy.md](../ec2-deploy.md)
> 목적: "EC2 에 올릴 때 어떤 인스턴스 / 디스크 / 모델 조합을 고를지" 를 측정값 기반으로 한 곳에 모아두기

---

## 1. 왜 이 문서

기존에 분산돼 있던 정보들:

- 측정값 (Mac 4코어 기준 inference CPU%) → `learning/31`
- env 노브 시나리오 표 → `benchmarks/01`
- EC2 인스턴스 권장 (간단) → `ec2-deploy.md` ("Phase 3 이후 = t3.xlarge 또는 g4dn" 한 줄)

세 곳을 매번 왔다 갔다 해야 인스턴스 선택이 끝나서, 측정값 → EC2 매핑 → 모델 선택까지 일직선으로 읽을 수 있는 단일 문서가 필요했다.

대상 독자: "다음 주에 EC2 띄울 본인 / 동일 작업 반복하는 미래의 본인".

---

## 2. 기준 부담 (실측, Mac M-series 4코어, 400% = 100%)

400% = 4 코어 합산. 즉 315% 는 약 3.15 코어 sustained 점유.

| 시나리오 | inference CPU% | 출처 |
|---|---|---|
| 1cam · dummy (YOLO off) | **26%** ✅ | learning/31 §1-2 |
| 1cam · YOLO 실추론 (default env) | **315%** ✅ | learning/31 §2 |
| 2cam · ACTIVE_CAM 1대만 추론 | **~325%** ✅ | learning/31 §2 |
| 2cam · 동시 추론 (ACTIVE_CAM=null) | **~600%** 🟡 한도초과 → frame drop | learning/31 §2 |

> **YOLO 본체 부담** = 315% − 26% ≈ **289%pt**. 나머지 26% 는 RTSP 디코딩 + JPEG 인코딩 + MJPEG + WS push baseline.
> 아래 env / GPU 절감 비율은 이 289%pt 에만 곱해서 26% 에 더한다.

---

## 3. env 노브별 예상 inference CPU% (CPU 환경)

추정 산식: `예상 CPU% = 26 + 289 × (1/VID_STRIDE) × (2/PUSH_EVERY) × cam수`
- VID_STRIDE: ultralytics 내부 N프레임 1회 추론 ([services/inference/tracker.py](../../services/inference/tracker.py))
- PUSH_EVERY_N_FRAMES: 외곽 루프 `frame_count % N == 0` 게이트 ([services/inference/server.py](../../services/inference/server.py))

| # | 시나리오 | VID_STRIDE | PUSH_EVERY | STREAM_POLL | 1 모델 (1cam) | 2 모델 (2cam 동시) |
|---|---|---|---|---|---|---|
| 0 | dummy (YOLO off) | — | — | 30 | 26% ✅ | ~50% 🟡 |
| 1 | 최대 정확도 (default) | 1 | 2 | 30 | **315%** ✅ | **~600%** 🟡 (Mac 한도초과) |
| 2 | VID_STRIDE=2 | 2 | 2 | 30 | ~170% 🟡 | ~315% 🟡 |
| 3 | + PUSH_EVERY=4 | 2 | 4 | 30 | ~100% 🟡 | ~175% 🟡 |
| 4 | + STREAM_POLL=15 | 2 | 4 | 15 | ~90% 🟡 | ~160% 🟡 |
| 5 | 극단 절감 | 4 | 6 | 15 | ~60% 🟡 | ~95% 🟡 |
| — | ACTIVE_CAM 1대만 (2cam 운용) | default | default | default | — | **~325%** ✅ |

✅ = 실측, 🟡 = 산식 추정.

> ⚠ Mac 4코어 max = 400%. 600% 같은 값은 "이만큼 필요" 의미이고 실제로는 400% 에서 잘려 frame drop.

---

## 4. GPU 환경 (NVIDIA + `docker-compose.gpu.yml`)

YOLO 분 **−80~90%** ([learning/31 §3-1](../learning/31-inference-performance-tuning.md)). 보수적으로 −85% 가정.

산식: `예상 CPU% = 26 + 289 × 0.15 × (1/VID_STRIDE) × (2/PUSH_EVERY) × cam수`. GPU 환경에서 CPU 에 남는 부담은 디코딩 + MJPEG + WS 만.

| 시나리오 | 1 모델 (CPU%) | 2 모델 (CPU%) | GPU 메모리 (예상) |
|---|---|---|---|
| 최대 정확도 (default env) | ~70% 🟡 | ~120% 🟡 | 1.5~2 GB / 모델 |
| VID_STRIDE=2 + PUSH_EVERY=4 | ~45% 🟡 | ~70% 🟡 | 동일 |
| 2 모델 동시 추론 | — | **가능** ✅ ([learning/31 §4-2](../learning/31-inference-performance-tuning.md)) | 3~4 GB 합 |

---

## 5. CPU vs GPU 한 줄 요약

| 항목 | CPU 단독 (Mac 4코어) | NVIDIA GPU |
|---|---|---|
| 1 모델 동시 추론 한도 | 1대 (315% / 400%) | 2대 이상 여유 |
| 2 모델 동시 추론 | ❌ 불가 (~600% 필요) | ✅ 가능 |
| 시연 default env | PUSH_EVERY=2~4 권장 | default (VID_STRIDE=1, PUSH_EVERY=2) 그대로 |
| 튜닝 필요도 | 高 (ACTIVE_CAM 필수) | 거의 없음 |

---

## 6. 메모리 / 디스크 (참고)

- **모델 파일**: `forklift_v1.pt` 5.5 MB, `yolo11n.pt` 5.6 MB ([models/](../../models/))
- **inference 컨테이너 RSS** (대략):
  - dummy ~300 MB
  - 1 모델 로드 ~800 MB ~ 1 GB
  - 2 모델 ~1.5 GB
  - (정확값은 `docker stats` MEM USAGE 컬럼으로 재측정 필요 — 현재 doc 에 기록 없음)

---

## 7. EC2 인스턴스 가이드

### 7.1 워크로드별 추천

| 워크로드 | 인스턴스 | 시간당 (us-east-1) | 이유 |
|---|---|---|---|
| 시연 1회, 1cam, 절감 env (PUSH_EVERY=4 등) | **c7i.2xlarge** (8 vCPU / 16 GB) | ~$0.357 | Sapphire Rapids AMX → YOLO 가속. Hub 이미지 amd64 그대로 사용 가능 |
| 시연 1회, 1cam, 최대 정확도 (default env) | **c7i.4xlarge** (16 vCPU / 32 GB) | ~$0.714 | sustained 315% 에 헤드룸 2배 |
| 운영, 2cam 동시 추론 | **g4dn.xlarge** (4 vCPU + T4 GPU / 16 GB) | ~$0.526 | CPU 만으로는 불가능, GPU 필수 |
| 운영, 4cam 이상 / 더 큰 모델 | **g5.xlarge** (4 vCPU + A10G / 16 GB) | ~$1.006 | T4 의 약 2~3배 추론 throughput |
| 비용 최소화 (개발/검증) | **t3.medium** (2 vCPU / 4 GB) | ~$0.0416 | dummy 모드만, YOLO 끄고 인프라 동작 확인용 ([ec2-deploy.md](../ec2-deploy.md) 의 "ML 없음, 테스트" 등급) |

### 7.2 비추 인스턴스 (와 이유)

| 인스턴스 | 왜 비추 |
|---|---|
| t3.* / t4g.* (xlarge 이상 포함) | burstable — sustained 315% 부하 시 CPU 크레딧 소진 후 throttle. unlimited 모드 추가 과금 |
| c7g.* (Graviton / ARM) | Hub 이미지가 `linux/amd64` 만 푸시됨 ([ec2-deploy.md](../ec2-deploy.md) 끝부분). arm64 멀티아키 빌드 추가 작업 필요 |
| c6i.* | c7i 와 가격 거의 같은데 AMX 없음 — 굳이 |

### 7.3 한 줄 판단 기준

- 1cam 시연이 끝, 비용 최소화 → `c7i.2xlarge` 온디맨드 (또는 Spot 으로 추가 ~50% 절감)
- 2cam 동시 추론 또는 default env 그대로 → `g4dn.xlarge`
- 모델 더 무거워질 계획 → `g5.xlarge` 부터

---

## 8. EBS 스토리지 권장

세부 산정 (Ubuntu 22.04 기준):

| 용도 | 크기 |
|---|---|
| Ubuntu base + apt 캐시 | ~5 GB |
| Docker engine | ~0.5 GB |
| **inference 이미지** (torch + ultralytics + opencv) | ~4 GB |
| backend 이미지 | ~0.8 GB |
| frontend 이미지 (nginx 런타임) | ~0.1 GB |
| frontend 빌더 (빌드 중 임시) | ~1 GB |
| mock-camera + postgres | ~0.5 GB |
| 빌드 캐시 (pip wheel + node_modules) | ~5 GB |
| PostgreSQL 데이터 (시연 며칠치) | <0.5 GB |
| 로그 (loguru rotating) | <0.5 GB |
| 모델 .pt + mp4 | <0.02 GB |
| **합계 (Hub pull only)** | **~12 GB** |
| **합계 (clone + build)** | **~20 GB** |

권장 크기:

| 운영 형태 | EBS (gp3) |
|---|---|
| 시연 한 번 + Hub pull | 20 GB (빠듯, 비추) |
| 시연 + clone+build | **30 GB** ([ec2-deploy.md](../ec2-deploy.md) 기준값) |
| 널럴 + 며칠 운영 | **40~50 GB** ⭐ |
| GPU (g4dn / g5) | **50 GB+** (CUDA 런타임 +3 GB, nvidia/cuda base 큼) |

> gp3 40 GB ≈ 월 $3.2 (us-east-1). 시간당 비용 거의 무시 가능 — 한 번 잡고 신경 끄는 게 이득.
>
> 디스크 부족 시 회수: `docker system prune -af --volumes` 한 번이면 빌드 캐시 5~10 GB 회수.

---

## 9. 배포 방식 — clone+build vs Hub pull

| 방식 | 첫 셋업 시간 | 장점 | 단점 |
|---|---|---|---|
| **EC2 에서 git clone + docker compose --build** | ~15분 (c7i.2xlarge) | 항상 최신 main, 로컬 푸시 불필요 | 첫 빌드 무거움, EBS 캐시 5 GB |
| **Hub pull (`docker compose pull`)** | ~1~2분 | 가장 빠름 | Hub 최신화 안 돼있으면 의미 없음 ([STATUS.md](../STATUS.md) 미결 항목 확인 필수) |

**현재 (2026-05-27)** Hub 의 frontend/backend 는 PR #86 이전 (`:2577310c`) — 재푸시 안 됐으면 clone+build 가 합리적.

장기적으로는 Jenkins 흐름 ([Jenkinsfile](../../Jenkinsfile)) 에 "main merge → Hub push → EC2 pull" 잡 추가하는 게 정석. 시연 직전 한 번이면 clone+build.

---

## 10. EC2 에 필요한 파일 (git 에 없음)

다음 셋은 `.gitignore` 라 clone 만으로 안 들어옴. 별도 복사 필요.

| 파일 | 경로 | 크기 | 출처 |
|---|---|---|---|
| `.env` | 루트 | <1 KB | 로컬 본인 셋업 |
| YOLO 가중치 | `models/forklift_v1.pt`, `models/yolo11n.pt` | 합 11 MB | 로컬 본인 셋업 |
| 데모 영상 | `data/video/real.mp4`, `data/video/test.mp4` | 합 ~6.5 MB | 로컬 본인 셋업 |

### 10.1 EC2 사전 준비 (SSH 접속 후)

```bash
git clone https://github.com/leon4study/collision_detection.git
cd collision_detection
mkdir -p models data/video      # data/video 는 .gitignore 라 디렉토리 없음
```

### 10.2 scp 명령 (로컬 Mac 에서 실행)

placeholder `<KEY>`, `<EC2_IP>` 본인 값으로 치환.

```bash
# 0) pem 권한 (한 번만)
chmod 400 ~/path/to/your-key.pem

# 1) .env
scp -i ~/path/to/your-key.pem \
  /Users/jun/GitStudy/collision_detection/.env \
  ubuntu@<EC2_IP>:~/collision_detection/.env

# 2) 모델 가중치 2개
scp -i ~/path/to/your-key.pem \
  /Users/jun/GitStudy/collision_detection/models/forklift_v1.pt \
  /Users/jun/GitStudy/collision_detection/models/yolo11n.pt \
  ubuntu@<EC2_IP>:~/collision_detection/models/

# 3) mp4 영상 2개
scp -i ~/path/to/your-key.pem \
  /Users/jun/GitStudy/collision_detection/data/video/real.mp4 \
  /Users/jun/GitStudy/collision_detection/data/video/test.mp4 \
  ubuntu@<EC2_IP>:~/collision_detection/data/video/
```

### 10.3 한 번에 묶어 보내기 (tar 파이프)

```bash
cd /Users/jun/GitStudy/collision_detection
tar cf - .env models/forklift_v1.pt models/yolo11n.pt data/video/*.mp4 \
  | ssh -i ~/path/to/your-key.pem ubuntu@<EC2_IP> \
    "cd ~/collision_detection && tar xf -"
```

mp4 는 이미 압축 포맷이라 `z` (gzip) 효과 작음 → `tar cf -` 그대로가 빠름. scp 3번 (TCP 세션 3번) 보다 한 세션으로 끝나서 빠름.

> ⚠ EC2 측 `~/collision_detection` 디렉토리가 **먼저 있어야** scp 가 파일을 디렉토리 안에 넣음. 없으면 scp 가 `~/collision_detection` 이름의 파일을 만들어버린다.

---

## 11. YOLO 모델 선택 가이드

### 11.1 현재 보유 모델

| 모델 | 크기 | 학습 데이터 | 권장 conf / iou | 매핑 |
|---|---|---|---|---|
| `forklift_v1.pt` | 5.5 MB | 자체 Unity 영상 | 0.3 / 0.03 | forklift=0, person=1 |
| `yolo11n.pt` | 5.6 MB | COCO 80 클래스 사전학습 | 0.72 / 0.4 | truck(7)→forklift, person(0)→person |

설정 파일: [services/inference/inference_cameras.yaml](../../services/inference/inference_cameras.yaml).

### 11.2 카메라 / 영상 종류별 어느 모델

| 입력 영상 | 권장 모델 | 이유 |
|---|---|---|
| Unity 합성 영상 (test.mp4 류) | `forklift_v1.pt` | 학습 도메인 일치, conf 낮게 가능 |
| 실사 영상 (real.mp4) | `yolo11n.pt` (baseline) | COCO 사전학습 → 일반화 ↑. 단 truck→forklift 매핑이 부정확 (컨테이너 트럭 오탐 가능) |
| 실사 + forklift 정확도 필요 | **자체 학습 v2 (미래)** | 실사 영상 라벨링 후 재학습 — 현재 미진행 |

### 11.3 더 무거운 모델 고려 (향후)

`yolo11n` 보다 큰 ultralytics 변형들 ([learning/21-yolo-ultralytics.md](../learning/21-yolo-ultralytics.md) 참고).

| 모델 | 파라미터 | 정확도 (COCO mAP) | CPU 부담 (n 대비) | 권장 환경 |
|---|---|---|---|---|
| yolo11n | 2.6M | 39.5 | 1x (baseline) | CPU OK |
| yolo11s | 9.4M | 46.7 | ~1.5x | CPU 가능, GPU 권장 |
| yolo11m | 20.1M | 51.5 | ~3x | GPU 필수 |
| yolo11l | 25.3M | 53.3 | ~4x | GPU |
| yolo11x | 56.9M | 54.7 | ~7x | GPU |

> CPU 환경에서는 n 외에 의미 있는 선택이 없다. s 이상은 GPU 인스턴스 확보 후 검토.
>
> ultralytics 표준 wheight (`yolo11n.pt` 등) 는 `ultralytics` 패키지가 첫 추론 시 자동 다운로드 — `models/` 에 미리 넣어둘 필요는 없지만 EC2 에서 외부 다운로드 차단된 환경이면 미리 scp 권장.

### 11.4 모델 외 추가 최적화 (시연 후 검토)

[learning/31 §8](../learning/31-inference-performance-tuning.md) 미래작업 표 발췌:

| 최적화 | 효과 | 노력 |
|---|---|---|
| ONNX export | YOLO CPU 1.5~2배 | 1~2 시간, Dockerfile dep 변경 |
| INT8 양자화 (Sapphire Rapids AMX) | YOLO CPU 추가 2~3배 | c7i 환경에서만 의미 |
| GPU 디코딩 (NVDEC) | 디코딩 CPU 0 | OpenCV CUDA 빌드 (큰 작업) |
| 카메라당 push_every 분리 | per-cam 튜닝 | CameraConfig 필드 추가 |

---

## 12. 결정 트리 (1분 요약)

```
시연 1회만, 1cam, 비용 우선?
├─ Yes → c7i.2xlarge + EBS 30~40 GB + PUSH_EVERY=4 env + forklift_v1.pt
└─ No
   ├─ 2cam 동시 추론 필요?
   │  ├─ Yes → g4dn.xlarge + EBS 50 GB + GPU 컴포즈 + default env
   │  └─ No → c7i.4xlarge + EBS 40 GB + default env
   └─ 더 큰 모델 (yolo11s+) 또는 운영
      └─ g5.xlarge + EBS 50 GB+ + 자체 학습 v2 검토
```

---

## 13. 관련 파일

- [docs/benchmarks/01-inference-load-test-plan.md](01-inference-load-test-plan.md) — 5단계 시나리오 측정 절차
- [docs/learning/31-inference-performance-tuning.md](../learning/31-inference-performance-tuning.md) — Mac CPU 실측 + 튜닝 노브
- [docs/ec2-deploy.md](../ec2-deploy.md) — EC2 배포 전반 (보안그룹, 도메인 등)
- [services/inference/server.py](../../services/inference/server.py) — env 노브 정의
- [services/inference/inference_cameras.yaml](../../services/inference/inference_cameras.yaml) — 카메라별 모델 / conf
- [docker-compose.yml](../../docker-compose.yml) / [docker-compose.gpu.yml](../../docker-compose.gpu.yml) — 런타임 변형
