# 실시간 CCTV 충돌 감지 — 인프라 아키텍처 + 운영 지식 + 단계별 도입 Plan

> 인프라 담당자 (Jun) 입장에서 "이 프로젝트 운영 / 양산까지 가려면 무엇을 알아야 하고
> 언제 무엇을 도입해야 하는지" 한 파일에 정리. 신규 합류자 / AI 가 처음 읽을 때
> 시스템 전체 그림 + 의사결정 배경을 5-10 분 안에 파악하는 게 목표.

---

## TL;DR (한 페이지 요약)

**시나리오**: 공장 CCTV → 충돌 위험 감지 → 실시간 알림. 양산 시 공장마다 카메라 1-N 대.

**핵심 제약**: 추론 latency. 30fps = 33ms / 프레임. 클라우드 왕복 100-300ms 면 즉시 감지 불가능.

**아키텍처 정답 (하이브리드)**:
- **공장 (on-prem)**: GPU PC — YOLO + DeepSORT + 위험도 계산. 추론 결과만 클라우드로.
- **AWS Cloud**: backend API + DB + 영상 저장 + 알림 fan-out + 모니터링 + CI/CD.

**비용 (MVP)**: 클라우드 ~$40-80/월 (작은 인스턴스). on-prem PC 1대 (자가).
**비용 (운영)**: 카메라 1대당 inference 부담은 on-prem 한계, 클라우드는 사용자/저장량에 비례.

**최우선 다음 작업**:
1. 아키텍처 다이어그램 픽스 (이 문서)
2. inference → backend 실제 통합 (지금은 backend 가 자체 더미 broadcast)
3. DB 도입 (Phase 6 예정 → 미리 SQLAlchemy 셋업)
4. AWS 작은 EC2 1대 띄워서 backend 만 클라우드 배포 — 양산 시뮬레이션

---

## 1. 시나리오 / 페르소나

### 1.1. 누가 쓰는가

- **공장 안전 관리자** (주 사용자): CCTV 모니터에서 충돌 위험 즉시 인지 → 작업자에게 무전 / 비상정지.
- **본사 관리팀**: 여러 공장의 사고 통계 / 위험 핫스팟 분석 — 주간/월간 리포트.
- **개발자/운영자**: 시스템 health, 모델 정확도, alert 빈도 모니터링.

### 1.2. 언제 / 어디서 동작

- **24/7 실시간**: 공장 내 카메라가 항상 켜져있음.
- **위험 발생 빈도 낮음**: 진짜 충돌 위험은 하루 0-10건. 99%는 "정상" 상태.
- **alert 응답 시간 요구**: < 1초 (작업자가 반응할 시간 확보).

### 1.3. 운영 환경 가정

- 공장당 카메라 1-10대 (시작은 1).
- 공장은 한국 / 동남아 (klar 인터넷, 가끔 불안정).
- 클라우드는 AWS Seoul region 가정.
- on-prem 머신: GPU 있는 NUC / 일반 PC. 공장 IT 표준 PC 가정.

---

## 2. 핵심 제약 — Latency 분석

### 2.1. 시간 예산

```
카메라 → 작업자 알림 (목표 < 1 초)
├── 카메라 → 추론 PC          : 1-5ms (LAN)
├── YOLO + DeepSORT 추론       : 30-100ms (GPU 1 프레임)
├── 위험도 계산                : 1-2ms (수식)
├── 추론 PC → AWS              : 30-80ms (왕복)
├── AWS backend 처리           : 5-20ms
├── AWS → 모니터 클라이언트    : 10-50ms (WS broadcast)
└── 화면 렌더 + 사람 인지      : 100-300ms (사람 반응시간 포함)
```

→ 합치면 200-500ms. 예산 1초 안. **추론 자체가 가장 큰 단계**.

### 2.2. 클라우드 추론은 왜 위험한가

만약 영상을 클라우드로 보내서 추론까지 한다면:
- 카메라 → 클라우드 영상 전송: 30fps × 1080p 압축 = 5-10 Mbps × 카메라 N 대
- 영상 도착까지 100-200ms 추가
- 추론까지 합치면 300-500ms
- 알림이 작업자한테 가는 데 1-2초

→ **충돌 발생 후 알림 도착** 가능성. 의미 없음.

게다가:
- 인터넷 끊기면 시스템 마비. 공장은 인터넷 불안정 가정해야.
- 클라우드 비용 = 카메라 수 × 24시간 영상 처리. GPU 인스턴스가 비쌈.

### 2.3. 우리 정답 — 하이브리드 (Edge + Cloud)

