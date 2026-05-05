# MLOps — Ops 6 영역 상세

> MLOps = ML + DevOps. 모델/데이터 측면이 ML, **인프라/운영 측면이 Ops**.
> 인프라/DE 포지션 노린다면 Ops 6 영역 다 익혀야 함.

---

## ① 모델 배포 자동화 (CI/CD for ML)

### 무엇
학습 끝난 모델 → 자동으로 추론 서버에 배포되는 파이프라인.

### 왜 필요
- 수동 배포 = 사람 실수, 시간 소요, 일관성 X
- 새 모델 학습 → 수일~수주 내 배포 가능해야 비즈니스 가치
- 롤백 빠르게 해야 함

### 흐름 예시 (우리 프로젝트 기준)

```
1. 새 데이터 (오탐 클립) S3 누적
2. 일/주 단위 cron 또는 임계 도달 시 학습 트리거
3. Jenkins / GitHub Actions 가 학습 job 시작
   - 컨테이너 이미지: 학습 환경
   - 데이터: S3 에서 가져옴
   - GPU: 클라우드 spot 또는 온프레
4. 학습 끝나면 평가 메트릭 자동 계산
5. 메트릭 통과하면 → 모델 weights 를 S3 model registry 에 push
6. Jenkins 가 Edge GPU 의 inference 컨테이너에 새 모델 deploy
   - kubectl set image / docker compose pull + up
   - 또는 모델 파일 hot-swap (서비스 재시작 X)
7. 배포 후 일정 시간 모니터링 → 정상이면 완료, 이상이면 자동 롤백
```

### 도구

| 도구 | 역할 | 학습 가치 |
|---|---|---|
| GitHub Actions | 빌드/테스트/배포 워크플로 | ✅ 표준 |
| Jenkins | 동일, 대기업 표준 | ✅ (형 선택) |
| ArgoCD | GitOps (k8s 에 git 상태 자동 동기화) | 🌟 차별화 |
| Tekton | k8s 네이티브 CI/CD | 🟡 niche |
| AWS CodePipeline | AWS-native | ❌ 안 추천 |

### 우리 프로젝트 적용
- Phase 4: Jenkins 셋업 → 코드 push 시 자동 빌드/테스트/배포
- Phase 6: Jenkins → 학습 트리거 → 새 모델 배포 (정확도 저하 감지 시)

---

## ② 모델 버저닝

### 무엇
어떤 모델이 어떤 버전이고, 어떤 데이터로 학습됐는지 추적.

### 왜 필요
- "어제는 잘 됐는데 오늘 이상하다" → 어제 모델 어디 있나?
- 재현성 — 같은 데이터로 다시 학습하면 같은 결과 나와야
- 롤백 — 새 모델 문제 시 즉시 이전 버전 복원

### 무엇을 버저닝하나

| 항목 | 도구 |
|---|---|
| **모델 weights** | S3 + 태그, MLflow Model Registry |
| **학습 코드** | git (이미 함) |
| **학습 데이터** | DVC (data version control), S3 + 매니페스트 |
| **하이퍼파라미터** | MLflow Tracking, W&B, JSON 파일 git |
| **평가 메트릭** | 위 도구들에 같이 |

### 명명 규칙 예시

```
yolov8s-collision-v1.0.0-20251201-mAP50_0.78.engine
   └─모델  └─도메인     └─버전  └─날짜    └─메트릭
```

### S3 폴더 구조 예시

```
s3://collision-models/
├── yolov8s/
│   ├── v1.0.0/
│   │   ├── best.pt           PyTorch weights
│   │   ├── best.engine       TensorRT 변환
│   │   ├── metrics.json      mAP, precision, recall 등
│   │   ├── train_log.txt
│   │   └── dataset_hash.txt  학습 데이터 해시
│   ├── v1.0.1/
│   └── v1.1.0/
└── latest -> v1.1.0    심볼릭 링크
```

### MLflow Model Registry (선택)
- 모델 등록 + 단계 (Staging / Production / Archived) 관리
- API 로 "현재 production 모델" 조회 가능
- 우리 규모엔 S3 + git tag 로도 충분

### 우리 적용
- Phase 4 부터 S3 + 태그
- Phase 5+ 시 MLflow 검토

---

## ③ 모니터링 — 시스템 + 모델 두 가지

### A. 시스템 모니터링 (인프라 메트릭)

**무엇을 보나**:
- GPU 사용률, 메모리
- 추론 latency (p50, p95, p99)
- 추론 fps (실제 처리 처음량)
- 에러율 (RTSP 끊김, 추론 실패 등)
- 큐 적체 (frame queue 크기)
- 디스크 / 네트워크

**도구**:

| 도구 | 역할 |
|---|---|
| **Prometheus** | 메트릭 수집 + 저장 |
| **Grafana** | 시각화 |
| **Alertmanager** | 알람 (Slack, PagerDuty) |
| Loki | 로그 (Grafana 와 통합) |
| Node Exporter | OS 메트릭 |
| NVIDIA DCGM Exporter | GPU 메트릭 |

**우리 적용**:
- Phase 4: Prometheus + Grafana 셋업
- 대시보드 예시:
  - 카메라별 fps / latency
  - GPU 사용률
  - 1시간/24시간 위험 이벤트 카운트
  - 오류 카운트

### B. 모델 모니터링 (Drift Detection)

**무엇을 보나**:
- **Input drift**: 입력 데이터 분포 변화 (조명, 카메라 각도, 객체 종류)
- **Prediction drift**: 모델 출력 분포 변화 (예: 평소 50건 → 갑자기 0건 = detection 망가짐)
- **Concept drift**: 입력↔출력 관계 변화 (정확도 저하)

**탐지 방법**:
- 일별 detection count 추적 → 평균 대비 ±3σ 벗어나면 알람
- 클래스별 detection 비율 (사람/지게차) — 비율 급변 알람
- Confidence score 분포 (평균, 분산)
- 정기적인 라벨링 샘플로 정확도 측정

**도구**:

| 도구 | 비고 |
|---|---|
| Evidently AI | Python 라이브러리, drift report 생성 |
| AWS SageMaker Model Monitor | AWS 매니지드 |
| WhyLabs | 매니지드 SaaS |
| 자체 구현 | Prometheus 에 메트릭 push |

**우리 적용**:
- Phase 5+: 일별 detection count, confidence 분포 자동 추적
- 임계 벗어나면 Slack 알람 + 라벨링 큐에 샘플 추가

---

## ④ 데이터 파이프라인

### 무엇
데이터 수집 → 라벨링 → 검증 → 학습용 dataset 갱신 자동화.

### 흐름 (우리 케이스)

```
1. Inference 컨테이너가 위험 감지 시
   - 클립 (±5초 영상) → S3
   - 메타데이터 (timestamp, score, bbox 등) → DB
2. 일별 cron job (Airflow / cron / GitHub Actions)
   - 어제 클립 중 hard case (오탐/미탐) 추출
     - confidence 0.4~0.6 = 모델이 헷갈렸음
     - 사용자 피드백 "오탐" / "미탐" 표시된 클립
3. 라벨링 큐에 push (CVAT 또는 Label Studio)
4. 사람이 라벨링 (또는 active learning 자동)
5. 라벨 완료 → 학습 데이터셋에 합치기
6. 데이터 hash 갱신 → DVC commit
7. 임계 데이터 수 도달 → 학습 트리거
```

### 도구

| 도구 | 역할 | 우리 권장 |
|---|---|---|
| **Apache Airflow** | 워크플로 오케스트레이션 (표준) | ✅ 학습 가치 |
| Prefect | Airflow 차세대, Python-native | 🟡 |
| Dagster | 데이터 자산 중심 | 🟡 |
| **DVC** | 데이터 버저닝 (git for data) | ✅ |
| **CVAT** | 영상/이미지 라벨링 (오픈소스) | ✅ |
| Label Studio | 멀티모달 라벨링 | ✅ |
| Roboflow | SaaS, 학생 무료 | 🟡 |

### 우리 적용
- Phase 4: cron 으로 단순 시작 (일별 클립 추출)
- Phase 5: Airflow 도입 → 워크플로 시각화 (이력서 가치 ↑)
- Phase 6: CVAT 셀프 호스팅 + active learning

---

## ⑤ 롤백 / A/B 테스트 / Canary

### 무엇
- **롤백**: 새 모델 배포 후 문제 시 즉시 이전 버전 복원
- **A/B 테스트**: 두 모델 동시 운영, 일정 기간 후 우수한 것 선택
- **Canary**: 새 모델로 트래픽 일부만 보내서 검증 (예: 10%) → 안정적이면 점진 확대

### 왜 필요
- 새 모델이 항상 좋다는 보장 없음. 평가 데이터에선 좋아도 실데이터에선 안 좋을 수 있음.
- 안전 시스템 → 롤백 못 하면 사고

### 패턴

#### Blue-Green 배포
```
[Blue (v1, 100%)]  ← 모든 트래픽
[Green (v2, 0%)]   ← 준비

테스트 통과
              ↓
[Blue (v1, 0%)]
[Green (v2, 100%)]  ← 전환

문제 시 즉시 v1 복원 가능
```

#### Canary 배포
```
[v1 (90%)]  ← 트래픽 90%
[v2 (10%)]  ← 트래픽 10% (테스트)

15분 후 메트릭 OK
              ↓
[v1 (50%)]
[v2 (50%)]
              ↓
[v1 (10%)]
[v2 (90%)]
              ↓
[v2 (100%)]
```

### 우리 케이스에 어떻게 구현?

