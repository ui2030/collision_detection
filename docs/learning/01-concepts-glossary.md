# 개념 용어집

## 1. Latency 의 정확한 의미

**Latency = 카메라 프레임 캡쳐 → 사용자 화면에 위험 표시까지 전체 시간**.

### 구성 요소

```
[Latency 분해 — 끝에서 끝까지]

물체 움직임 발생
   │
   ▼
카메라 캡쳐 + RTSP 인코딩       ~50~150 ms (카메라 자체 buffer)
   │
   ▼
네트워크 전송 (LAN)             ~5~10 ms
   │
   ▼
RTSP 디코딩 (frame → numpy)     ~5 ms
   │
   ▼
YOLO 추론                       ~10~60 ms (모델 크기에 따라)
   │
   ▼
DeepSORT tracking               ~5~10 ms
   │
   ▼
충돌 판정 로직                   ~1 ms
   │
   ▼
Backend 처리 + WebSocket emit    ~5~10 ms
   │
   ▼
네트워크 (backend → browser)     ~5~50 ms
   │
   ▼
브라우저 렌더링                   ~16~33 ms (60fps)
   │
   ▼
사용자 눈에 표시
```

**합계 (best case)**: ~100 ms
**합계 (typical)**: ~300~500 ms
**합계 (worst case)**: ~1~2 초 (네트워크 jitter, 큐 적체 등)

### 우리 latency 목표 결정

대시보드까지 걸리는 시간 = 충돌이 일어나는 데 걸리는 시간보다 짧아야 함.

지게차 5 m/s 기준:
- 1 초 = 5 m
- 0.5 초 = 2.5 m
- 0.3 초 = 1.5 m

작업자 안전 거리 (3 m) 안에서 멈출 수 있으려면 **0.5 초 이내** 권장.
실제로는 사람 반응 시간 (0.3~0.5초) 까지 더해야 하므로 **시스템 자체는 0.3~0.5초 이내** 가 이상적.

→ "Latency 3초" 는 너무 느림. **0.5초 이내** 로 목표 갱신 권장.

---

## 2. 네트워크 토폴로지

**Topology = 디바이스들이 어떻게 연결되어 있는가**.

### 4가지 기본 형태

| 형태 | 그림 | 특징 |
|---|---|---|
| **Star (성형)** | 중앙 스위치 ← 모든 디바이스 | 가장 흔함, 관리 쉬움, 중앙 장애 시 전체 다운 |
| **Mesh (망형)** | 디바이스들이 서로 직접 연결 | 매우 신뢰도 높음, 비용 ↑ |
| **Tree (계층)** | 트리 구조 (코어→분배→접근) | 대규모 네트워크 표준 |
| **Bus (버스)** | 한 줄에 다 연결 | 옛날 방식, 거의 안 씀 |

### 공장 CCTV 의 일반 토폴로지

```
[일반적인 공장 카메라 네트워크 — Tree + Star 혼합]

   [인터넷]
      │
   [방화벽 / 라우터]
      │
   [코어 스위치]
      │
   ┌──┴──────────┬────────────┐
   │             │            │
[엣지 GPU PC]  [현장 NAS]   [관제실]
                              │
                          [분배 스위치]
                              │
   ┌──────────┬───────────────┼────────────┐
[Cam 1]    [Cam 2]         [Cam 3]      [Cam N]
```

### 우리 프로젝트에서 신경써야 하는 것

- **카메라 ↔ 엣지 PC**: 같은 LAN 안에 있는지 (RTSP 가 LAN 안에서 도는 게 정상)
- **엣지 PC ↔ 인터넷**: S3 백업, 모델 다운로드 시 필요
- **카메라 IP 할당**: DHCP / 고정 IP — 운영 시 고정이 안정적
- **VLAN 분리**: 카메라 망 ↔ 사무 망 분리하는 게 보안 표준

---

## 3. 충돌 판정 알고리즘 — 무엇을 결정해야 하나

**3가지 기본 방식 + 혼합**:

### ① 거리 임계 (Distance threshold)
- 두 객체 bbox 중심 (또는 발 위치) 간 거리 < N m 이면 위험
- 가장 단순. 1줄 짜리 코드.
- 단점: 속도 무시. 정지한 두 객체도 위험으로 판정.