```
[공장 (on-premise)]                         [AWS Seoul]

  ┌──────────────────┐
  │  CCTV 카메라     │
  │  (RTSP 스트림)   │
  └────────┬─────────┘
           │ LAN (1-5ms)
           ▼
  ┌────────────────────────┐
  │  Inference PC (GPU)    │
  │  YOLO + DeepSORT       │   알림 + 클립
  │  + 위험도 + 예측       │ ─────────HTTPS────────┐
  └────────────────────────┘                       │
           │ 영상 (로컬 임시 보관, 위험 시점만 업로드)
           ▼                                       │
  ┌────────────────────────┐                       │
  │  Local Disk / NAS      │                       │
  │  (ring buffer, 24h)    │                       │
  └────────────────────────┘                       │
                                                   ▼
                                   ┌──────────────────────────┐
                                   │  Backend API (EC2)        │
                                   │  /ws/detect (broadcast)   │
                                   │  /api/* (REST)             │
                                   └──────────────────────────┘
                                                   │
                                                   ▼
                                   ┌──────────────────────────┐
                                   │  RDS PostgreSQL           │
                                   │  (이벤트, 메타, 사용자)    │
                                   └──────────────────────────┘
                                                   │
                                                   ▼
                                   ┌──────────────────────────┐
                                   │  S3 (영상 클립, 백업)     │
                                   │  + Lifecycle (cold storage) │
                                   └──────────────────────────┘
```

**핵심 통신 패턴**:
- 공장 → 클라우드: **작은 JSON 메시지** (DetectionFrame / CollisionAlert) + **영상 클립** (위험 시점 5-10초만).
- 클라우드 → 공장: 거의 없음. 모니터링 클라이언트 (관리자 노트북) 가 클라우드로 직접 접속.

→ 인터넷 대역폭 사용량 작음. 공장에 인터넷 잠깐 끊겨도 추론 자체는 계속 됨 (메시지만 큐잉).

### 2.4. 우리 프로젝트 (포트폴리오) 의 시뮬레이션

지금 우리는 진짜 공장 PC 가 없으니 **AWS 에서 GPU 인스턴스 빌려서 on-prem 시뮬레이션**:
- `g5.xlarge` (NVIDIA A10G, ~$300/월) — 24시간 켜두면 비싸니 시연 시에만.
- 또는 노트북 GPU (M1 MPS 또는 RTX) 로 inference 컨테이너 실행 + 나머지 클라우드.

**시연 시 latency 트릭**: 영상을 천천히 재생 (0.5x 속도) → 30fps 실제는 15fps 처리 → CPU 로도 가능, 클라우드 거쳐도 충돌 알림이 시각적으로 의미 있음.
실제 공장 양산 시엔 on-prem GPU 필수임을 시연 발표에서 명시.

---

## 3. 컴포넌트 인벤토리 (필요한 컴퓨터/서비스 전체 목록)

각 컴포넌트의 역할 + 권장 스펙 + 도입 단계.

### 3.1. Compute (계산 자원)

| 컴포넌트 | 역할 | 권장 스펙 | 도입 시점 | 우리 상태 |
|---|---|---|---|---|
| **Inference 서버** | YOLO + DeepSORT + 위험도 | GPU (A10G/T4 등) | 항상 | 컨테이너 ✅, 실제 모델 🔲 |
| **Backend API** | REST + WebSocket fan-out + 비즈니스 로직 | t3.small (2 vCPU, 2GB) | 항상 | 컨테이너 ✅ |
| **Frontend Serving** | React 빌드 결과물 (정적) | t3.micro 또는 S3+CloudFront | 항상 | Nginx 컨테이너 ✅ |
| **Jenkins Server** | CI/CD 파이프라인 | t3.medium | Phase 5 | Jenkinsfile ✅, 서버 🔲 |
| **(선택) Worker 서버** | 비동기 task (이메일, 영상 변환) | t3.small | Phase 6+ | 🔲 |

### 3.2. Storage (저장)

| 컴포넌트 | 역할 | 추천 옵션 | 우리 상태 |
|---|---|---|---|
| **DB** | 메타데이터, 이벤트, 사용자 | RDS PostgreSQL (managed) | 메모리 dict, Phase 6 PG |
| **영상 파일 저장** | 사고 영상 클립, 학습 데이터 | S3 (Standard / Glacier IA tier) | 🔲 |
| **모델 가중치** | YOLO weights, 학습된 모델 | S3 (versioned bucket) | 🔲 |
| **로컬 버퍼 (on-prem)** | 24시간 ring buffer (위험 시점만 S3 업로드) | 로컬 디스크 / NAS | 🔲 |
| **백업** | DB snapshot, S3 cross-region | RDS automated + S3 replication | 🔲 |

### 3.3. Network (네트워크)

| 컴포넌트 | 역할 | AWS 서비스 | 우리 상태 |
|---|---|---|---|
| **VPC** | 격리된 네트워크 공간 | AWS VPC | 🔲 |
| **Load Balancer** | backend N대 일 때 트래픽 분산 | ALB (Application LB) | 🔲 |
| **CDN** | frontend 정적 파일 글로벌 캐시 | CloudFront | 🔲 |
| **DNS** | 도메인 → IP 매핑 | Route 53 | 🔲 |
| **VPN / Bastion** | prod 서버 SSH 접근 보안 | Session Manager (preferred) | 🔲 |

### 3.4. 메시지 / 캐시 (선택적)

| 컴포넌트 | 역할 | 선택 | 도입 시점 |
|---|---|---|---|
| **메시지 큐** | inference → backend 비동기 / 다중 consumer / 백압 (back-pressure) | Redis Streams (간단) / SNS+SQS (AWS 표준) / Kafka (오버킬) | Phase 7+ (다중 카메라) |
| **캐시** | 자주 조회되는 데이터 (사용자 세션, 최근 알림) | ElastiCache Redis / Memcached | Phase 6 후 |
| **알림 fan-out** | SMS / 이메일 / Slack / 푸시 | SNS + Lambda / 직접 통합 | Phase 6+ |

