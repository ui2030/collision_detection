# Trade-off Decisions — 왜 X 가 아니라 Y 인가

> 우리 프로젝트 결정마다 trade-off 정리. "왜 그 도구 선택했나?" 발표/면접 답변용.

---

## 1. Redis vs 대안들

### 우리가 Redis 쓸 곳

| 용도 | Redis | 대안 |
|---|---|---|
| **캐시** (실시간 risk score) | ✅ | Memcached (단순), 자체 dict |
| **분산 큐** (frame queue) | Redis Stream | Kafka (대규모), RabbitMQ (신뢰성) |
| **Pub/Sub** (이벤트 fan-out) | ✅ | NATS, MQTT (IoT Core) |
| **세션 / 토큰** | ✅ | DB (Postgres) — 부하 ↑ |

### 캐시 대결

| | Redis | Memcached | 자체 dict |
|---|---|---|---|
| 데이터 구조 | string, list, hash, set, sorted set, stream | string only | dict |
| 영속성 | RDB/AOF (선택) | 없음 (휘발성) | 프로세스 메모리 |
| 클러스터 | ✅ | △ (sharding) | X (단일 프로세스) |
| 다중 컨테이너 공유 | ✅ | ✅ | ❌ |
| 학습 가치 (이력서) | ✅ | △ | - |
| 운영 부담 | 작음 | 작음 | 0 |

→ **우리: Redis**. 다중 컨테이너 공유 + 자료구조 풍부.

### 큐 대결

| | Redis Stream | Kafka | RabbitMQ | SQS |
|---|---|---|---|---|
| 처리량 | 100K msg/s | 1M+ msg/s | 50K msg/s | API limit |
| 영속성 | RDB | 디스크 | 디스크 | 클라우드 |
| 순서 보장 | partition별 | partition별 | queue별 | FIFO 큐 |
| 다중 consumer | ✅ (consumer group) | ✅ | ✅ | ✅ |
| 학습 곡선 | 낮음 | 중 | 중 | 낮음 |
| 인프라 부담 | Redis 컨테이너 | Zookeeper + Broker | RabbitMQ 컨테이너 | 0 (관리형) |
| 우리 케이스 | 카메라 N대 frame queue ✅ | 오버킬 | 적합하지만 Redis 와 중복 | AWS lock-in |

→ **우리: Redis Stream**. 이미 캐시로 쓸 거라 추가 인프라 0.

### Redis 대안 — "안 써도 되는 경우"

- **단일 컨테이너 + 단일 프로세스**: dict 로 충분 (MVP)
- **백엔드/inference 같은 컨테이너 안에 있다면**: in-memory 큐 (asyncio.Queue)
- **클라우드 풀 활용**: ElastiCache (Redis 의 AWS 매니지드)

---

## 2. RTSP 직접 read vs Web URL (HLS) — 추론용

| 방식 | Latency | 안정성 | 셋업 | 우리 권장 |
|---|---|---|---|---|
| **RTSP 직접** (cv2.VideoCapture) | 200~500ms | △ (재연결 필요) | 단순 | ✅ 추론용 |
| **HLS m3u8** | 5~30s (chunk buffer) | ✅ HTTP 안정 | ffmpeg 변환 필요 | ❌ 추론용 |
| **WebRTC** | 100~300ms | ✅ | 복잡 | 🟡 Phase 5+ |

→ **추론은 RTSP, frontend 라이브 뷰는 HLS** 가 표준.

---

## 3. PostgreSQL vs 대안

| | PostgreSQL | MySQL | SQLite | DynamoDB | MongoDB |
|---|---|---|---|---|---|
| 우리 케이스 | ✅ | 가능 | MVP 만 | 락인 | 부적합 |
| JSON 지원 | ✅ jsonb | ✅ json | △ | 네이티브 | 네이티브 |
| 시계열 (TimescaleDB) | ✅ 확장 | ❌ | ❌ | ❌ | ❌ |
| 지리정보 (PostGIS) | ✅ | △ | △ | ❌ | ✅ |
| FTS (전문 검색) | ✅ | ✅ | ✅ | ❌ | ✅ |
| 학습 가치 | 표준 | 표준 | - | AWS 만 | NoSQL 학습 |
| 동시 쓰기 | 강함 | 강함 | 약함 | 강함 | 강함 |

→ **우리: PostgreSQL**. 시계열 확장, JSON, FTS 모두 우리 use case 와 정합.

---