```python
def is_dangerous(obj_a, obj_b, threshold_m=2.0):
    distance = euclidean(obj_a.center, obj_b.center)
    return distance < threshold_m
```

### ② TTC (Time-To-Collision) — **권장**
- 현재 속도/방향 기준으로 충돌까지 남은 시간 계산
- TTC < N 초 이면 위험
- 산업안전 표준 알고리즘 중 하나.

```python
def ttc(obj_a, obj_b):
    relative_pos = obj_b.center - obj_a.center
    relative_vel = obj_b.velocity - obj_a.velocity
    if relative_vel.dot(relative_pos) > 0:
        return float('inf')  # 멀어지는 중
    # 단순화: 두 점이 서로 다가오는 속도로 거리 / 속도
    closing_speed = -relative_vel.dot(relative_pos.normalized())
    distance = relative_pos.norm()
    return distance / closing_speed if closing_speed > 0 else float('inf')

def is_dangerous_ttc(obj_a, obj_b, ttc_threshold_s=2.0):
    return ttc(obj_a, obj_b) < ttc_threshold_s
```

### ③ IoU (Intersection over Union)
- 두 bbox 가 얼마나 겹치는지
- 이미 충돌한 후라 사후 감지 (예방 X)
- TTC + 거리 보조용

### ④ 혼합 (현업 표준)
```python
def risk_score(obj_a, obj_b):
    d = distance(obj_a, obj_b)
    t = ttc(obj_a, obj_b)

    score = 0
    if d < 5: score += 30
    if d < 2: score += 30
    if t < 5: score += 20
    if t < 2: score += 20
    return min(score, 100)
```

→ **우리 프로젝트 권장: 거리 + TTC 혼합** (위 score 식 같은 형태).
이미지 픽셀 좌표 → 실제 m 변환 (homography) 가 사전 작업 필요.

### 결정해야 할 것

- 거리 임계값 (예: 2 m, 3 m)
- TTC 임계값 (예: 2 초, 3 초)
- 위험 등급 분류 기준 (정상/주의/위험/긴급 = 0~25/26~50/51~75/76~100)
- pixel → meter 변환 방법 (homography 또는 카메라 calibration)

---

## 4. DeepSORT 와 객체 추적

YOLO = 한 프레임에서 객체 찾기 (detection)
DeepSORT = 여러 프레임에서 같은 객체에 동일 ID 부여 (tracking)

### 작동 원리 (단순화)

1. YOLO 가 매 프레임 detection (bbox 리스트) 출력
2. DeepSORT 가 각 detection 의 **외형 특징** (deep feature) 추출
3. 이전 프레임의 track 들과 **외형 + 위치** 매칭
4. 매칭되면 같은 ID, 안 되면 새 ID 부여
5. 일정 프레임 동안 안 보이면 ID 삭제

### 우리 케이스에 왜 중요

충돌 판정에는 **속도와 방향** 필요. 단일 프레임 detection 으론 불가능.
같은 객체가 여러 프레임에 걸쳐 추적되어야 속도 계산 가능.

### DeepSORT 의 한계

- 객체가 가려졌다가 다시 나타나면 새 ID 부여 (ID switching)
- 비슷한 옷 입은 두 작업자가 가까이 지나가면 ID swap
- → 충돌 판정에 영향. 보완책: 더 강한 tracker (ByteTrack, BoT-SORT) 사용 검토

---

## 5. 모델 학습 전략 — 3가지

| 전략 | 의미 | 데이터 필요량 | 시간 | 정확도 | 우리 권장 |
|---|---|---|---|---|---|
| **Pretrained only** | 학습된 모델 그대로 사용 | 0장 | 0 | 낮음~중 | ✅ MVP 시작점 |
| **Fine-tune** | Pretrained → 우리 데이터 추가 학습 | 수백~수천 장 | 1~24h | 중~높음 | ✅ Phase 4+ |
| **From scratch** | 처음부터 학습 | 수만~수십만 장 | 며칠~몇 주 | 높음 (데이터 많을 때만) | ❌ |

### 우리 권장 흐름
1. MVP: pretrained YOLOv8s (COCO 학습) — `person`, `truck` 클래스 사용
2. 정확도 부족 시: fine-tune
   - 지게차 영상 수백 장 라벨링 (지게차 = forklift 클래스 추가)
   - YOLOv8s 위에 `epochs=50~100` 추가 학습
