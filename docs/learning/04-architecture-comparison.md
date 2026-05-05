# 3가지 아키텍처 비교 — 충돌 감지 시스템

> 우리 프로젝트 (Phase 4), 한국 현업 표준, 글로벌 SaaS 3가지 아키텍처를 비교.
> 발표/이력서 작성 시 "우리가 어느 수준을 목표로 하고 있는가" 포지셔닝 참고용.

---

## 1. 우리 프로젝트 — Phase 4 운영 진입

형이 실제 만들 수준.

```mermaid
flowchart LR
    subgraph FIELD["FIELD (현장)"]
        CAM["IP Camera<br/>(RTSP)"]
        MOCK["mediamtx<br/>(mock RTSP, dev only)"]
    end

    subgraph EDGE["EDGE PC (현장 GPU)"]
        direction TB

        subgraph INGEST_LAYER["영상 처리"]
            INGEST["video-ingest<br/>(RTSP reader)"]
            RECORDER["recorder<br/>(ffmpeg segment<br/>5s buffer)"]
        end

        subgraph INFERENCE_LAYER["추론 + 판정"]
            INFER["inference<br/>YOLOv8s + DeepSORT<br/>+ 충돌판정<br/>(Adaptive fps)"]
        end

        subgraph BACKEND_LAYER["백엔드"]
            BE["backend<br/>FastAPI + WebSocket"]
            REDIS[("Redis<br/>실시간 캐시")]
            PG[("PostgreSQL<br/>events / cameras /<br/>모델 버전")]
        end

        subgraph PROXY_LAYER["프록시 / 프론트"]
            NGINX["nginx<br/>reverse proxy"]
            FE["frontend (React)<br/>대시보드"]
        end

        subgraph STORAGE_LAYER["저장소"]
            SEG[("data/segments<br/>5s ffmpeg")]
            CLIPS[("data/clips<br/>±5s 위험 영상")]
            MODELS[("models/<br/>YOLO weights")]
        end

        subgraph OBS["관측성"]
            PROM["Prometheus"]
            GRAF["Grafana"]
            LOKI["Loki<br/>(logs)"]
        end
    end

    subgraph CICD["CI/CD (별도 VM 또는 GitHub Actions)"]
        GH["GitHub<br/>(repo)"]
        JENKINS["Jenkins<br/>(파이프라인)"]
    end

    subgraph CLOUD["AWS Cloud (백업/MLOps)"]
        S3CLIPS[("S3<br/>위험 클립 백업")]
        S3MODELS[("S3<br/>Model Registry")]
        SAGE["SageMaker<br/>(재학습, 1회 체험)"]
    end

    subgraph CLIENT["CLIENT"]
        BROWSER["Browser<br/>현장 모니터"]
    end

    CAM ==RTSP==> INGEST
    MOCK -.-> INGEST
    CAM ==RTSP==> RECORDER
    INGEST ==frames==> INFER
    INFER ==risk score==> BE
    INFER ==> REDIS
    BE ==WS==> NGINX
    NGINX ==> BROWSER
    FE -.정적 빌드.-> NGINX

    INFER --events--> PG
    INFER -.위험 트리거.-> RECORDER
    RECORDER --segments--> SEG
    RECORDER --clip 추출--> CLIPS
    BE --쿼리--> PG
    BE --쿼리--> REDIS

    CLIPS -.백업.-> S3CLIPS
    MODELS -.업로드.-> S3MODELS
    INFER -.모델 read.-> MODELS

    S3CLIPS -.학습 데이터.-> SAGE
    SAGE -.새 모델.-> S3MODELS
    S3MODELS -.OTA.-> MODELS

    GH -.push.-> JENKINS
    JENKINS -.deploy.-> EDGE

    INGEST & INFER & BE -.metrics.-> PROM
    INGEST & INFER & BE -.logs.-> LOKI
    PROM --> GRAF
    LOKI --> GRAF
    GRAF -.viewer.-> BROWSER
```

**키 컴포넌트 8개**: ingest / recorder / inference / backend / Redis / PG / nginx / frontend
**보조 인프라 5개**: Jenkins / Prometheus / Grafana / Loki / S3
**환경**: dev/test/staging/prod 분리

---

## 2. 현업 표준 — 한국 중견 산업안전 AI 솔루션

예: Wobble / 알체라 류 회사가 가정.

