# Learning Notes

> 인프라/백엔드/ML 학습 메모. 대화 중 등장한 개념을 주제별로 정리.
> 발표/이력서/면접 준비 시 참고용.

## 권장 읽기 순서

처음 접하는 경우 아래 순서대로 읽으면 개념 → 구조 → 구현 → 운영 순으로 자연스럽게 이해됩니다.

| 순서 | 파일                                                                     | 다루는 내용                                                       |
| ---- | ------------------------------------------------------------------------ | ----------------------------------------------------------------- |
| 01   | [01-concepts-glossary.md](01-concepts-glossary.md)                       | Latency, 충돌 판정 알고리즘, DeepSORT, DB 스키마, 용어집          |
| 02   | [02-src-layout-and-docker.md](02-src-layout-and-docker.md)               | src layout 원리, pip install -e, bind mount, 컨테이너별 deps      |
| 03   | [03-edge-vs-cloud.md](03-edge-vs-cloud.md)                               | 엣지가 정답인 4가지 이유, 카메라 수별 월 비용, AWS 엣지 제품      |
| 04   | [04-architecture-comparison.md](04-architecture-comparison.md)           | 우리 Phase 4 / 한국 현업 / 글로벌 SaaS 3가지 아키텍처 비교        |
| 05   | [05-reference-architectures.md](05-reference-architectures.md)           | DeepStream / Frigate / Tesla / Verkada / Metropolis — 채용할 패턴 |
| 06   | [06-inference-performance.md](06-inference-performance.md)               | TensorRT 최적화, fps 예산 (10/15/20), 모델 크기 선택              |
| 07   | [07-inference-trigger-strategies.md](07-inference-trigger-strategies.md) | Frame skipping 전략, detection-density, event-driven 트리거       |
| 08   | [08-storage-architecture.md](08-storage-architecture.md)                 | DB 분리 전략 (PG / TimescaleDB / S3 / Redis), 영상 vs 메타 분리   |
| 09   | [09-clip-storage-strategies.md](09-clip-storage-strategies.md)           | ±5초 영상 클립 — memory ring / ffmpeg segment / Redis Stream      |
| 10   | [10-dev-test-environments.md](10-dev-test-environments.md)               | dev/test/staging/prod 환경 분리, mock RTSP, CI/CD 통합            |
| 11   | [11-tradeoff-decisions.md](11-tradeoff-decisions.md)                     | 왜 Redis, 왜 PostgreSQL, 왜 Jenkins — 결정마다 trade-off 종합     |
| 12   | [12-aws-mlops.md](12-aws-mlops.md)                                       | AWS 서비스별 우리 프로젝트 trade-off, SageMaker, 비용 추정        |
| 13   | [13-mlops-ops-areas.md](13-mlops-ops-areas.md)                           | MLOps Ops 6 영역 상세 (CI/CD, 버저닝, 모니터링, 롤백, IaC)        |
| 14   | [14-why-postgresql.md](14-why-postgresql.md)                             | PostgreSQL 선택 이유, TimescaleDB, 이벤트 메타 스키마             |
| 15   | [15-pydantic-primer.md](15-pydantic-primer.md)                           | Pydantic v2 기초 — 데이터 검증, Settings, FastAPI 연동            |
| 16   | [16-typescript-primer.md](16-typescript-primer.md)                       | TypeScript 기초 — 타입 시스템, React 연동, interface vs type      |
| 17   | [17-docker-port-mapping.md](17-docker-port-mapping.md)                   | Docker 포트 매핑 원리, 컨테이너 간 통신, Compose 네트워크         |
| 18   | [18-fastapi-annotated-depends.md](18-fastapi-annotated-depends.md)       | FastAPI Annotated + Depends 패턴, 의존성 주입                     |
| 19   | [19-kalman-filter.md](19-kalman-filter.md)                               | Kalman filter 전체 수식 + 선형대수 기초 + EKF/UKF 비교            |
| 20   | [20-deepsort-deep-dive.md](20-deepsort-deep-dive.md)                     | DeepSORT 전 파이프라인 — IoU/NMS/Re-ID/Hungarian/파라미터         |
| 21   | [21-yolo-ultralytics.md](21-yolo-ultralytics.md)                         | YOLO11 추론·학습·export·평가 — ultralytics 인자 전체              |
| 22   | [22-ttc-risk-scoring.md](22-ttc-risk-scoring.md)                         | TTC 계산 (1D/2D 이차방정식) + 위험 점수화 로직                    |
| 23   | [23-ttc-risk-literature-basis.md](23-ttc-risk-literature-basis.md)       | "TTC 단독이 아닌 가중합" 의 학술 근거 — SSM 리뷰·ADAS 논문 인용   |
| 24   | [24-docker-compose-layering.md](24-docker-compose-layering.md)           | Compose 파일 5개 계층화 + Phase 3 통합 시 만난 4박스 문제 사례    |
| 26   | [26-rtsp-packet-loss-detection-accuracy.md](26-rtsp-packet-loss-detection-accuracy.md) | RTSP 패킷 손실 → YOLO 검출 정확도 영향, Phase 3 실 영상 사례      |
| 27   | [27-filterpy-imm-ekf-api.md](27-filterpy-imm-ekf-api.md)                 | filterpy API — KalmanFilter / EKF / IMMEstimator                  |
| 28   | [28-yaw-rate-omega-explained.md](28-yaw-rate-omega-explained.md)         | ω (yaw rate) 가 비선형 궤적 예측에 반복 등장하는 이유             |
| 29   | [29-imm-code-walkthrough.md](29-imm-code-walkthrough.md)                 | IMM 비선형 예측 코드 walkthrough — `services/inference/nonlinear/` |
| 30   | [30-node-base-image-and-rollup-bug.md](30-node-base-image-and-rollup-bug.md) | Node alpine vs slim (musl/glibc), rollup native deps, `.dockerignore` 트랩 |

## 사용 흐름

1. 대화 중 새 개념 → 해당 파일에 추가 (또는 새 파일)
2. 발표 자료 만들 때: 파일 통째로 참고
3. 이력서 키워드 정리 시: 파일별 핵심 개념 추출

## 주의

- 이 폴더는 **개인 학습 노트**임. 팀 공유용 docs (`docs/cross-platform.md` 등) 와 분리.
- 상황 바뀌면 내용도 갱신 필요 (예: 가격은 시점별 변동).
