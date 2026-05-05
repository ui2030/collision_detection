# AWS Services & MLOps — 우리 프로젝트 trade-off

## 1. SageMaker — 정체와 학습 가치

### 정체

Amazon SageMaker = AWS 의 **End-to-End ML 플랫폼**. 학습 / 배포 / 모니터링을 한 곳에서.

주요 구성:
| 컴포넌트 | 역할 |
|---|---|
| Notebook Instances | 클라우드 Jupyter (관리형) |
| Training Jobs | GPU 인스턴스에서 학습 자동 실행 + 결과 S3 저장 |
| Hyperparameter Tuning | 자동 하이퍼파라미터 검색 |
| Model Registry | 학습한 모델 버저닝 |
| **Endpoints** | 실시간 추론 서버 (auto-scale) |
| Async Inference | 긴 추론 작업 |
| Pipelines | 학습 → 평가 → 배포 워크플로 |
| Model Monitor | drift detection (입력 분포 변화 감지) |
| Ground Truth | 라벨링 서비스 (사람이 라벨) |
| Feature Store | 피처 관리 |
| Studio | IDE 통합 환경 |

### 현업 사용 패턴

| 회사 종류 | ML 플랫폼 사용 패턴 |
|---|---|
| 글로벌 빅테크 | 자체 플랫폼 (Google Vertex, Meta FBLearner 등) |
| AWS 정착 스타트업 | SageMaker 풀 사용 |
| **한국 중소/중견 기업** | **온프레미스 학습 + 자체 추론 서버** (비용 통제) |
| 한국 대기업 | 자체 ML 플랫폼 (LG, 삼성, 네이버 등) |
| 학교/연구소 | 학교 GPU 서버 + W&B / MLflow |

### 우리 케이스에 SageMaker 가 오버스펙인가?

**그렇다, 일부 측면은**:
- 우리 모델: pretrained YOLO + fine-tune → 학습 시간 짧음 (몇 시간)
- 카메라 1대 → 추론 endpoint 자동 스케일 의미 X
- 비용: 학습 1회 시 GPU 시간당 $4+ (g4dn 4xlarge), 한 달이면 $$$
- 락인: SageMaker 의존 코드는 다른 곳에 옮기기 어려움

**그래도 학습 가치는 있다**:
- **이력서 키워드**: "AWS SageMaker" 가 적혀있으면 채용 필터 통과
- **MLOps 표준 도구** 중 하나라 한 번 만져본 경험 가치
- **Free tier**: 매월 일정 무료 (초기엔 비용 거의 0)

### 권장

| 단계 | SageMaker 사용 |
|---|---|
| MVP / 학습 | ❌ — 로컬 GPU 또는 Colab Pro 로 학습 |
| 포트폴리오 완성 | 🟡 — **딱 한 번** training job 돌려보고 이력서에 기록 |
| 실운영 (다중 사이트) | 🟡 — 자체 운영 vs SageMaker 비용 비교 후 결정 |

**현업 답**: "온프레 학습 + 추론 서버에서만 돌린다" 가 맞음. 우리도 그 길로 가는 게 효율적. SageMaker 는 **이력서/포트폴리오용으로 한 번 체험** 정도가 가성비 최선.

---

## 2. AWS 서비스별 우리 프로젝트 권장

### 권장 등급
- ✅ **추천**: 우리 케이스에 잘 맞음
- 🟡 **조건부**: 특정 단계에서만 의미
- ❌ **비추**: 우리 규모엔 과함 / 학습 가치 낮음 / 락인

### 영상 / 추론

| AWS 서비스 | 권장 | 이유 |
|---|---|---|
| Kinesis Video Streams | ❌ | 영상 클라우드 안 보냄 (엣지 처리) |
| AWS Panorama | ❌ | $$$$ Appliance, 락인 |
| SageMaker Endpoint | ❌ for inference | 영상 안 받음 (이미지만) |
| EC2 g4dn / g5 | 🟡 학습 시에만 | 로컬 GPU 우선 |
| Lambda | ❌ | GPU 없음 |

### 메시지 / 큐

| 서비스 | 권장 | 이유 |
|---|---|---|
| IoT Core (MQTT) | 🟡 다중 사이트 가면 | 자체 mosquitto 또는 직접 호출이 학습 가치 ↑ |
| Kinesis Data Streams | ❌ | 우리 규모엔 과함 |
| SQS | 🟡 비동기 작업 | Redis 큐로도 충분 |
| SNS | ✅ 알림 단계 | SMS/이메일/Slack fan-out |
| API Gateway WS | 🟡 다중 사이트 | 자체 FastAPI WS 가 학습 가치 ↑ |

