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

### 0단계 — macOS raw disk 압축 (데이터 안 날리고 공간 회수)

⚠ macOS Docker Desktop 만 해당. Docker 안에서 `prune` 으로 이미지/캐시 지워도 macOS 의 `Docker.raw` 가상 디스크 파일 크기는 *그대로 유지됨* — Docker 가 내부에선 free space 처리하지만 macOS 한테 공간 반환은 안 함.

이걸 회수하는 GUI 방법 (이미지/볼륨 *유지*):

1. Docker Desktop 메뉴바 → ⚙️ **Settings** → **Resources** → **Advanced**
2. "Disk usage" 표시 아래의 **"Reclaim disk space"** 버튼 클릭 (Docker Desktop v4.30+)
   - 옛 버전엔 "Compact" 또는 같은 위치에 비슷한 버튼
3. 5~10 분 대기 (sparse 부분만 회수)

> 데이터 삭제 (Clean / Purge) 와 **다름** — 이건 이미지/컨테이너/볼륨 다 유지하고 *VM 디스크 파일* 만 압축. 아래 1~3단계 prune 명령 후 0단계 실행해야 macOS 파일시스템 레벨까지 실제 회수됨.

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

---

## Docker Desktop 손상 복구 (containerd content store 깨짐)

증상 — `docker system prune` / 빌드 / pull 중 갑자기:

```
Error response from daemon: rpc error: code = Unknown desc = blob sha256:... expected at
/var/lib/desktop-containerd/.../blobs/sha256/...: input/output error
```

또는:

```
request returned 500 Internal Server Error for API route ... /containers/prune
```

= **Docker Desktop 의 containerd 메타데이터엔 blob 이 적혀있는데 실제 파일 읽기 실패**. 이전 prune / 빌드가 중간에 강제 종료됐거나 VM 디스크 손상.

### 1단계 — Docker Desktop 재시작 (가장 약한 처방, 잘 안 풀림)

```bash
osascript -e 'quit app "Docker"'    # Mac
# Windows: 트레이 아이콘 우클릭 → Quit Docker Desktop
open -a Docker                       # Mac
```

대부분 이 단계에선 풀리지 않습니다 (content store 자체가 깨진 거라).

### 2단계 — Docker Desktop GUI 의 Troubleshoot (추천, 클릭 한 번)

1. Docker Desktop 메뉴바 → ⚙️ Settings
2. 좌측 하단 🐞 **Troubleshoot**
3. **"Clean / Purge data"** 클릭 → 이미지/컨테이너/볼륨 모두 삭제, 앱 설정은 유지

`Reset to factory defaults` 는 설정까지 초기화 — Clean 으로 안 풀릴 때만.

### 3단계 — CLI 강제 초기화 (Mac, Troubleshoot 실패 시)

⚠ **모든 Docker 데이터 (이 프로젝트뿐 아니라 전부) 삭제**. 다른 프로젝트 이미지 / DB 도 같이 사라짐.

```bash
osascript -e 'quit app "Docker"'
rm -rf ~/Library/Containers/com.docker.docker/Data/vms
rm -rf ~/Library/Group\ Containers/group.com.docker
open -a Docker
```

Docker Desktop 이 *첫 실행처럼* 권한 다이얼로그 + 라이선스 동의를 다시 띄울 수 있음. 그 단계 통과해야 daemon 올라옴.

### 4단계 — 복구 확인 + 재빌드

```bash
docker info        # daemon 살아있는지 (Cannot connect ... 아니어야)
docker ps -a       # 컨테이너 0개
docker images      # 이미지 0개
docker volume ls   # 볼륨 0개

cd <project>
docker compose up -d --build   # 처음부터 다시 빌드 (5~15분)
```

빌드 진행 보고 싶으면 `-d` 빼고 실행. 끝나면 `docker compose ps` 로 모든 서비스 `Up` 확인.

### 예방

- prune / 빌드 *중간에 강제 종료 (Ctrl+C, 컴퓨터 절전)* 하지 않기. 진행 중이면 끝까지 기다리기.
- 디스크 공간 여유 부족하면 prune 중 같은 손상 또 남 — `df -h ~` 로 사전 확인.