3. 정확도 추적 → 떨어지면 자동 재학습 트리거 (이게 "MLOps")

---

## 6. 산업안전 CCTV AI — 도입 현실

### 어느 규모 회사부터 의미 있나

| 회사 규모 | 직원 | 도입 효율 |
|---|---|---|
| 소상공인 / 1인 사업장 | <10 | ❌ 비용 대비 효과 X |
| 소기업 | 10~100 | ❌ 사고 1건 손실 < 도입 비용 |
| **중소기업** | **100~500** | ✅ **sweet spot 시작** |
| **중견기업** | **500~5000** | ✅ **가장 적극 도입** |
| 대기업 | 5000+ | 🟡 자체 솔루션 보유 (LG/삼성 등) |

**산업안전 AI 도입이 합리적인 곳**:
- 직원 200~2000명
- 지게차 5대+, 작업자 50명+
- **사고 이력이 있는 곳** (보험료/규제 압박)
- 산업재해보상보험 가입자 (대부분의 기업)

### 카메라 수 — "사고 다발 구간 10대" 가 합리적인가

**합리적이다**. 현업도 정확히 이런 식으로 시작:
- 모든 곳에 다 설치 X (비용 + 데이터 폭발)
- **사고 발생 통계 / 위험 평가 (RA) 결과로 hot spot 식별**
- 5~20 대로 시작 → 효과 검증 → 확대

실제 산업안전 AI 솔루션 도입 시 케이스:
- A 자동차 부품 공장: 5 hot spot × 2 카메라 = **10 대 시작** ← 우리 시나리오
- B 물류센터: 출고장 / 입고장 / 통로 = **8 대 시작**
- C 제조업: 라인 옆 작업자 통로 = **15 대 시작**

→ **10대 시작은 현실 그대로**. naive 한 게 아니라 합리적.

### 한국 시장 주요 솔루션 회사

- **알체라**: 안면/행동 인식
- **Wobble**: 건설 안전
- **이앤씨테크**: 산업 안전
- **수아랩** (Cognex 인수): 비전 검사 → 안전 확장
- **Vision-Lab**: 통합 안전 모니터링

각 회사 카메라 도입 단가: 보통 1~3 백만원/대 (카메라 + AI 라이센스 + 셋업).
10 대 = 1~3 천만원 시장. 중소기업이 감당 가능한 범위.

---

## 7. 포트폴리오용 인프라 스택 — Docker 너머

2025년 기준 **인프라 / DevOps / DE 포지션 포트폴리오** 에 박혀 있어야 어필되는 키워드:

### 필수 (Tier 1)
- ✅ **Docker / docker compose** — 이미 진행 중
- ✅ **Git / GitHub** — 이미 진행 중
- ✅ **Linux 기본 운영** — 이미 진행 중
- ✅ **CI/CD pipeline** — Jenkins (형 선택) 또는 GitHub Actions

### 강력 추천 (Tier 2)
- 🎯 **Kubernetes** — k3s (lightweight) 로 시작
- 🎯 **모니터링** — Prometheus + Grafana
- 🎯 **로그 집중화** — Loki 또는 ELK
- 🎯 **클라우드 실제 배포** — AWS EC2/S3/IAM 최소

### 차별화 (Tier 3)
- 🌟 **IaC** — Terraform / OpenTofu
- 🌟 **Service Mesh** — Istio / Linkerd (overkill 가능)
- 🌟 **Event-driven** — Kafka / NATS
- 🌟 **Distributed Tracing** — Jaeger / Tempo

### 우리 프로젝트에 박을 만한 조합

```
collision_detection/
├── Phase 4 추가:
│   ├── k3s (k8s lightweight)
│   ├── helm chart (배포 패키지)
│   ├── Jenkins (CI/CD)
│   ├── Prometheus + Grafana (모니터링)
│   ├── Loki (로그)
│   └── Terraform (AWS S3 + IAM)
│
└── Phase 5 추가:
    ├── ArgoCD (GitOps)
    └── 실제 AWS 배포 (한 컴포넌트라도)
```

이력서에 박을 키워드 9~10 개 확보됨.

---