> **Kafka 가 필요한가?** 카메라 100대 + 다양한 consumer (실시간 알림 / 데이터 lake / 분석) 가
> 동시에 같은 이벤트 스트림 소비할 때 적합. 우리는 Phase 8+ 시점 검토. 그 전엔 SNS+SQS 또는 Redis Streams 충분.

### 3.5. 모니터링 / 로그 (운영 진입 전 필수)

| 컴포넌트 | 역할 | 선택 |
|---|---|---|
| **메트릭 수집** | CPU/메모리/응답시간/에러율 | Prometheus (자체) / CloudWatch (AWS) |
| **메트릭 시각화** | 대시보드 | Grafana (자체) / CloudWatch Dashboards |
| **로그 수집** | 모든 컨테이너 stdout/err 한 곳 | Loki (Grafana 짝) / CloudWatch Logs |
| **alert (운영)** | "에러율 > 1%" 같은 임계치 도달 시 운영자에게 SMS | Prometheus Alertmanager / CloudWatch Alarms + SNS |
| **APM (성능 분석)** | 어느 함수가 느린지 trace | OpenTelemetry / Sentry / DataDog |

> 우리 단계: Phase 7 에서 Prometheus + Grafana + Loki 자체 구성 (학습 가치). Phase 9+ 에 운영 부담 줄이려면 CloudWatch 로 마이그레이션 검토.

### 3.6. 보안 / 비밀 관리

| 컴포넌트 | 역할 | 권장 |
|---|---|---|
| **IAM** | 누가 무엇을 할 수 있는지 (least privilege) | AWS IAM, role 기반 |
| **Secrets** | DB 비번, API 키 등 코드에 하드코딩 X | AWS Secrets Manager / Parameter Store |
| **TLS** | HTTPS / wss:// | ACM 자동 인증서 + ALB / CloudFront |
| **WAF** | SQL injection, XSS 방어 | AWS WAF (ALB 앞) — Phase 9 |
| **방화벽** | 포트 노출 최소화 | Security Group (인바운드 화이트리스트) |

### 3.7. CI/CD

| 컴포넌트 | 역할 | 우리 선택 |
|---|---|---|
| **빌드 / 테스트 자동화** | PR 마다 lint/test/build | Jenkins (학습 가치 + 한국 SI 표준) |
| **컨테이너 이미지 저장소** | Docker 이미지 push/pull | ECR (AWS) / Docker Hub |
| **배포 자동화** | 새 이미지 → EC2/ECS 배포 | Jenkins → SSH / ECS update |
| **롤백** | 문제 시 이전 버전 복구 | 이미지 tag 기반 (이전 tag 다시 deploy) |

### 3.8. 인프라 코드화 (IaC)

| 컴포넌트 | 역할 | 권장 |
|---|---|---|
| **AWS 리소스 코드** | VPC/EC2/RDS 등 정의 | Terraform (표준) / Pulumi |
| **컨테이너 오케스트레이션** | 다중 호스트 컨테이너 관리 | Docker Compose (1대) → ECS / k3s (N대) → EKS (대규모) |

> 우리 단계: docker-compose 부터. Phase 8+ 에 ECS 또는 k3s 도입 (다중 카메라 시 inference 분산).

---

## 4. AWS 서비스 가이드 — 우리 시나리오에 어떻게 쓰는가

### 4.1. 핵심 (반드시 알아야)

#### EC2 (Elastic Compute Cloud)
"클라우드의 가상 머신". OS 단위로 빌리는 컴퓨터.
- **우리 사용**: backend / inference 시뮬레이션 / Jenkins
- **요금**: 인스턴스 타입 × 시간. t3.small ~$15/월, g5.xlarge ~$300/월 (24시간).
- **팁**: dev 시엔 needed 시에만 켜고 끄기. Spot Instance 70% 할인 (중단 가능 작업에).

#### RDS (Relational Database Service)
"매니지드 PostgreSQL/MySQL". DB 운영 (백업, 패치, replica) 자동.
- **우리 사용**: Phase 6 — backend 메모리 dict → RDS PostgreSQL.
- **요금**: db.t3.micro ~$15/월. Free tier 12개월.
- **장점**: 자동 백업 (point-in-time recovery 7일), 자동 패치, 모니터링 통합.

#### S3 (Simple Storage Service)
"오브젝트 스토리지". 파일 무제한 저장.
- **우리 사용**: 사고 영상 클립, 모델 가중치, DB 백업, frontend 정적 파일.
- **요금**: $0.023/GB/월 (Standard). 1GB 트래픽 $0.09 (Korea 외부).
- **Lifecycle**: 30일 후 IA tier (절반 가격), 90일 후 Glacier (1/10 가격, 복구 시간 김).

#### ALB (Application Load Balancer)
"여러 backend EC2 앞에 두는 트래픽 분배기". HTTP/HTTPS 처리.
- **우리 사용**: Phase 8+ backend N 대 일 때.
- **요금**: ~$20/월 + 트래픽.
- **자동**: TLS 종단 (HTTPS → HTTP 내부), health check.

