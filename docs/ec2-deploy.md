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

### 로컬에서 빌드 + 푸시 (Mac → Hub)

```bash
# 처음 한 번만: 멀티플랫폼 빌더 생성
docker buildx create --use --name multi-builder

# amd64(EC2 호환)로 빌드 + 푸시
docker buildx build --platform linux/amd64 \
  -t leo4study/collision-backend:latest \
  -f services/backend/Dockerfile . --push

docker buildx build --platform linux/amd64 \
  -t leo4study/collision-frontend:latest \
  -f services/frontend/Dockerfile . --push

# inference 경량 이미지 (torch 제외, ~500MB)
docker buildx build --platform linux/amd64 \
  -t leo4study/collision-inference:slim \
  -f services/inference/Dockerfile.slim . --push
```

Mac(ARM)에서 빌드한 이미지를 그냥 push하면 EC2(amd64)에서
`no matching manifest for linux/amd64` 오류 발생 → `--platform linux/amd64` 필수.

### Docker Hub 로그인

Docker Hub는 비밀번호 직접 로그인 불가 → Access Token 사용:

1. hub.docker.com → Account Settings → Security → Personal access tokens
2. Read, Write, Delete 권한으로 토큰 생성
3. `docker login -u leo4study` → Password에 토큰 붙여넣기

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
| `:latest` | ~3GB | torch + ultralytics + DeepSort + CUDA |
| `:slim` | ~500MB | fastapi + uvicorn + opencv + websockets만 |

Phase 3(실제 YOLO 추론) 미구현 상태에서는 server.py가 torch/ultralytics를
import조차 하지 않으므로 `:slim`으로 충분.

Phase 3 이후 추가 경량화 방향: PyTorch → ONNX Runtime 교체 (~1GB → ~200MB).
학습은 로컬에서 ultralytics로 하고, 서버에는 `.onnx` 파일만 올려서
onnxruntime으로 추론하는 방식.