## 4. WebSocket vs SSE vs Polling — 실시간 알림

| | WebSocket | SSE | Polling |
|---|---|---|---|
| 양방향 | ✅ | ❌ (서버→클라이언트만) | ✅ |
| 셋업 | 중 | 단순 | 단순 |
| HTTP 호환 | upgrade 거침 | 표준 HTTP | 표준 HTTP |
| 자동 재연결 | 직접 구현 | 브라우저 자동 | 직접 |
| FastAPI 지원 | ✅ | ✅ | ✅ |
| 우리 케이스 | ✅ 표준 | 가능 (단방향이면 OK) | 비효율 |

→ **우리: WebSocket**. 알림 + (향후) 양방향 명령 (긴급 정지) 가능.

---

## 5. nginx vs Traefik vs Caddy — Reverse proxy

| | nginx | Traefik | Caddy |
|---|---|---|---|
| 설정 | nginx.conf (텍스트) | label / yaml | Caddyfile |
| 자동 HTTPS | ❌ certbot | ✅ Let's Encrypt | ✅ 자동 |
| 학습 가치 | 표준 | 모던 | 단순 |
| 우리 권장 | ✅ MVP | 🟡 k8s 갈 때 | 🟡 |

→ **우리: nginx**. 가장 흔하고 transferable.

---

## 6. Streamlit vs React vs Next.js — Frontend

| | Streamlit | React | Next.js |
|---|---|---|---|
| 학습 곡선 | 1일 | 1주 | 2주 |
| 디자인 자유도 | 제한적 | ✅ 무제한 | ✅ 무제한 |
| 첨부 대시보드 (멀티 패널) | ⚠️ 어려움 | ✅ | ✅ |
| 실시간 (WS) | △ | ✅ | ✅ |
| 백엔드 연동 | Python 직접 | API 호출 | API + SSR |
| 빌드 / 배포 | docker compose | Vite 빌드 → static | Next 서버 |

→ **최종 결정: React (Vite + TypeScript) 처음부터** (2026-05-09 확정).
> 검토 당시엔 "MVP Streamlit → Phase 4 React 전환" 도 후보였으나, 실시간 WebSocket 알림·멀티 패널 대시보드·디자인 자유도가 모두 필요해서 처음부터 React 로 갑니다. Streamlit MVP 단계를 거치면 어차피 Phase 4 에 다 버리고 다시 짜야 함 → 중복 비용.

---

## 7. CI/CD: GitHub Actions vs Jenkins

| | GitHub Actions | Jenkins |
|---|---|---|
| 셋업 | 0 (저장소에 yml) | 서버 1대 + 플러그인 |
| 빌드 무료 | public 무제한 / private 2000분/월 | 자체 서버 비용 |
| YAML | 단순 | Jenkinsfile (Groovy) — 복잡 |
| 시장 | 스타트업, 오픈소스 | 대기업, 금융, 제조 |
| 학습 가치 | ✅ 표준 | ✅ 한국 SI 업계 표준 |

→ **두 개 다 만져보기**. GitHub Actions 로 빠르게 시작, Jenkins 는 학습 가치 + 한국 SI 노린다면.

---

## 8. Local Postgres vs RDS — DB 호스팅

| | 로컬 PG (docker) | AWS RDS |
|---|---|---|
| 셋업 | 1줄 (compose) | 콘솔 / Terraform |
| 비용 | $0 | $15+/월 (db.t4g.micro) |
| 백업 | 수동 (pg_dump) | 자동 (point-in-time) |
| 성능 모니터링 | 자체 | CloudWatch |
| 다중 사이트 통합 | ❌ | ✅ |
| 학습 가치 | 표준 | AWS 키워드 |

→ **MVP 로컬 → Phase 5 RDS 전환**. 다중 사이트 갈 때.

---

## 9. ffmpeg Segment vs Memory Ring — 영상 클립

| | Memory Ring | ffmpeg Segment | Redis Stream |
|---|---|---|---|
| 메모리 | 큼 | 0 | 중 |
| 디스크 | 0 | 회전 | 가능 |
| 다중 카메라 | 어려움 | ✅ | ✅ |
| 본 pipeline 부담 | 있음 | 없음 | 작음 |
| 산업 표준 | △ | ✅ NVR / dashcam | △ |
| 학습 곡선 | 낮음 | 중 | 중 |
| 우리 단계 | MVP | Phase 4+ | Phase 5+ |

→ **MVP Memory → Phase 4 ffmpeg → Phase 5+ Redis Stream** 점진 진화.

