# EC2 배포 가이드

이 프로젝트를 AWS EC2(Ubuntu)에 Docker로 올리는 절차.

## 최소 스펙

| 단계 | 권장 인스턴스 | 디스크 |
|------|-------------|--------|
| 현재 (ML 없음, 테스트) | t3.medium (2vCPU, 4GB RAM) | 10GB |
| Phase 3 이후 (YOLO 추론) | t3.xlarge 이상 또는 g4dn (GPU) | 30GB+ |

---

## 1. EC2 접속

```bash
ssh -i your-key.pem ubuntu@<EC2_IP>
```

---

## 2. Docker 설치 (Ubuntu 기준)

```bash
sudo apt update
sudo apt install -y docker.io docker-compose
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu
```

설치 후 **재접속** 필수 (usermod 반영).

---

## 3. 디스크 확장 (EBS 볼륨 늘린 후)

AWS 콘솔에서 볼륨 크기 변경 후 EC2 안에서 파일시스템 확장:

```bash
# 디스크 이름 확인
lsblk

# nvme 디스크인 경우 (대부분의 최신 EC2)
sudo growpart /dev/nvme0n1 1
sudo resize2fs /dev/nvme0n1p1

# xvda 디스크인 경우 (구형 인스턴스)
sudo growpart /dev/xvda 1
sudo resize2fs /dev/xvda1

# 확인
df -h
```

EC2 재시작 없이 적용됩니다.

---

## 4. Compose 파일 준비

리포지토리 루트에 `docker-compose.prod.yml` 파일이 있습니다. EC2에 git clone 없이 이 파일 하나만 복사하면 됩니다.

**방법 A: scp로 복사 (로컬 → EC2)**

```bash
# 로컬 터미널에서 실행
scp -i your-key.pem docker-compose.prod.yml ubuntu@<EC2_IP>:~/
```

**방법 B: EC2 터미널에서 직접 내려받기**

```bash
# EC2 안에서 실행 (GitHub raw URL — 리포가 public인 경우)
curl -O https://raw.githubusercontent.com/leon4study/collision_detection/main/docker-compose.prod.yml
```

`docker-compose.prod.yml` 내용 요약:
- Docker Hub 이미지 5개 pull (mock-camera, inference:slim, backend, frontend, postgres)
- `mock-camera` 포함 — RTSP 스트림 소스 제공
- 포트 노출은 `frontend 8501:80` 하나만 (나머지는 내부 통신)

---

---

## 5. 실행

```bash
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml ps      # 상태 확인
docker compose -f docker-compose.prod.yml logs -f # 로그 실시간 확인
```

이미지 최신 버전으로 업데이트:

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

---

## 6. 보안그룹 포트 설정

AWS 콘솔 → EC2 → Security Groups → Inbound rules → Add rule:

| 포트 | 용도 |
|------|------|
| 8501 | 프론트엔드 (브라우저 접속) |
| 8080 | 백엔드 API (선택, 직접 테스트 시) |
| 22 | SSH |

접속: `http://<EC2_IP>:8501`

---

## 7. Docker Hub 이미지 관리

### 7.1 네임스페이스 / 태그 관행

- **네임스페이스**: `leo4study/` (Docker Hub username, GitHub 의 `leon4study` 와 다름 주의)
- **repo 이름**: `collision-{backend,inference,frontend,mock-camera}` 4 개
- **태그 정책**: `:latest` + `:{git-short-sha}` **더블 태그**
  - `:latest` = 최신 표시 (운영용)
  - `:{sha}` = 재현성 (롤백 / 같은 코드 검증)
  - 예: `leo4study/collision-backend:latest` + `leo4study/collision-backend:2577310c`

### 7.2 사전 준비

**Docker Hub 로그인** — 비밀번호 직접 불가, Access Token 사용:

1. hub.docker.com → Account Settings → Security → Personal access tokens
2. Read, Write, Delete 권한으로 토큰 생성
3. `docker login -u leo4study` → Password 자리에 토큰 붙여넣기

**buildx 빌더** — Docker Desktop v4.30+ 의 `desktop-linux` 빌더가 이미 멀티플랫폼 지원. **별도 multi-builder 생성 불필요** (옛 docs 의 `docker buildx create --use --name multi-builder` 는 *옵션* — 안 만들어도 빌드 가능). 확인:

```bash
docker buildx ls
# desktop-linux* ... linux/amd64 (+2), linux/arm64, ... 보이면 OK
```

### 7.3 빌드 + 푸시 (Mac → Hub)

⚠ **Phase 3 이후 정규 `Dockerfile` 사용** — `Dockerfile.slim` 은 torch/ultralytics 제외라 *실 추론 불가*. 데모/시연용 그대로 사용 금지.

⚠ Mac(ARM)에서 빌드한 이미지를 그냥 push 하면 EC2(amd64)에서 `no matching manifest for linux/amd64` 오류 → `--platform linux/amd64` 필수.

⚠ inference 가 ~9GB + amd64 emulation 으로 **30분~1시간** 소요. Mac 디스크 빠듯하면 (Avail < 15GB) 먼저 [docker-cleanup.md](docker-cleanup.md) 의 0~3단계 정리 + Docker Desktop GUI "Reclaim disk space" 누른 후 진행.

**작은 → 큰 순서 권장** — mock-camera 가 가장 빨라서 인증/네트워크/buildx 문제 5분 안에 잡힘. inference 1 시간 헛수고 방지:

```bash
export SHA=$(git rev-parse --short HEAD)
echo "SHA=$SHA"

# 1. mock-camera (~330MB, sanity check 용)
docker buildx build --platform linux/amd64 --push \
  -t leo4study/collision-mock-camera:latest \
  -t leo4study/collision-mock-camera:${SHA} \
  -f infra/mediamtx/Dockerfile .
docker buildx prune -f      # 디스크 압박 시 각 push 후 cache 비우기

# 2. frontend (~400MB)
docker buildx build --platform linux/amd64 --push \
  -t leo4study/collision-frontend:latest \
  -t leo4study/collision-frontend:${SHA} \
  -f services/frontend/Dockerfile .
docker buildx prune -f

# 3. backend (~560MB)
docker buildx build --platform linux/amd64 --push \
  -t leo4study/collision-backend:latest \
  -t leo4study/collision-backend:${SHA} \
  -f services/backend/Dockerfile .
docker buildx prune -f

# 4. inference (~9GB) — 가장 오래
docker buildx build --platform linux/amd64 --push \
  -t leo4study/collision-inference:latest \
  -t leo4study/collision-inference:${SHA} \
  -f services/inference/Dockerfile .
docker buildx prune -f
```

`--push` 가 *이미지를 로컬에 안 저장* — 빌드 중간 layer 만 buildx cache 에 보관 후 끝나면 Hub 로 직행. 그래서 *디스크 점유 최소*. 각 push 후 `docker buildx prune -f` 로 cache 비우면 다음 빌드는 거의 0 부터.

### 7.4 검증

```bash
# Docker Hub 에 잘 올라갔는지
docker manifest inspect leo4study/collision-backend:latest | head -20
docker manifest inspect leo4study/collision-backend:${SHA} | head -20

# EC2 에서 pull 테스트
ssh ec2-user@... 'docker pull leo4study/collision-backend:latest'
```

---

## 8. 디스크 정리

이미지 교체하거나 공간 부족 시:

```bash
docker system prune -a   # 미사용 이미지/컨테이너/레이어 전체 삭제
```

---

## inference 이미지 경량화 배경

| 이미지 | 크기 | 포함 |
|--------|------|------|
| 정규 `Dockerfile` (`:latest`) | **~9GB** | torch + ultralytics + DeepSort + CUDA libs + opencv 실 추론 일체 |
| `Dockerfile.slim` (legacy) | ~500MB | fastapi + uvicorn + opencv + websockets — *Phase 3 이전* 임시용 |

⚠ **Phase 3 (실 YOLO 추론) 진입 후 정규 `Dockerfile` 사용 필수**. `Dockerfile.slim` 은 torch/ultralytics 미포함이라 *실 추론 불가* — 데모/시연용 그대로 사용 금지.

Phase 3 이후 추가 경량화 방향: PyTorch → ONNX Runtime 교체 (~9GB → ~1GB 추정). 학습은 로컬에서 ultralytics 로 하고, 서버에는 `.onnx` 파일만 올려서 onnxruntime 으로 추론하는 방식.
