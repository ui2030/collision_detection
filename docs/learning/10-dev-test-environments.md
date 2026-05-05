# 개발 / 테스트 / 운영 환경 분리

> "테스팅 환경 & 개발 서버 등을 넣은 아키텍처는 따로 구성을 해보고 싶음" — 정확한 방향.
> 인프라/DE 포지션 포트폴리오에서 **환경 분리 (Environment Separation)** 는 거의 필수 키워드.

---

## 1. 왜 환경 분리?

**한 환경에서 다 하면**:
- 새 코드 검증 못 하고 운영 반영 → 사고 발생
- 테스트 데이터로 운영 DB 오염
- 운영 모델 바꿀 때 다운타임
- 비용 / 성능 측정 어려움

**분리하면**:
- 각 단계마다 검증 → 운영 안정성 ↑
- 환경별 비용 / 스펙 분리 가능
- 팀원이 운영 영향 없이 실험 가능

---

## 2. 4 환경 — 표준 구성

```mermaid
flowchart LR
    DEV["dev<br/>(개발자 PC)<br/>로컬 docker compose"]
    TEST["test<br/>(CI runner)<br/>GitHub Actions / Jenkins"]
    STAGING["staging<br/>(별도 머신)<br/>운영 모방, 실데이터 1대"]
    PROD["production<br/>(엣지 PC + 클라우드)<br/>실제 운영"]

    DEV ==git push==> TEST
    TEST ==merge to main==> STAGING
    STAGING ==release tag==> PROD
```

### 각 환경의 역할 / 차이

| 항목 | dev | test | staging | prod |
|---|---|---|---|---|
| **위치** | 개발자 PC | CI runner | 별도 VM/PC | 엣지 PC + 클라우드 |
| **목적** | 코드 작성/디버깅 | 자동 검증 | 운영 모방 검증 | 실제 운영 |
| **데이터** | mock (mediamtx + sample.mp4) | fixture / mock | 실 카메라 1대 | 실 카메라 N대 |
| **GPU** | 없거나 약함 | 없음 (또는 작은 자원) | 있음 (1 GPU) | 있음 (1+ GPU) |
| **DB** | 로컬 PG 컨테이너 | ephemeral PG (테스트마다 새로) | 별도 PG | 운영 PG |
| **모델** | dummy 또는 작은 모델 | dummy | 운영 모델 (이전 버전) | 운영 모델 (최신) |
| **secrets** | `.env.dev` (mock 값) | GitHub secrets | Vault / Secrets Manager | Vault / Secrets Manager |
| **모니터링** | docker logs | CI 로그 | Prometheus + Grafana (간소) | Prometheus + Grafana (풀) |
| **외부 알림** | 없음 | 없음 | dev Slack 채널 | 운영 Slack + SMS |
| **트래픽** | 개발자 1명 | 자동화 | 일부 직원 | 전사 / 전 사이트 |
| **데이터 보관** | 임시 | 휘발성 | 7일 | 90일+ |

---

## 3. 우리 프로젝트의 환경 구성

### 디렉토리 / 파일 구조

```
collision_detection/
├── docker-compose.yml                 base (공통)
├── docker-compose.override.yml        dev 자동 적용 (bind mount, reload)
├── docker-compose.test.yml            test 환경
├── docker-compose.staging.yml         staging 환경
├── docker-compose.prod.yml            prod 환경
├── .env.example
├── .env.dev                           (gitignored, dev 머신 로컬)
├── .env.test.example                  CI 에서 GitHub secrets 매핑용
├── .env.staging.example               staging 머신에서 채워서 사용
├── .env.prod.example                  prod 머신에서 채워서 사용
└── infra/
    ├── mediamtx/                      가짜 RTSP 서버 설정 (dev/test)
    ├── jenkins/                       Jenkins 셋업
    ├── prometheus/                    모니터링 설정
    └── terraform/                     클라우드 IaC (staging/prod 용)
```

### dev 환경 띄우기

```bash
# 가짜 RTSP 서버 + 3 컨테이너 (frontend / backend / inference)
docker compose up
# 자동으로 docker-compose.yml + docker-compose.override.yml 합쳐짐
```

### test 환경 (CI)

```bash
# GitHub Actions 또는 Jenkins 안에서
docker compose -f docker-compose.yml -f docker-compose.test.yml up -d
docker compose exec backend pytest
docker compose exec inference pytest
docker compose down -v
```

### staging 환경

```bash
# staging 머신 (실제 카메라 1대 연결)
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d
```

### prod 환경