```mermaid
flowchart LR
    subgraph SITE["고객 사이트 (공장)"]
        CAMS["IP Cameras × N"]
        EDGE_BOX["Edge Appliance<br/>(NVIDIA Jetson Orin<br/>또는 자체 박스)<br/><br/>- DeepStream<br/>- TensorRT YOLO<br/>- ffmpeg segment<br/>- Local SQLite (캐시)<br/>- Local NVR<br/>- MQTT publisher"]
        ALARM["하드웨어 알람<br/>(사이렌, LED)"]
        LOCALMON["현장 모니터"]
    end

    subgraph AWS["AWS / 자체 클라우드"]
        IOT["IoT Core<br/>(MQTT broker)"]
        KDS["Kinesis<br/>Data Streams"]

        subgraph SVC["서비스 layer"]
            ECS["ECS Fargate<br/>(API)"]
            ALB["ALB<br/>(WSS, TLS)"]
            COGNITO["Cognito<br/>(Auth)"]
        end

        subgraph DATA["데이터 layer"]
            RDS[("RDS PostgreSQL<br/>events 통합")]
            S3DATA[("S3<br/>(영상/모델)")]
            TS[("Timestream<br/>시계열 메트릭")]
        end

        subgraph ML["MLOps"]
            SAGE["SageMaker<br/>Pipelines"]
            REG["Model Registry"]
            GT["Ground Truth<br/>(라벨링)"]
        end

        subgraph DASH["관제"]
            CF["CloudFront<br/>+ S3 (React)"]
            CW["CloudWatch"]
            SNS["SNS<br/>(SMS/Email)"]
        end
    end

    subgraph USERS["사용자"]
        ADMIN["관제자"]
        OPS["현장 작업자<br/>(SMS 알람)"]
    end

    CAMS ==RTSP==> EDGE_BOX
    EDGE_BOX --위험 시--> ALARM
    EDGE_BOX --라이브 뷰--> LOCALMON

    EDGE_BOX ==MQTT events==> IOT
    EDGE_BOX --VPN--> KDS
    KDS --> ECS
    IOT --> ECS
    ECS --> RDS
    ECS --> TS
    EDGE_BOX -.위험 클립.-> S3DATA

    ECS --WSS--> ALB
    ALB --> CF
    CF --> ADMIN
    COGNITO -.auth.-> ALB

    ECS --위험--> SNS
    SNS --> OPS

    S3DATA -.클립.-> GT
    GT -.라벨--> SAGE
    SAGE --> REG
    REG -.OTA.-> EDGE_BOX

    EDGE_BOX & ECS -.metrics.-> CW
```

**특징**:
- Edge appliance = 자체 제작 박스 (Jetson 또는 자체 ASIC)
- MQTT 가 1차 메시지 버스 (IoT Core)
- 클라우드는 통합 관제 + MLOps
- VPN tunnel 로 사이트 ↔ 클라우드 연결
- 하드웨어 알람 + SMS

---

## 3. 글로벌 SaaS — Drishti / Verkada 스타일

```mermaid
flowchart LR
    subgraph CUST_A["Customer A 공장"]
        CAM_A["Cameras"]
        EDGE_A["Edge Box (Jetson)<br/>+ Custom OS<br/>+ Triton Server"]
    end

    subgraph CUST_B["Customer B 공장"]
        CAM_B["Cameras"]
        EDGE_B["Edge Box"]
    end

    subgraph CUST_N["Customer N..."]
        EDGE_N["Edge Box"]
    end

    subgraph PLATFORM["SaaS Cloud Platform"]
        direction TB

        subgraph TENANCY["Multi-tenant"]
            APIGW["API Gateway"]
            AUTH["Auth0 / Cognito"]
            ROUTER["Tenant Router<br/>(per-customer 격리)"]
        end

        subgraph K8S["Kubernetes (EKS)"]
            INGEST_POD["ingest pods"]
            API_PODS["API pods (auto-scale)"]
            INFER_POD["Inference pods<br/>(Triton)"]
            ANALYTICS["Analytics jobs"]
        end

        subgraph DATA_PLATFORM["Data Platform"]
            LAKE[("Data Lake<br/>(S3 + Iceberg)")]
            DWH[("Snowflake / Redshift")]
            FEATURES[("Feature Store")]
            VECTOR[("Vector DB<br/>(ReID 검색)")]
        end

        subgraph ML_PLATFORM["ML Platform"]
            TRAIN["Training (Ray / SageMaker)"]
            REGISTRY["MLflow Registry"]
            MONITOR["Drift Detection"]
            EXPERIMENTS["A/B / Canary"]
        end

        subgraph OBS["Observability"]
            DD["Datadog / Grafana Cloud"]
            PD["PagerDuty"]
        end

        subgraph DELIVERY["Delivery"]
            ARGO["ArgoCD<br/>(GitOps)"]
            TF["Terraform Cloud"]
        end
    end

    subgraph SAAS_USERS["SaaS 사용자"]
        WEB["Web App<br/>(React + WebRTC)"]
        MOBILE["Mobile App"]
    end

    CAM_A ==RTSP==> EDGE_A
    CAM_B ==RTSP==> EDGE_B
    EDGE_A & EDGE_B & EDGE_N ==encrypted MQTT/gRPC==> APIGW
    APIGW --> AUTH
    AUTH --> ROUTER

    ROUTER --> INGEST_POD --> INFER_POD
    INFER_POD --> API_PODS
    API_PODS --events--> LAKE
    INFER_POD -.clips.-> LAKE
    LAKE --> DWH
    LAKE --> FEATURES

    LAKE --> TRAIN
    TRAIN --> REGISTRY
    REGISTRY -.canary 배포.-> EDGE_A & EDGE_B & EDGE_N
    INFER_POD -.metrics.-> MONITOR
    MONITOR -.drift.-> TRAIN

    INFER_POD -.feature.-> VECTOR
    API_PODS -.search.-> VECTOR

    ARGO -.deploy.-> K8S
    TF -.provision.-> PLATFORM

    API_PODS --WSS--> WEB
    API_PODS --> MOBILE

    K8S -.metrics/logs.-> DD
    DD --> PD
```