#### CloudFront (CDN)
"전 세계 엣지에 정적 파일 캐싱". frontend 응답 빠르게.
- **우리 사용**: React 빌드 결과물 (services/frontend/dist) 저장 및 배포.
- **요금**: ~$0.085/GB 트래픽. 캐시 hit 률 높으면 거의 공짜.
- **TLS**: 자동 (ACM 무료 인증서).

#### Route 53 (DNS)
"도메인 이름 관리". example.com → IP 매핑.
- **우리 사용**: detect.factoryco.com 같은 도메인 운영.
- **요금**: $0.50/zone/월 + 쿼리당 적은 비용.

#### IAM (Identity and Access Management)
"누가 무엇을 할 수 있는지". 사용자/역할/정책.
- **우리 사용**: 모든 곳. EC2 가 S3 접근하려면 IAM Role.
- **요금**: 무료.
- **원칙**: least privilege — 필요한 권한만, 하드코딩 키 X.

#### VPC (Virtual Private Cloud)
"클라우드 안의 사설 네트워크". 서브넷 / 라우팅 / 게이트웨이.
- **우리 사용**: backend 와 RDS 를 같은 VPC, 외부 직접 접근 X.
- **요금**: 무료. NAT Gateway 는 별도.
- **패턴**: public subnet (ALB) + private subnet (backend, RDS) + NAT (private → 외부).

### 4.2. 부가 (있으면 좋음)

#### Lambda (Serverless 함수)
"이벤트 발생 시 자동 실행되는 짧은 함수". 서버 관리 불필요.
- **우리 사용**:
  - S3 에 새 영상 업로드 → Lambda 가 thumbnail 생성
  - DB 에 alert 추가 → Lambda 가 SMS/이메일 발송
  - 정기 cron (매일 통계 집계) — EventBridge + Lambda
- **요금**: 100만 호출/월 무료. 그 이상도 거의 공짜.
- **제약**: 최대 15분 실행, 메모리 10GB, /tmp 10GB.

#### SNS (Simple Notification Service)
"pub/sub fan-out". 한 메시지 → 여러 구독자에게 동시 송출.
- **우리 사용**: alert 발생 → SNS → SMS / 이메일 / Slack webhook / SQS 다 한 번에.
- **요금**: 100만 발행/월 무료.

#### SQS (Simple Queue Service)
"메시지 큐". producer 가 보내고 consumer 가 받음. 처리 못 하면 대기.
- **우리 사용**:
  - inference → backend 비동기 (실패해도 메시지 큐에 쌓임 → 복구 시 재처리)
  - 영상 변환 / 썸네일 같은 무거운 task 의 backlog
- **요금**: 100만 요청/월 무료.

#### ElastiCache (Redis)
"매니지드 Redis". 세션 / 캐시 / Streams.
- **우리 사용**: 사용자 세션, 최근 alerts 캐시, Phase 8+ 다중 worker 큐.
- **요금**: cache.t3.micro ~$13/월.

#### CloudWatch
"AWS 통합 모니터링". 메트릭 + 로그 + alert.
- **우리 사용**: EC2 CPU/메모리, RDS 슬로우쿼리, Lambda 에러 등 자동 수집.
- **요금**: 기본 메트릭 무료, 커스텀 / 로그는 사용량.

#### Secrets Manager / Parameter Store
"비밀 / 설정 저장". 코드 외부.
- **우리 사용**: DB 비번, JWT 시크릿, 외부 API 키.
- **요금**: Secrets $0.40/secret/월. Parameter Store 표준 무료.

#### EventBridge
"이벤트 라우터". cron + 서비스 간 이벤트 연결.
- **우리 사용**: 매일 자정 통계 집계 (Lambda trigger), S3 업로드 → workflow.

### 4.3. 미래 (Phase 9+)

#### SageMaker (ML 플랫폼)
모델 학습 / 배포 / 버저닝 / endpoint / drift 감지 통합.
- **우리 가치**: Phase 9 MLOps 1회 체험. 운영엔 비싸므로 학습 후 자체 구축으로 회귀 검토.

#### Bedrock (Generative AI)
foundation 모델 (Claude, Llama 등) API.
- **우리 가능성**: alert 자연어 요약, 영상 자동 캡션. 부수적.

#### Kinesis Video Streams
실시간 영상 스트리밍 — AWS 가 직접 영상 받음.
- **우리 가능성**: on-prem GPU 없을 때 백업. 비용 부담 큼.

---

## 5. 데이터 흐름 (전체) — 한 사고가 발생하면 어떤 일이 벌어지는가