```bash
# 운영 엣지 PC
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

---

## 4. 환경별 docker-compose 파일 예시

### docker-compose.yml (공통 base)
이미 작성됨. 3 서비스 구조.

### docker-compose.override.yml (dev 자동)
이미 작성됨. bind mount + reload.

### docker-compose.test.yml (CI)

```yaml
services:
  backend:
    environment:
      - INFERENCE_URL=http://inference:8000
      - DATABASE_URL=postgresql://test:test@test-db:5432/test
      - LOG_LEVEL=DEBUG
    depends_on:
      - test-db

  inference:
    environment:
      - MODEL_PATH=/app/models/dummy.pt   # 작은 dummy 모델
      - DEVICE=cpu                         # CI 는 GPU 없음

  test-db:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: test
      POSTGRES_PASSWORD: test
      POSTGRES_DB: test
    tmpfs:
      - /var/lib/postgresql/data           # 메모리 — 테스트 끝나면 사라짐

  test-rtsp:
    image: bluenviron/mediamtx
    volumes:
      - ./tests/fixtures/sample.mp4:/sample.mp4:ro
      - ./infra/mediamtx/test.yml:/mediamtx.yml:ro
```

### docker-compose.staging.yml

```yaml
services:
  backend:
    environment:
      - DATABASE_URL=${STAGING_DATABASE_URL}
      - LOG_LEVEL=INFO
      - SLACK_WEBHOOK=${STAGING_SLACK_WEBHOOK}
    restart: unless-stopped

  inference:
    environment:
      - MODEL_PATH=/app/models/staging.engine    # TensorRT
      - DEVICE=cuda
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    restart: unless-stopped

  prometheus:
    image: prom/prometheus
    volumes:
      - ./infra/prometheus/staging.yml:/etc/prometheus/prometheus.yml
    ports:
      - "9090:9090"

  grafana:
    image: grafana/grafana
    ports:
      - "3000:3000"
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_PASSWORD}
```

### docker-compose.prod.yml

```yaml
services:
  backend:
    environment:
      - DATABASE_URL=${PROD_DATABASE_URL}
      - LOG_LEVEL=WARNING
      - SENTRY_DSN=${SENTRY_DSN}
    restart: always
    deploy:
      resources:
        limits:
          memory: 2G

  inference:
    environment:
      - MODEL_PATH=/app/models/prod.engine
      - DEVICE=cuda
      - REDIS_URL=${PROD_REDIS_URL}
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    restart: always

  # prod 에선 nginx 가 외부 진입점
  nginx:
    image: nginx:alpine
    volumes:
      - ./infra/nginx/prod.conf:/etc/nginx/nginx.conf:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
    ports:
      - "443:443"
    restart: always
```

---

## 5. CI/CD 통합 — 환경별 자동 배포

### 흐름

```
[개발자]
   git checkout -b feat/foo
   코드 작성 → git push
       ↓
[GitHub Actions / Jenkins]
   PR 생성됨
   - lint (ruff, mypy)
   - test (pytest in test env)
   - build (docker images)
       ↓
   PR 승인 → main 머지
       ↓
   staging 자동 배포 (SSH or k8s deploy)
       ↓
   QA 검증 (사람)
       ↓
   release tag (v1.0.0)
       ↓
   prod 자동 배포 (수동 승인 + 자동 실행)
```

### Jenkins 파이프라인 (Jenkinsfile) 예시

```groovy
pipeline {
    agent any

    stages {
        stage('Lint') {
            steps {
                sh 'docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm backend ruff check .'
            }
        }
        stage('Test') {
            steps {
                sh 'docker compose -f docker-compose.yml -f docker-compose.test.yml up -d test-db'
                sh 'docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm backend pytest'
                sh 'docker compose -f docker-compose.yml -f docker-compose.test.yml down -v'
            }
        }
        stage('Build & Push') {
            when { branch 'main' }
            steps {
                sh 'docker build -t ghcr.io/leon4study/collision-backend:${BUILD_NUMBER} services/backend'
                sh 'docker push ghcr.io/leon4study/collision-backend:${BUILD_NUMBER}'
            }
        }
        stage('Deploy Staging') {
            when { branch 'main' }
            steps {
                sshagent(['staging-ssh']) {
                    sh 'ssh staging "cd /app && docker compose -f docker-compose.yml -f docker-compose.staging.yml pull && docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d"'
                }
            }
        }
        stage('Deploy Prod') {
            when { tag 'v*' }
            input { message 'prod 배포 승인?' }
            steps {
                sshagent(['prod-ssh']) {
                    sh 'ssh edge-pc "cd /app && docker compose -f docker-compose.yml -f docker-compose.prod.yml pull && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d"'
                }
            }
        }
    }

    post {
        failure {
            slackSend channel: '#dev-alerts', message: "Build failed: ${env.JOB_NAME} #${env.BUILD_NUMBER}"
        }
    }
}
```

---

## 6. Mock RTSP — dev/test 에서 가짜 카메라

실제 IP 카메라 없이 개발/테스트 하려면 **mediamtx** 가 정답:

```yaml
# docker-compose.override.yml (dev) 에 추가
services:
  mock-camera:
    image: bluenviron/mediamtx:latest
    container_name: cd-mock-camera
    ports:
      - "8554:8554"      # RTSP
    volumes:
      - ./data/samples/forklift_sample.mp4:/sample.mp4:ro
      - ./infra/mediamtx/mediamtx.yml:/mediamtx.yml:ro
    networks:
      - cd-net