### 데이터베이스

| 서비스 | 권장 | 이유 |
|---|---|---|
| RDS PostgreSQL | 🟡 운영 단계 | MVP 는 로컬 PG 컨테이너 |
| Aurora Serverless | ❌ | 우리 규모엔 과함 |
| DynamoDB | ❌ | 학습 곡선 + 패턴 차이 |
| Timestream | ❌ | Niche, transferability 낮음 |
| **S3** | ✅ **처음부터** | 거의 무료, 표준 |

### 컴퓨팅 / 컨테이너

| 서비스 | 권장 | 이유 |
|---|---|---|
| EC2 + docker compose | ✅ MVP | 학습 가치 ↑ |
| ECS Fargate | 🟡 운영 | 컨테이너 매니지드 |
| EKS | ❌ MVP | 너무 복잡 |
| App Runner | 🟡 frontend | 단순 배포 |
| Lambda | 🟡 알림 함수 | 짧은 작업만 |

### Frontend / 네트워크

| 서비스 | 권장 | 이유 |
|---|---|---|
| **CloudFront + S3** | ✅ React 호스팅 | 거의 무료 |
| Amplify | 🟡 학습 가치 | 자동 배포 편리 |
| ALB | 🟡 운영 | WebSocket 지원 |
| Cognito | 🟡 운영 | 자체 JWT 도 OK |
| ACM (TLS 인증서) | ✅ 무료 | Let's Encrypt 대안 |

### CI/CD

| 서비스 | 권장 | 이유 |
|---|---|---|
| CodePipeline / CodeBuild | ❌ | UI 옛날, 사용처 적음 |
| **GitHub Actions → AWS** | ✅ | 우리 규모/학습 목적 정답 |
| **Jenkins** | ✅ (형 선택) | 대기업/금융 표준, 학습 가치 ↑ |
| ECR | 🟡 ECS 가면 | GHCR 무료 대안 |

### MLOps

| 서비스 | 권장 | 이유 |
|---|---|---|
| SageMaker Training | 🟡 한 번 체험 | 로컬 GPU + W&B 가 더 가성비 |
| SageMaker Pipelines | 🟡 학습 가치 | DVC + GitHub Actions 대안 |
| SageMaker Model Registry | ❌ MVP | S3 + git tag |
| Ground Truth | ❌ | $$$, CVAT 무료 대안 |

---

## 3. 단계별 AWS 사용 — 비용 추정

### Phase 1~3 (MVP)
- 로컬 docker compose 만 — **AWS $0**

### Phase 4 (포트폴리오 완성)
- S3 (모델 백업, 클립 백업): $1~5/월
- (선택) SageMaker training job 1~2회: $5~20 (one-time)
- GitHub Actions → AWS 배포: $0
- **합계: 월 $5~10**

### Phase 5 (실운영 시나리오)
- IoT Core: $1~5/월 (메시지 양에 따라)
- ECS Fargate: $20~50/월 (작은 서비스)
- RDS PG (db.t4g.micro): $15/월
- S3 + CloudFront: $5~10/월
- ALB: $20/월
- CloudWatch: $5/월
- **합계: 월 $70~100** (작은 운영)

→ MVP 는 거의 공짜. 운영 흉내내도 월 $100 미만.

---

## 4. MLOps 의 Ops 측면 — 무엇을 더 알아야 하나

**MLOps = ML + DevOps**. ML 부분은 모델/데이터, **Ops 부분은 인프라/운영**.

### Ops 영역 핵심 6가지

#### ① 모델 배포 자동화 (CI/CD for ML)
- 학습 끝난 모델 → 자동으로 추론 서버에 배포
- 도구: GitHub Actions, Jenkins, ArgoCD
- 키워드: Continuous Training (CT), Continuous Deployment (CD)

#### ② 모델 버저닝
- 어떤 모델이 어떤 버전이고, 어떤 데이터로 학습됐는지 추적
- 도구: MLflow Model Registry, DVC, S3 + 태그
- 우리 적용: S3 에 `models/yolov8s-v1.0-20250101/best.pt` 식으로