**특징**:
- Multi-tenant (고객사별 격리)
- Kubernetes (EKS) 풀 활용
- Data lake + Warehouse (분석 / BI)
- Vector DB (cross-camera ReID 검색)
- GitOps (ArgoCD) + Terraform Cloud
- A/B + Canary 자동 배포

---

## 4. 3가지 비교표

| 영역 | 우리 (Phase 4) | 현업 표준 (한국 중견) | 글로벌 SaaS |
|---|---|---|---|
| 고객 수 | 단일 사이트 | 1~수십 사이트 | 멀티 테넌트 N사 |
| 엣지 | x86 + GPU PC | 자체 박스 (Jetson 등) | 자체 박스 + Triton |
| 메시지 | 직접 호출 + Redis | MQTT (IoT Core) | gRPC / MQTT 암호화 |
| DB | 로컬 PG | RDS PG (통합) | Lakehouse (S3 + Iceberg) |
| 추론 서버 | FastAPI | DeepStream + ECS | Triton (Kubernetes) |
| 라벨링 | 수동 (CVAT) | Ground Truth | 자체 협업 도구 |
| 컨테이너 | docker compose | ECS Fargate | EKS (Kubernetes) |
| 배포 | Jenkins | CodePipeline 또는 Jenkins | ArgoCD (GitOps) |
| IaC | Terraform (작게) | Terraform / CDK | Terraform Cloud |
| 관측성 | Prometheus + Loki | CloudWatch + Sentry | Datadog + PagerDuty |
| ReID 검색 | ❌ | △ | ✅ Vector DB |
| Auth | 단일 / FastAPI JWT | Cognito | Auth0 + RBAC |
| 학습 인프라 | 형 PC + SageMaker 1회 | SageMaker Pipelines | Ray + 자체 platform |

---

## 5. 우리 아키텍처에 채용할 패턴

### Phase 4 에 추가 검토
- **MQTT (자체 mosquitto)** — 현업 표준 패턴 학습 가치 (IoT Core 가기 전 단계)
- **DeepStream pipeline** 검토 — NVIDIA 표준, TensorRT 전환과 함께
- **WebRTC** — HLS 대안, latency 100~300ms

### Phase 5+ 차별화
- **Triton Inference Server** — 모델 여러 개 서빙 (이력서 키워드)
- **k3s** → 다중 머신 운영 (5 머신 분리)
- **ArgoCD GitOps** — Jenkins 보다 모던
- **Vector DB** (Qdrant) — cross-camera ReID 검색

### 의도적으로 안 할 것
- ❌ Multi-tenant — 단일 고객 가정
- ❌ Lakehouse — 우리 규모엔 PG + S3 충분
- ❌ Ground Truth — CVAT 무료 대안

---

## 6. CI/CD 단계별 도입 순서

```
Step 1  docker compose up (현재 skeleton 동작 검증)
Step 2  Mock RTSP — docker-compose.override.yml 에 mediamtx 추가
Step 3  GitHub Actions test 환경 (.github/workflows/test.yml)
Step 4  Jenkins 셋업 (staging/prod 파이프라인)
Step 5  Prometheus + Grafana (fps, latency, GPU, 알람 카운트)
Step 6  Loki 로그 집중화
Step 7  Terraform (S3 버킷 + IAM)
```

자세한 환경 분리 설정: [dev-test-environments.md](dev-test-environments.md)