```
[T+0ms] 카메라가 충돌 위험 장면 캡처 (RTSP 프레임)
      │
      ▼ LAN 1ms
[T+1ms] inference PC 가 프레임 받음
      │
      ▼ YOLO 검출 50ms + DeepSORT 트래킹 20ms
[T+71ms] 트랙 + bbox + direction 확보
      │
      ▼ 위험도 계산 1ms
[T+72ms] CollisionAlert 객체 생성 (track_ids, ttc, predicted_point, ...)
      │
      ┌───────────────┴───────────────┐
      │                               │
      ▼ HTTPS 50ms                    ▼ 로컬 디스크 즉시
[T+122ms] backend 도착          [T+72ms] 영상 ring buffer 마킹
      │ (위험 시점 ±5초 클립 저장 시작)
      ▼ DB INSERT 5ms
[T+127ms] RDS 에 alert 영구 저장
      │
      ▼ WebSocket broadcast 5ms
[T+132ms] 모니터링 클라이언트들에 메시지 fan-out
      │
      ┌─────────────────────────────┐
      ▼                             ▼
[T+150ms] 안전관리자 화면 빨간 배너 + 사운드
                                    │
                                    ▼ SNS publish
                                [T+200ms] SMS / Slack / 이메일 fan-out
                                    │
                                    ▼
                                [T+1-5초] 안전관리자 폰 진동, 메시지 도착

[T+5초 후] inference PC 가 ring buffer 의 위험 시점 ±5초 클립 ffmpeg 추출
[T+10초 후] 클립을 S3 PutObject (5MB ~ 50MB)
[T+11초 후] S3 → Lambda 트리거 → DB 의 alert 레코드에 video_url 추가
```

이 흐름이 1초 안에 (모니터 화면까지) 완료돼야 가치 있음. SMS/이메일은 1-5초 OK.

---

## 6. 비용 추정

### 6.1. MVP 단계 (지금 ~ Phase 5)

| 항목 | 사양 | 월 비용 (USD) |
|---|---|---|
| EC2 t3.small (backend + frontend) | 2 vCPU, 2GB | $15 |
| EC2 t3.micro (Jenkins) | 1 vCPU, 1GB | $7 |
| RDS db.t3.micro PostgreSQL | 1 vCPU, 1GB | $15 |
| S3 (50GB) | Standard | $1.5 |
| 데이터 전송 (10GB/월) | | $1 |
| Route 53 | 1 zone | $0.5 |
| 합계 | | **~$40/월** |

> Free tier 활용 시 첫 12개월 거의 0원. AWS 가입하고 12개월 마음껏.

### 6.2. 운영 단계 (Phase 6-8, 카메라 1-3대)

| 항목 | 사양 | 월 비용 (USD) |
|---|---|---|
| EC2 t3.medium (backend, scale-up) | 2 vCPU, 4GB | $30 |
| EC2 t3.medium (Jenkins) | | $30 |
| RDS db.t3.small | 2 vCPU, 2GB | $30 |
| ElastiCache cache.t3.micro Redis | | $13 |
| S3 (500GB, 클립 누적) | | $12 |
| ALB | | $20 |
| CloudFront (50GB egress) | | $5 |
| 데이터 전송 (50GB) | | $5 |
| CloudWatch (커스텀 메트릭) | | $5 |
| Secrets Manager (5 secrets) | | $2 |
| 합계 | | **~$150/월** |

> on-prem inference PC 는 별도 (자가 구입 또는 공장 PC 활용).

### 6.3. 확장 단계 (Phase 9+, 카메라 10대, 사용자 50명)

| 항목 | 사양 | 월 비용 (USD) |
|---|---|---|
| EC2 t3.large × 2 (backend HA) | 2 vCPU, 8GB × 2 | $120 |
| RDS db.t3.medium + replica | | $120 |
| ElastiCache | | $30 |
| S3 (5TB) | + lifecycle 관리 | $80 |
| ALB | | $20 |
| CloudFront (500GB) | | $40 |
| 데이터 전송 (500GB) | | $45 |
| CloudWatch (다양한 메트릭/로그) | | $30 |
| 백업 (S3 cross-region) | | $20 |
| SNS / SQS / Lambda | | $10 |
| 합계 | | **~$500-700/월** |

> 카메라 10대 = on-prem GPU PC 10대 (양산 시 공장 인프라 자체 부담).

### 6.4. 비용 절감 패턴

- **Spot Instance**: dev/test 용은 70% 할인. 갑자기 종료될 수 있음.
- **Reserved Instance**: 1년 commit 시 30-50% 할인. prod 안정 시점.
- **S3 Lifecycle**: 30일+ 안 쓰는 영상은 IA → Glacier 자동 이동. 비용 1/10.
- **Auto Scaling**: 야간/주말 트래픽 적을 때 인스턴스 줄이기.
- **CloudFront**: S3 직접 접근보다 캐시 hit 시 훨씬 저렴.
- **NAT Gateway 비싸요**: $32/월 + 트래픽. 가능하면 VPC Endpoint (S3/RDS 등) 로 대체.

---

## 7. 확장성 패턴 — 카메라 N 대 / 사용자 N 명 시 어떻게

### 7.1. 카메라 N 대 (inference scale)

```
공장 1: inference PC ─┐
공장 2: inference PC ─┼─→ AWS backend (단일)
공장 3: inference PC ─┘
```

각 공장은 독립 inference PC. backend 만 클라우드. backend 부하는 카메라 수 × 1초당 메시지 (낮음, 텍스트 작음). t3.small 로 카메라 100대까지 가능.