```

`infra/mediamtx/mediamtx.yml`:
```yaml
paths:
  test-cam:
    runOnInit: ffmpeg -re -stream_loop -1 -i /sample.mp4 -c copy -f rtsp rtsp://localhost:8554/test-cam
```

→ 컨테이너 안에서 `rtsp://mock-camera:8554/test-cam` 으로 접근 가능. 실 카메라 환경 모방.

---

## 7. 환경별 데이터 / 모델 분리

### 모델
- **dev/test**: dummy 모델 (10MB, 빠름) 또는 yolov8n
- **staging**: 운영 모델 직전 버전 (yolov8s.engine)
- **prod**: 최신 운영 모델 (yolov8s-tensorrt-fp16.engine)

S3 구조:
```
s3://collision-models/
├── dev/        — 개발자 실험용 (자유롭게 push)
├── staging/    — 검증 중 모델
└── prod/       — 운영 모델 (read-only)
```

### 데이터
- **dev/test**: `data/samples/` (git LFS 또는 외부 다운로드)
- **staging**: `s3://collision-data-staging/`
- **prod**: `s3://collision-data-prod/`

### Secrets
- **dev**: `.env.dev` (로컬 파일, gitignored)
- **test**: GitHub Actions secrets / Jenkins credentials
- **staging/prod**: AWS Secrets Manager 또는 HashiCorp Vault

→ 코드에선 `os.getenv("DATABASE_URL")` 만 — 환경별 다른 값 자동 주입.

---

## 8. 환경별 머신 사양

| 환경 | 머신 | 스펙 | 비용 |
|---|---|---|---|
| dev | 개발자 PC | 본인 노트북 | $0 |
| test | CI runner (GitHub Actions) | 2vCPU 7GB | $0 (public repo 무제한) |
| staging | 작은 GPU VM 또는 RTX 3060 PC | 1 GPU, 16GB RAM | $50~100/월 |
| prod | 엣지 GPU PC | RTX 3060/T4, 32GB RAM | $0 (사다놓은 것) |

→ staging 이 가장 큰 추가 비용. 우리는 **prod 로 직접 가지 말고 staging 한 단계 거치는 게 정석**.

대안: staging 도 형 PC 의 다른 docker compose 프로젝트로 띄움. 비용 0, 분리는 약함.

---

## 9. 인프라 / DE 포트폴리오 가치

이력서에 박을 키워드:
- ✅ **Multi-environment deployment** (dev/test/staging/prod)
- ✅ **CI/CD pipeline** with environment-aware deploy
- ✅ **Mock RTSP via mediamtx** for testing without real cameras
- ✅ **Configuration management** (env-specific compose files, secrets)
- ✅ **Manual approval gates** for production
- ✅ **Branch-based deployment** strategy

---

## 10. Phase 별 도입 순서

| Phase | 추가 |
|---|---|
| 1 | docker-compose.yml + override.yml (dev only) |
| 2 | docker-compose.test.yml + GitHub Actions CI |
| 3 | mediamtx mock RTSP |
| 4 | **Jenkins 셋업** + docker-compose.staging.yml + staging 머신 |
| 5 | docker-compose.prod.yml + prod 배포 자동화 + manual approval |
| 6 | Multi-environment monitoring (Prometheus 인스턴스 분리) |

---

## 11. 흔한 함정

### ① Secrets 가 git 에 들어감
- `.env.dev`, `.env.staging`, `.env.prod` 모두 **`.gitignore`** 에 등록
- `.env.example` (값 없는 템플릿) 만 git 에
- 실제 값은 1Password / Vault / Secrets Manager / GitHub secrets

### ② dev 와 prod 의 OS / 라이브러리 차이
- dev: Mac/Windows
- prod: Linux
- → **모든 환경 docker container 안에서 동작** 보장 (이미 우리 setup)

### ③ test 환경이 prod 못 잡는 차이
- dev/test: CPU, 작은 모델 → fps/latency 검증 무의미
- staging: 실제 GPU 로 검증 필수

### ④ 환경별 머신 IP / hostname 하드코딩
- 절대 X. 모두 env 변수로.
- `BACKEND_URL=http://staging-backend.internal:8080` 형태

---

## 결론

- **4 환경 (dev/test/staging/prod) 분리** 가 인프라 표준
- 우리 프로젝트는 **docker compose 파일 분기** 로 구현 — 이미 `override.yml` 로 dev/prod 분리 시작
- staging 추가가 가장 큰 의미 (운영 직전 검증)
- mediamtx 로 mock RTSP — 실 카메라 없이 dev/test 가능
- Jenkins 가 환경별 자동 배포 오케스트레이션
- **Phase 4 에 본격 도입** — 이력서/포트폴리오 가치 ↑