#### ③ 모니터링 — 두 가지
- **시스템 모니터링**: GPU 사용률, latency, fps, 에러율
  - 도구: Prometheus + Grafana (자체) / CloudWatch (AWS)
- **모델 모니터링** (drift detection): 입력 분포 변화, 정확도 저하
  - 도구: SageMaker Model Monitor, Evidently AI, 자체 구현
  - 우리 적용: 일별 detection count 변화, confidence 분포 추적

#### ④ 데이터 파이프라인
- 새 데이터 수집 → 라벨링 → 검증 → 학습용 dataset 갱신
- 도구: Airflow, Prefect, Dagster
- 우리 적용 (단순): S3 폴더에 라벨된 클립 쌓이면 cron 으로 처리

#### ⑤ 롤백 / A/B 테스트
- 새 모델 배포 후 문제 시 즉시 이전 버전으로 복원
- canary 배포: 10% 트래픽만 새 모델로 보내서 검증
- 도구: Kubernetes + Argo Rollouts, 자체 nginx 분기

#### ⑥ 인프라 코드화 (IaC)
- 인프라 셋업을 코드로 (수동 클릭 X)
- 도구: Terraform / OpenTofu, AWS CDK, Pulumi
- 우리 적용: Phase 4+ 에서 AWS S3, IAM 정도 IaC 로

→ 각 영역 상세 설명·코드 예제·단계별 도입 순서·학습 우선순위 전체:
**[13-mlops-ops-areas.md](13-mlops-ops-areas.md)** 참고.

---

## 5. 우리 프로젝트의 인프라/DE 포트폴리오 강화 계획

### Phase 4 추가 (Docker 너머)

```mermaid
flowchart TB
    subgraph DEV["개발자 PC"]
        CODE["Code (git push)"]
    end

    subgraph CI["Jenkins (별도 VM)"]
        BUILD["Build + Test"]
        IMAGE["Docker image push"]
    end

    subgraph EDGE["Edge PC (k3s)"]
        K3S["k3s cluster"]
        FE_POD["frontend pod"]
        BE_POD["backend pod"]
        INF_POD["inference pod (GPU)"]
        DB_POD["postgres pod"]
        PROM["Prometheus"]
        GRAF["Grafana"]
        LOKI["Loki (logs)"]
    end

    subgraph CLOUD["AWS (Terraform 관리)"]
        ECR["ECR (image registry)"]
        S3["S3 (clips, models)"]
        CW["CloudWatch (백업 모니터링)"]
    end

    CODE --> BUILD
    BUILD --> IMAGE
    IMAGE --> ECR
    ECR --> K3S
    K3S --> FE_POD & BE_POD & INF_POD & DB_POD
    INF_POD -.events.-> S3
    PROM -.scrape.-> FE_POD & BE_POD & INF_POD
    GRAF -.query.-> PROM
    GRAF -.query.-> LOKI
```

이렇게 가면 이력서에:
- ✅ Docker / docker compose
- ✅ Kubernetes (k3s)
- ✅ Jenkins CI/CD
- ✅ Prometheus + Grafana 모니터링
- ✅ Loki 로그 집중화
- ✅ Terraform IaC
- ✅ AWS (ECR, S3, CloudWatch)
- ✅ MLOps (모델 배포 자동화)
- ✅ Edge computing (GPU 추론)

→ **인프라/DE 포지션 포트폴리오로 강함**.

### 단점 인정
- 학습 시간 + 셋업 시간이 크게 늘어남 (1~2개월 추가)
- k8s 디버깅 자체가 또 다른 학습
- "포트폴리오 위해 도구 다 박는다" 는 비판 가능 → **각 도구가 왜 필요한지** 발표에서 설명할 수 있어야 함

---

## 결론

- **SageMaker**: 학습 가치는 있지만 우리 케이스엔 오버스펙. **한 번 training job 돌려보고 이력서 기록** 정도가 가성비 최선.
- **현업 패턴**: 한국 중소/중견은 온프레 학습 + 자체 추론 서버. **우리도 그 길로**.
- **MLOps Ops 측면**: CI/CD, 모니터링, IaC, 컨테이너 오케스트레이션이 핵심. **Jenkins + k3s + Prometheus + Terraform** 이 인프라/DE 포트폴리오 표준.
- **Docker 만으론 부족** — 2025년 인프라 포지션 노리면 k8s + 모니터링 + IaC 까지 묶어야 함.