추론 컨테이너 2개 띄우고 backend 가 분기:
```python
# 단순 canary
import random

new_model_traffic_pct = 0.1  # 10%
async def infer(frame):
    if random.random() < new_model_traffic_pct:
        return await call_inference_v2(frame)
    return await call_inference_v1(frame)
```

15분간 v2 의 confidence/latency/error 모니터링 → 문제 없으면 비율 ↑

### 도구

| 도구 | 역할 |
|---|---|
| nginx upstream weighting | 단순 트래픽 분기 |
| Argo Rollouts | k8s native canary |
| Istio Service Mesh | 정교한 트래픽 라우팅 |
| Flagger | 자동 progressive delivery |

### 우리 적용
- Phase 5+: 모델 정확도 안정화 후 canary 도입
- 단순 nginx 가중치 분기로 시작 → Argo Rollouts 학습 가치

---

## ⑥ Infrastructure as Code (IaC)

### 무엇
인프라 셋업을 **코드로 작성**. 수동 클릭 X.
"버전 관리되는 인프라" — git 으로 인프라 변경 이력 추적.

### 왜 필요
- 클릭으로 셋업 → 재현 불가, 문서화 안 됨, 휴먼 에러
- 환경 분리 (dev/staging/prod) 시 동일 코드 재사용
- 인프라 리뷰 가능 (PR 로 변경 검토)

### 도구

| 도구 | 만든 곳 | 특징 |
|---|---|---|
| **Terraform** | HashiCorp | 멀티 클라우드 표준 (시장 1위) |
| **OpenTofu** | 오픈소스 | Terraform fork (라이센스 이슈 후 분리) |
| AWS CDK | AWS | TypeScript/Python 으로 작성, AWS 한정 |
| Pulumi | Pulumi | 일반 프로그래밍 언어로 작성 |
| Ansible | RedHat | 프로비저닝 + 설정 관리 |

→ **Terraform** 이 표준. 학습 가치 가장 높음.

### Terraform 예시 (우리 케이스)

```hcl
# main.tf
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region = "ap-northeast-2"  # 서울
}

# S3 bucket for model weights
resource "aws_s3_bucket" "models" {
  bucket = "collision-models-${var.env}"
}

resource "aws_s3_bucket" "clips" {
  bucket = "collision-clips-${var.env}"
}

# IAM role for edge PC to access S3
resource "aws_iam_role" "edge_role" {
  name = "edge-pc-role-${var.env}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "edge_s3" {
  role = aws_iam_role.edge_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["s3:GetObject", "s3:PutObject", "s3:ListBucket"]
      Resource = [
        aws_s3_bucket.models.arn,
        "${aws_s3_bucket.models.arn}/*",
        aws_s3_bucket.clips.arn,
        "${aws_s3_bucket.clips.arn}/*",
      ]
    }]
  })
}

variable "env" {
  type = string
  default = "dev"
}
```

명령:
```
terraform init    # 초기화
terraform plan    # 변경 사항 미리보기
terraform apply   # 실제 적용
terraform destroy # 정리
```

### 우리 적용
- Phase 4: 작은 IaC (S3 + IAM) 부터 시작
- Phase 5+: 확장 (RDS, ALB, CloudWatch 등)

---

## 종합 — Phase 별 도입 순서

| Phase | 도입 |
|---|---|
| 1~2 | 없음 (기본 docker compose) |
| 3 | git tag 모델 버저닝 (수동) |
| 4 | **Jenkins (CI/CD) + Prometheus/Grafana (모니터링) + Terraform (IaC) + S3 (모델/클립)** |
| 5 | Airflow (데이터 파이프라인) + canary 배포 + drift detection |
| 6 | MLflow Model Registry + Argo Rollouts |

→ 이력서에 박을 키워드: **Jenkins / Prometheus / Grafana / Terraform / Airflow / DVC / MLflow / canary deployment / drift detection / IaC**.

---

## 마지막 — Ops 영역 학습 우선순위 (인프라 포지션 노린다면)

| 순위 | 주제 | 도구 | 학습 시간 |
|---|---|---|---|
| 1 | CI/CD pipeline | **Jenkins** | 2~4주 |
| 2 | 컨테이너 오케스트레이션 | **k3s** (lightweight k8s) | 2~4주 |
| 3 | 모니터링 | **Prometheus + Grafana** | 1~2주 |
| 4 | 로그 집중화 | **Loki** | 1주 |
| 5 | IaC | **Terraform** | 2~3주 |
| 6 | 클라우드 실배포 | AWS EC2/S3/IAM | 1~2주 |
| 7 | MLOps 도구 | MLflow / DVC | 1주 |
| 8 | 데이터 파이프라인 | Airflow | 2주 |

**총 예상**: 학습 14~20주 (3~5개월). 우리 프로젝트와 병행하면 좋은 토양.