**단**: 영상 클립 업로드는 카메라 수 × 사고 빈도 × 클립 크기. S3 비용 / 트래픽 비용 비례 증가.

### 7.2. 사용자 N 명 (frontend / WebSocket scale)

WebSocket fan-out 이 핵심. backend 1대가 1만 동시 접속 가능 (asyncio).
- 1만 초과 → backend N 대 + Redis Pub/Sub 으로 inter-process broadcast.
- ALB sticky session OR consistent hashing.

REST API: ALB + backend N 대 stateless 면 무한 확장.

### 7.3. 데이터 N TB (저장)

S3 는 처음부터 무제한. lifecycle 만 잘 설정.

DB 가 커지면:
- read replica (RDS read replica): 읽기 부하 분산.
- partitioning: alert 테이블을 월별 / 공장별 분할.
- archival: 1년 지난 데이터 S3 로 export → DB 슬림.

### 7.4. 복잡한 분석 (data warehouse)

운영 데이터 × 1년 분석 = OLTP (RDS) 부담. 별도 OLAP DB:
- **Athena** (S3 query): 소규모 / 가끔. 거의 무료.
- **Redshift** (data warehouse): 대규모 / 정기. 비쌈.
- **Snowflake** (3rd party): 가장 사용성 좋음. 비쌈.

→ Phase 9 후 검토. 그 전엔 Athena 시도.

### 7.5. 분산 컴퓨팅 / 분산 저장소

- **분산 inference**: 카메라마다 독립 GPU PC. 서로 통신 X (별도 sharded 작업).
- **분산 DB**: RDS Aurora (multi-AZ, multi-master) — DB 한 대로 안 될 만큼 커지면.
- **분산 메시지**: Kafka cluster — 메시지 처리량이 일 N억 건 넘어가면.
- **분산 파일**: 거의 항상 S3 로 충분. EFS (NFS) 는 특수 케이스.

→ 우리 프로젝트 규모에선 **단일 인스턴스 + replica + S3** 가 충분. 분산은 Phase 9+ 일부만 도입 (포트폴리오용).

### 7.6. 백업 / DR (재해 복구)

- **DB 백업**: RDS automated 7일 + 매일 snapshot. point-in-time recovery 가능.
- **S3 cross-region replication**: 영상/모델은 다른 region (예: Tokyo) 에도 복제.
- **RTO (Recovery Time Objective)** 시뮬레이션:
  - DB 다운 → 1시간 안에 snapshot 으로 복원 가능
  - region 전체 다운 → 다른 region 에서 backup 으로 새 환경 구축 (4-8시간)
- **백업 서버 별도?**: AWS multi-AZ (단일 region 내 다중 AZ) 가 자동 → 별도 백업 서버 불필요.

---

## 8. 보안 / 운영 진입 전 체크리스트

### 8.1. 시크릿 / 비번 관리

- [ ] DB 비번: AWS Secrets Manager
- [ ] JWT secret: Secrets Manager (rotation 가능)
- [ ] AWS API 키 코드에 하드코딩 ❌ → IAM Role 사용
- [ ] .env 파일 절대 commit X (.gitignore 확인)
- [ ] git-crypt 또는 sealed-secrets 도입 검토 (Phase 9)

### 8.2. 네트워크 격리

- [ ] backend / RDS 는 private subnet
- [ ] RDS 는 backend Security Group 만 인바운드 허용
- [ ] SSH 직접 접근 금지 → AWS Session Manager (Bastion 불필요)
- [ ] 모든 외부 통신 HTTPS (HTTP 리다이렉트)
- [ ] VPC Flow Logs 켜서 트래픽 감시 (Phase 9)

### 8.3. 인증 / 인가

- [ ] frontend / mobile 사용자 인증: JWT or session
- [ ] MFA (관리자 계정)
- [ ] OAuth2 (Google / kakao 로그인) — 쉬움
- [ ] 권한 분리: viewer / operator / admin

### 8.4. 데이터 보호

- [ ] S3 버킷 public 금지 (default block public access)
- [ ] RDS encryption at rest (생성 시 옵션)
- [ ] CloudFront → S3 OAC (Origin Access Control)
- [ ] 영상 데이터 GDPR / 개인정보 — 사람 얼굴 비식별화 검토

### 8.5. 모니터링 / 감지

- [ ] CloudTrail (모든 AWS API 호출 로그)
- [ ] CloudWatch Alarm: CPU 90% / 에러율 1% / DB 연결 실패
- [ ] AWS Config: 설정 변경 추적
- [ ] GuardDuty: 위협 감지 (Phase 9)

---

## 9. MLOps 기본 — Phase 9 진입 전

### 9.1. 모델 versioning

- 모델 가중치 파일 (yolov8m.pt 같은) 을 S3 versioned bucket 에 저장.
- 코드는 어떤 버전을 쓰는지 명시 (env 변수 / 설정 파일).
- 새 버전 출시 → A/B 테스트 → 승격.

### 9.2. A/B 테스트

- inference 컨테이너 2개 (모델 v1 / v2) → 트래픽 90/10 분배.
- 메트릭 비교 (정확도, latency, false positive 률).
- 좋으면 100% 전환, 아니면 롤백.

### 9.3. Drift detection

