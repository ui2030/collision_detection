# Docker 용량 관리

> EC2 배포(buildx)를 사용하면 빌드 캐시와 볼륨이 쌓입니다.
> 이 문서는 확인·정리·재생성 방법을 정리합니다.

---

## 현재 용량 확인

```bash
docker system df
```

| 항목 | 주범 | 평상시 크기 |
|------|------|------------|
| Build Cache | buildx 빌드 이력 | 수 GB ~ 20GB+ |
| Local Volumes | `multi-builder` 빌더 상태 | ~10GB |
| Images | buildx 이미지(`moby/buildkit`) + 서비스 이미지 | 수백MB ~ 수 GB |

---

## EC2 배포 전후 절차

### 배포 전 — 빌더 준비

```bash
# 빌더가 없으면 생성 (처음 or 제거 후 재생성)
docker buildx create --use --name multi-builder

# 빌더가 이미 있으면 그냥 사용
docker buildx ls   # multi-builder 목록 확인
```

### 배포 후 — 캐시 정리 (선택)

빌드가 끝나면 캐시가 수 GB씩 쌓입니다. 배포 직후 정리:

```bash
docker buildx prune -f
```

---

## 용량 확보 단계별 메뉴

### 1단계 — 가벼운 정리 (빌드 캐시만, 재빌드 시간 약간 증가)

```bash
docker buildx prune -f      # buildx 캐시 (~20GB)
docker builder prune -f     # 기본 빌더 캐시
```

### 2단계 — 안 쓰는 이미지 제거

```bash
docker image prune -a -f
```

### 3단계 — 빌더 자체 제거 (~10.6GB 볼륨 해제)

EC2 배포를 당분간 안 할 때 사용. 재생성 1줄이면 됩니다.

```bash
# 제거 (컨테이너 + 볼륨 + 캐시 모두 해제)
docker buildx rm multi-builder

# 나중에 다시 필요하면
docker buildx create --use --name multi-builder
```

### 전체 정리 (깔끔하게 비울 때)

```bash
docker buildx rm multi-builder
docker system prune -a -f
```

> ⚠ `docker system prune -a`는 실행 중이 아닌 컨테이너·이미지·네트워크 전부 삭제.
> 실행 중인 서비스(`docker compose up` 상태)가 있으면 먼저 내리고 실행.

---

## 지금 당장 10GB 확보하는 명령어

```bash
docker buildx rm multi-builder
```

다시 EC2에 배포할 때:

```bash
docker buildx create --use --name multi-builder
docker buildx build --platform linux/amd64 \
  -t <dockerhub-user>/collision-backend:latest \
  -f services/backend/Dockerfile . --push
```

---

## 멀티플랫폼 빌드가 필요한 이유 (메모)

Mac은 Apple Silicon(ARM64), EC2는 Intel(AMD64).
아키텍처가 달라서 Mac에서 그냥 빌드한 이미지를 EC2에 올리면 실행 오류가 납니다.
`buildx --platform linux/amd64`로 크로스컴파일해서 AMD64 이미지로 빌드하는 것.
Docker Compose YAML은 실행 담당, buildx는 빌드(크로스컴파일) 담당으로 역할이 다릅니다.