## 8. "기능별 다른 컴퓨터" — Microservice + Multi-host

### 형의 아이디어

> "CI/CD, 서비스 (대시보드) + 추론 등등 기능별로 다른 컴퓨터로 다른 스펙 필요하다면 여러 개로 찢어서 사용할 예정"

이건 정확히 **"micro-service multi-host deployment"** 패턴. 권장 분리:

| 머신 | 스펙 | 역할 |
|---|---|---|
| **Edge GPU PC** | RTX 3060/T4, 16GB RAM | 영상 추론 (ingest + inference + tracker) |
| **Backend / DB 서버** | CPU 강함, RAM 16~32GB | FastAPI backend + PostgreSQL + Redis |
| **Frontend / Reverse proxy** | 가벼운 VM | nginx + frontend 정적 |
| **Jenkins / CI 서버** | 4 core, 8GB RAM | 빌드 + 테스트 + 배포 |
| **모니터링 서버** | 작은 VM | Prometheus + Grafana + Loki |

### 통신 방식
- 모두 같은 LAN (또는 VPN) 안
- HTTP REST + WebSocket
- 또는 message queue (Redis/RabbitMQ)

### 장점
- 단일 장애점 (SPOF) 분산
- 스펙 별 최적화 (GPU 는 추론에만, 다른 건 CPU OK)
- **k8s 학습용 토양** — 여러 노드를 묶는 게 k8s 의 본질

### 단점
- 셋업 복잡 ↑
- 머신 N대 = 운영 비용 N배
- 네트워크 설정 (방화벽, DNS) 추가

→ **Phase 5 시점에 의미 있음**. MVP 는 단일 머신 docker compose 가 정답.

---

## 9. DB 저장 — 사고 ±5초 영상 외 추가로

형 계획: 사고 ±5초 영상 클립.
**그 외 저장 권장**:

### 필수
- **이벤트 메타데이터**: `events` 테이블
  - timestamp, camera_id, track_ids, bbox_list, risk_score, alert_level, model_version, clip_path
- **카메라 메타**: `cameras` 테이블
  - camera_id, name, location, rtsp_url, status, installed_at
- **시간대별 통계** (대시보드 차트용): pre-aggregated views
  - 시간/일/월별 위험 건수, 평균 risk score, 카메라별 카운트

### 운영 단계 추가
- **사용자 / 권한**: `users`, `roles`
- **알림 이력**: `alerts` (누가 언제 어떤 알람 받았는지)
- **모델 버전**: `model_versions` (어떤 모델로 추론한 결과인지)
- **시스템 로그**: errors, warnings (또는 Loki 로 분리)

### 라벨링 / 학습 데이터셋
- **피드백 라벨**: `feedback` (오탐/미탐 사용자 보고)
- **학습 큐**: 라벨링 대기 클립 목록

→ SQL 스키마 전체 (cameras / events / model_versions / 인덱스 / 백업 정책):
**[08-storage-architecture.md §3A](08-storage-architecture.md)** 참고.

---

## 10. 자주 헷갈리는 용어 모음

| 용어 | 의미 |
|---|---|
| **Latency** | 입력→출력 지연 시간 |
| **Throughput** | 단위 시간당 처리량 (fps, req/s) |
| **Jitter** | latency 의 변동폭 |
| **Backpressure** | 처리량 < 입력량 시 대처 메커니즘 |
| **SPOF** | Single Point of Failure (단일 장애점) |
| **SLA** | Service Level Agreement (가용성 약속, 99.9% 등) |
| **TPS** | Transactions Per Second |
| **RPS** | Requests Per Second |
| **RTT** | Round Trip Time (왕복 시간) |
| **MTTR** | Mean Time To Recovery (평균 복구 시간) |
| **MTBF** | Mean Time Between Failures (평균 무장애 시간) |
| **OTA** | Over The Air (무선 업데이트) |
| **drift** | 시간 흐름에 따른 데이터 분포 변화 |
| **canary** | 일부 트래픽만 새 버전으로 보내 검증 |
| **blue-green** | 두 환경 운영하면서 한 번에 전환 |
| **GitOps** | git 이 진실의 근원, 자동 배포 |
| **IaC** | Infrastructure as Code |
| **observability** | 메트릭+로그+트레이스 합쳐 시스템 가시성 |