- 입력 분포 변화 감지 (예: 갑자기 카메라 화질 변경).
- 출력 분포 변화 감지 (예: alert 빈도 폭증/급감).
- → 모델 재학습 트리거 또는 운영자 알림.

### 9.4. 학습 파이프라인

- 새 사고 영상 누적 → 매주 수동 검증 → 학습 데이터셋 추가.
- SageMaker Pipeline 또는 GitHub Actions + EC2 GPU 로 학습 자동화.
- 새 모델 메트릭 자동 비교 후 배포 결정.

### 9.5. 우리 단계의 MLOps 1회 체험

Phase 9 에 SageMaker 의 Training Job 또는 Endpoint 를 1회 써보고, 비용 감당 안 되면 자체 구축으로 회귀. 포트폴리오에 "AWS MLOps 1회 체험" 카드 가능.

---

## 10. 단계별 도입 Plan (현재 → 운영)

### 현재 (~Phase 2 완료)

✅ Docker compose 다중 컨테이너 셋업
✅ inference RTSP 루프 + MJPEG 스트림
✅ backend WebSocket 더미 broadcast
✅ frontend React 스캐폴드 + 박스 오버레이

### Phase 3: inference 실제 모델 통합

- YOLO weights 다운로드 (yolov8s/m, COCO pretrained)
- ultralytics 로 frame 단위 추론
- DeepSORT tracker 초기화 + tracking 루프
- 위험도 계산 (TTC, 거리, 진행방향)
- inference → backend WebSocket push (현재 backend 자체 더미 → 진짜 받음)

### Phase 4: 프론트엔드 알림 UI 완성

- AlertBanner / AlertList 추가
- predicted_point 마커 / predicted_path 점선 렌더링
- 사운드 / dismiss / dedup

### Phase 5: CI/CD (CI/CD 담당자, 진행 중)

- Jenkins 서버 셋업 (EC2 t3.medium)
- Jenkinsfile pipeline 검증
- ECR + 자동 deploy

### Phase 6: DB + S3 + 영상 저장

- SQLAlchemy + Alembic 도입
- backend `_videos` dict → PG 마이그레이션
- 사고 영상 클립 ffmpeg 추출 → S3 업로드
- alert 영구 저장 + 조회 API (`/api/alerts/recent`)

### Phase 7: 모니터링

- Prometheus + Grafana 셋업 (자체 EC2)
- backend / inference 메트릭 export (FastAPI prometheus middleware)
- 로그 수집 (Loki)
- Alertmanager + Slack webhook (운영자 호출)

### Phase 8: 다중 카메라 + 모션 트리거 + 엣지 분리

- env 기반 RTSP_URL 리스트 (다중 카메라)
- 모션 트리거 (background subtraction) — YOLO skip 조건
- on-prem 시뮬레이션 머신 1대 추가 (별도 노트북 또는 g5 24h 잠깐 빌리기)
- inference ↔ backend 통신을 SQS / Redis Streams 로 (back-pressure)

### Phase 9: AWS 배포 + MLOps + 보안

- Terraform IaC 시작 (VPC + EC2 + RDS + ALB + CloudFront)
- 도메인 등록 + ACM 인증서
- Secrets Manager 마이그레이션
- SageMaker Training Job 1회 체험
- WAF + CloudTrail + GuardDuty

### Phase 10+: 확장 / 분산

- 카메라 10대 시뮬레이션 (대용량 alert)
- backend HA (ALB + 다중 EC2)
- RDS read replica
- Athena 로 분석 쿼리 1회 시도
- Kafka 도입 검토 (필요 없으면 SQS 유지)

---

## 11. 다음 즉시 할 일 — 프로젝트 속도 올리는 첫 한 걸음

### 11.1. 단기 (이번 주 ~ 다음 주)

가장 "전체 시스템 골격이 살아있다" 를 만드는 작업 우선:

1. **HANDOFF.md 갱신** (오늘) — 본 문서 + 이번 세션 작업 반영
2. **inference → backend 통합 skeleton** (`feat/inference-backend-bridge`) —
   inference 의 RTSP 루프가 만든 detection 을 backend 로 push.
   현재 backend 가 자체 더미 broadcast 하는 걸 inference 메시지 forwarding 으로 교체.
   진짜 YOLO 통합 전이라도 inference 의 random risk 같은 dummy 가 backend 로 흘러야 architecture 완성.
3. **frontend 알림 UI 간소화** (`feat/realtime-alerts-skeleton`) —
   AlertBanner + AlertList 최소만. dismiss / 사운드 등 보강은 다음.
4. **DB skeleton** (`feat/db-skeleton`) — SQLAlchemy + Alembic + 한 테이블 (CollisionEvent).
   backend 는 메모리 dict 와 DB 둘 다 쓰면서 점진 마이그레이션.

### 11.2. 중기 (이번 달)

5. **AWS 작은 EC2 1대로 배포 시도** — 노트북 외에 클라우드 어디든 돌아가는 거 확인.
6. **모니터링 1차 구축** — Prometheus + Grafana docker-compose 추가.
7. **다중 카메라 env 기반 설정** — 단일 RTSP_URL → 리스트.
8. **on-prem 시뮬레이션 명확화** — 노트북에서 inference 띄우고 클라우드 backend 와 통신 검증. latency 측정.

