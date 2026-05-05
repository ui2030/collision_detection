# Learning Notes

> 인프라/백엔드 학습 메모. 대화 중 등장한 개념을 주제별로 정리.
> 발표/이력서 작성 시 참고용.

## 권장 읽기 순서

처음 접하는 경우 아래 순서대로 읽으면 개념 → 구조 → 구현 → 운영 순으로 자연스럽게 이해됩니다.

| 순서 | 파일 | 다루는 내용 |
|---|---|---|
| 01 | [01-concepts-glossary.md](01-concepts-glossary.md) | Latency, 충돌 판정 알고리즘, DeepSORT, DB 스키마, 용어집 |
| 02 | [02-src-layout-and-docker.md](02-src-layout-and-docker.md) | src layout 원리, pip install -e, bind mount, 컨테이너별 deps |
| 03 | [03-edge-vs-cloud.md](03-edge-vs-cloud.md) | 엣지가 정답인 4가지 이유, 카메라 수별 월 비용, AWS 엣지 제품 |
| 04 | [04-architecture-comparison.md](04-architecture-comparison.md) | 우리 Phase 4 / 한국 현업 / 글로벌 SaaS 3가지 아키텍처 비교 |
| 05 | [05-reference-architectures.md](05-reference-architectures.md) | DeepStream / Frigate / Tesla / Verkada / Metropolis — 채용할 패턴 |
| 06 | [06-inference-performance.md](06-inference-performance.md) | TensorRT 최적화, fps 예산 (10/15/20), 모델 크기 선택 |
| 07 | [07-inference-trigger-strategies.md](07-inference-trigger-strategies.md) | Frame skipping 전략, detection-density, event-driven 트리거 |
| 08 | [08-storage-architecture.md](08-storage-architecture.md) | DB 분리 전략 (PG / TimescaleDB / S3 / Redis), 영상 vs 메타 분리 |
| 09 | [09-clip-storage-strategies.md](09-clip-storage-strategies.md) | ±5초 영상 클립 — memory ring / ffmpeg segment / Redis Stream |
| 10 | [10-dev-test-environments.md](10-dev-test-environments.md) | dev/test/staging/prod 환경 분리, mock RTSP, CI/CD 통합 |
| 11 | [11-tradeoff-decisions.md](11-tradeoff-decisions.md) | 왜 Redis, 왜 PostgreSQL, 왜 Jenkins — 결정마다 trade-off 종합 |
| 12 | [12-aws-mlops.md](12-aws-mlops.md) | AWS 서비스별 우리 프로젝트 trade-off, SageMaker, 비용 추정 |
| 13 | [13-mlops-ops-areas.md](13-mlops-ops-areas.md) | MLOps Ops 6 영역 상세 (CI/CD, 버저닝, 모니터링, 롤백, IaC) |

## 사용 흐름

1. 대화 중 새 개념 → 해당 파일에 추가 (또는 새 파일)
2. 발표 자료 만들 때: 파일 통째로 참고
3. 이력서 키워드 정리 시: 파일별 핵심 개념 추출

## 주의

- 이 폴더는 **개인 학습 노트**임. 팀 공유용 docs (`docs/cross-platform.md` 등) 와 분리.
- 상황 바뀌면 내용도 갱신 필요 (예: 가격은 시점별 변동).