---

## 10. Docker vs Kubernetes vs k3s

| | docker compose | k3s | k8s 풀 |
|---|---|---|---|
| 단일 머신 | ✅ | ✅ | 오버킬 |
| 다중 머신 | ❌ | ✅ | ✅ |
| 학습 가치 | 기본 | k8s 입문 | full k8s |
| 우리 단계 | MVP~Phase 3 | Phase 4 | Phase 5+ |

→ **k3s 가 sweet spot**. docker 입문자가 k8s 학습 시작하기 좋음.

---

## 11. 직접 운영 vs 매니지드 (전반)

### 자체 운영 권장
- **PostgreSQL**: 표준이라 어디 가도 transferable
- **Redis**: 작고 안정적
- **nginx / Jenkins / Prometheus**: 인프라 학습 본질
- **ffmpeg / mediamtx**: 영상 처리 표준

### 매니지드 권장
- **S3**: 거의 무료, 표준
- **DNS (Route 53 / Cloudflare)**: 운영 X
- **TLS 인증서 (ACM / Let's Encrypt)**: 자동화
- **이메일 (SES / SendGrid)**: 인프라 0
- **알림 (SNS / Twilio)**: 통합 비용 ↓

### 학습 단계엔 자체 운영 우선
- 한 번 만져봐야 매니지드의 가치 이해
- 자체 운영 경험이 트러블슈팅 능력

---

## 12. 결정 결과 요약 — 우리 프로젝트

| 영역 | 결정 | 대안 후 |
|---|---|---|
| Database | PostgreSQL | (Phase 5) RDS |
| 캐시 | Redis (Phase 3+) | Memcached |
| 큐 | Redis Stream (Phase 4+) | Kafka (오버킬), SQS (락인) |
| 영상 클립 | ffmpeg segment (Phase 4+) | Memory ring (MVP) |
| Reverse proxy | nginx | Traefik (k8s 시) |
| Frontend | React (Vite + TS) — 처음부터 | Streamlit (간단함), Next.js (SSR 필요 시) |
| CI/CD | Jenkins + GitHub Actions | CodePipeline (락인) |
| Container orch | docker compose → k3s (Phase 4) | k8s 풀 (오버킬) |
| Monitoring | Prometheus + Grafana | CloudWatch (락인) |
| Logs | Loki | ELK (오버킬), CloudWatch (락인) |
| IaC | Terraform | AWS CDK (락인), Ansible (구식) |
| Object storage | 로컬 → MinIO → S3 | EFS (비싸) |
| 모델 학습 | 온프레 → SageMaker 1회 체험 | 풀 SageMaker (락인) |
| WebSocket | FastAPI WS | API Gateway WS (락인) |

---

## 13. 형 발표/면접용 답변 패턴

질문: **"왜 Redis 썼어요?"**
답: "캐시와 frame queue 두 가지로 활용하기 위해 채택했습니다. 단순 캐시면 Memcached 도 가능했지만, Redis Stream 의 consumer group 기능으로 다중 inference worker 분산 처리까지 한 인프라로 커버할 수 있어서 운영 부담이 작습니다. 학습 곡선도 Kafka 대비 낮아 우리 규모엔 정합했습니다."

질문: **"왜 Kafka 안 썼어요?"**
답: "Kafka 는 100만 msg/s 급 대규모 처리에 강하지만, 우리는 카메라 5~10대 규모라 1만 msg/s 미만이라 오버킬입니다. 또 Zookeeper / Broker 분리 운영 부담이 학습 가치 대비 크고, Redis 가 이미 캐시로 들어가 있어 인프라 단일화 가능했습니다."

질문: **"왜 GitHub Actions 외에 Jenkins 도?"**
답: "GitHub Actions 는 빠른 iteration 용으로 PR 검증과 staging 배포에 사용하고, Jenkins 는 prod 배포 + 모델 재학습 트리거 같은 복잡한 파이프라인에 활용했습니다. 한국 SI 업계 표준이 Jenkins 라 학습 가치도 고려했습니다."

→ **각 결정마다 "왜 그것" + "왜 다른 거 아닌지"** 가 답변 핵심.

---

## 결론

이 문서는 살아있어야 함 — 새 도구 도입 / 기존 결정 변경 시 갱신.
**"왜 X 인가" 는 결정 자체보다 더 중요**. 면접 / 발표 / 코드 리뷰 모두 이걸 묻는다.