### 11.3. 장기 (전 단계)

9. **포트폴리오용 분산 / 백업 체험** — 1번이라도 다중 인스턴스 / 다중 region 시도.
10. **MLOps 1회 체험** — SageMaker Endpoint 1번 만들고 그만둬도 OK. 이력서에 1줄.

### 11.4. 가장 중요한 한 가지

> **#2 (inference → backend bridge) 가 가장 임팩트 큼**.
> 이 PR 만 끝나도 "전체 파이프라인 한 번 흘러본" 시스템이 됨.
> 그 후엔 어느 단계든 부분 개선 가능. 지금은 backend 가 자체 더미라 "진짜" 가 없는 가짜 데모 상태.

---

## 12. 학습 / 참고 자료

### 12.1. AWS

- [AWS 공식 학습 (무료)](https://aws.amazon.com/training/awsacademy/)
- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html) — 운영 / 보안 / 비용 / 성능 / 안정성 5축 가이드
- 책: "AWS 공인 솔루션스 아키텍트" — 한국어 자료 풍부

### 12.2. 인프라 일반

- "구글 SRE 워크북" — 실전 운영 룰
- "DDIA (Designing Data-Intensive Applications)" — 분산 시스템 깊이 이해
- 한글: "데이터 중심 애플리케이션 설계"

### 12.3. 구체 기술

- Docker / Compose: 공식 docs + Play with Docker
- Terraform: Hashicorp Learn (무료 인터랙티브)
- Prometheus / Grafana: 공식 docs + grafana.com 의 dashboards (남이 만든 것 재사용)
- Kafka 비싸 보이면 NATS / Redis Streams 먼저
- Kubernetes 입문: k3s (single-binary) → KIND (로컬) → 본 EKS

### 12.4. 우리 프로젝트 관련 docs

- [docs/learning/14-why-postgresql.md](../learning/14-why-postgresql.md) — PG 선택 배경
- [docs/learning/17-docker-port-mapping.md](../learning/17-docker-port-mapping.md) — 포트 매핑 개념
- [docs/learning/11-tradeoff-decisions.md](../learning/11-tradeoff-decisions.md) — 다른 인프라 선택 비교
- [docs/proposals/01-edge-load-reduction.md](01-edge-load-reduction.md) — 추론 부하 절감 설계
- [docs/proposals/02-cicd-setup.md](02-cicd-setup.md) — CI/CD 원래 plan
- [docs/proposals/03-jenkins-migration.md](03-jenkins-migration.md) — Jenkins 이관
- [docs/proposals/04-jenkins-infra.md](04-jenkins-infra.md) — Jenkins 서버 셋업
- [HANDOFF.md](../../HANDOFF.md) — 다음 세션 재개용 (gitignored)

---

## 13. 자주 헷갈리는 질문 모음

### "메시지큐 / 카프카 꼭 써야 하나?"

지금 단계 (Phase 6 까지) 는 **굳이 안 써도 됨**. backend 가 inference 결과 받아서 바로 broadcast 하면 충분.
- Phase 7 (모니터링): 운영 alert 라우팅에 SNS 정도 도입.
- Phase 8 (다중 카메라): inference 가 N대 → backend 1대 시 큐 도입 검토 (SQS 또는 Redis Streams).
- Kafka: 일 N억 메시지 / 다양한 consumer 가 필요해질 때만. 우리 단계에선 오버킬.

### "DB 꼭 PG 인가? Redis 같이 쓰나?"

PG = 메인 DB (영구 저장 + 관계 + 트랜잭션). 자세한 배경은 [14-why-postgresql.md](../learning/14-why-postgresql.md).
Redis = 보조 (캐시 / 세션 / 짧은 큐). DB 대체 X. Phase 8+ 검토.

### "S3 vs 로컬 디스크?"

영상 / 모델 가중치 / 백업 = S3. 거의 항상 정답.
DB 데이터 = RDS (RDS 안에 EBS).
임시 처리 데이터 (영상 클립 추출 중) = 로컬 ephemeral.

### "Lambda 가 좋다는데 왜 backend 를 EC2 로?"

backend 는 **WebSocket** 을 유지해야 하는데 Lambda 는 단발성 요청만 처리.
- 단발성 (S3 트리거, 정기 cron, 알림 발송): Lambda
- long-lived (WebSocket, RTSP 수신): EC2 / ECS / EKS

### "k8s / EKS 꼭 필요?"

Phase 8 미만은 docker-compose 충분. 다중 호스트 + 다중 컨테이너 자동 관리 필요해질 때 k3s (작은) → EKS (본).

### "처음부터 마이크로서비스로 짤까?"

❌. **모놀리식 → 작은 분리** 순서. 처음부터 마이크로서비스면 통신 / 배포 복잡도 폭발.
우리는 이미 inference / backend / frontend 3개로 자연스럽게 분리됨. 그 이상 쪼개지 말 것 (yet).

---

**이 doc 의 다음 업데이트 시점**: Phase 6 (DB 도입) 완료 후. 실제 운영하며 발견한 새 통찰 추가.
