# 엣지 서버 부하 최소화 설계 (Hot/Cold path 분리)

> **상태**: 아이디어 단계 (미결정)
> **작성일**: 2026-05-05
> **작성자**: Jun
> **관련 Phase**: 2 (WebSocket), 4 (클립 + Redis), 6 (모니터링), 7 (다중 카메라)
> **읽어야 할 시점**: Phase 3 / 4 / 7 작업 진입 전 반드시 재검토

---

## 1. 컨텍스트 / 제약

| 항목 | 값 |
|------|-----|
| 배포 환경 | AWS EC2 |
| 시연 카메라 수 | 1대 (발표용) |
| 추론 빈도 | 초당 N회 (사고 발생 전 알림 필요) |
| 알림 SLA | 위험 발생 후 **0.5~1초 이내** |
| 클립 저장 SLA | **수 분 ~ 수십 분 지연 허용** |

**핵심 통찰**: 알림과 영상 저장의 SLA가 다르다 → 두 경로를 분리하면 엣지 서버 부담 감소.

---

## 2. 제안 아키텍처 (2개 경로 분리)

### Hot path — 실시간 알림 (저지연 필수)
```
RTSP → inference (YOLO + 추적) → risk_score 계산
                                      │
                                      ├─ WebSocket → frontend 대시보드 (실시간 점수)
                                      └─ 위험 임계 초과 시 → 알림 이벤트 발행
```

- 추론 결과(risk_score)만 전송 → payload 작음, CPU/네트워크 부담 적음
- 영상 자체는 이 경로로 흐르지 않음

### Cold path — 영상 클립 저장 (지연 허용)
```
RTSP → 메모리 링버퍼 (최근 N초 프레임 보관)
            │
            └─ 위험 이벤트 트리거 시
                 → 위험 시점 ±5초 구간 잘라내기
                 → 임시 저장 (로컬 디스크 or Redis)
                 → 배치 워커가 천천히 업로드 (S3 + DB 메타데이터 기록)
                                          │
                                          └─ 관리자 대시보드에서 재생
```

- 영상 인코딩·업로드는 무거운 작업이지만 **즉시 처리 불필요**
- 큐에 쌓아두고 천천히 소비

---

## 3. 추가 최적화 아이디어

### 3-1. 모션 트리거 추론
화면에 움직임이 없을 땐 YOLO 추론 자체를 건너뛴다.

```
프레임 → background subtraction (가벼움)
         │
         ├─ 변화 없음 → YOLO skip (CPU 절약)
         └─ 변화 감지 → YOLO 추론 진입
```

- 야간/한산한 시간대에 비용 큰 폭 절감
- OpenCV `cv2.createBackgroundSubtractorMOG2()` 같은 가벼운 알고리즘 사용

### 3-2. 단계적 추론
`경량 모델 → 의심 시 본 모델` 같은 캐스케이드.
지금 단계에선 과한 최적화이므로 후순위.

---

## 4. 미결 질문 (논의 필요)

### 메모리 / 버퍼
- [ ] **클립 버퍼 어디에 저장?**
  - 옵션 A: 추론 컨테이너 내 in-memory deque (간단, 컨테이너 죽으면 손실)
  - 옵션 B: Redis Streams (영속화 가능, 다중 카메라 시 유리)
  - 옵션 C: 로컬 디스크 + 파일명 타임스탬프 (가장 단순, IO 부담)

### 클립 영상 영속화
- [ ] **포맷**: 원본 H264 그대로 저장 vs ffmpeg으로 재인코딩
- [ ] **저장소**: S3 표준 / S3 IA / Glacier (비용 vs 접근 속도)
- [ ] **메타데이터 DB**: PostgreSQL (이벤트 테이블에 S3 URL 기록)

### 배치 업로드
- [ ] **트리거 방식**:
  - 옵션 A: 단순 cron (n분마다)
  - 옵션 B: 큐 기반 워커 (Celery / RQ / FastAPI BackgroundTask)
  - 옵션 C: AWS Lambda (S3 직업로드 후처리)
- [ ] **재시도 전략**: 업로드 실패 시 어떻게?

### 관리자 다시보기 UI
- [ ] **재생 방식**:
  - S3 presigned URL → `<video>` 태그 직접 재생 (가장 단순)
  - CloudFront 시그니처 (보안 강화 필요 시)
- [ ] **위험 시점 시킹**: 클립 저장 시 메타데이터에 ± 오프셋 기록

### 알림 경로
- [ ] **WebSocket vs SSE vs 폴링**
  - 1대 시연이면 WebSocket으로 충분
  - 다중 카메라·다중 클라이언트 확장 시 Redis Pub/Sub 중계 고려

### 모션 트리거
- [ ] **알고리즘 선택**: MOG2 / KNN / 프레임 차분 (단순 비교)
- [ ] **민감도 튜닝 책임**: 모델팀? 인프라팀?
- [ ] **새벽 시간대 false positive 처리** (벌레, 나뭇잎 흔들림 등)

---

## 5. 비용 고려사항 (AWS 기준 가설)

| 리소스 | 예상 사용 | 메모 |
|--------|----------|------|
| EC2 (추론) | t3.medium ~ c5.large | 시연용 1대로는 t3.medium 충분할 수 있음 |
| EBS | 50~100 GB | 임시 클립 보관 |
| S3 | 클립 누적량 × 30일 | Lifecycle 정책으로 IA → Glacier 이동 |
| RDS (PostgreSQL) | t3.micro | 이벤트 메타데이터 |
| ElastiCache (Redis) | t3.micro | 옵션 — 로컬 Redis 컨테이너로 대체 가능 |
| 데이터 전송 | 인바운드 무료, 아웃바운드 과금 | 대시보드 영상 재생 시 누적 주의 |

**무료 티어 활용 가능 여부 검토 필요** — t3.micro / S3 5GB / RDS 750h 등.

---

## 6. 다음 액션 (인프라팀 Jun)

작업 진입 전 이 문서를 다시 읽고:

1. **Phase 3 (PostgreSQL)** 작업 전 → 위 "메타데이터 DB" 섹션 결정
2. **Phase 4 (Redis + 클립)** 작업 전 → "메모리 버퍼" + "배치 업로드" 섹션 결정
3. **Phase 6 (모니터링)** 진입 전 → 어떤 메트릭 수집할지 (추론 FPS, 큐 적체, 업로드 실패율 등)
4. **Phase 7 (다중 카메라)** 진입 전 → 모션 트리거 + 카메라당 리소스 산정

각 결정이 나면 이 문서 → ADR 로 승격해서 `docs/adr/` 에 기록.

---

## 7. 참고 (학습 자료)

이미 정리된 학습 노트들:
- [docs/learning/06-inference-performance.md](../learning/06-inference-performance.md)
- [docs/learning/07-inference-trigger-strategies.md](../learning/07-inference-trigger-strategies.md)
- [docs/learning/08-storage-architecture.md](../learning/08-storage-architecture.md)
- [docs/learning/09-clip-storage-strategies.md](../learning/09-clip-storage-strategies.md)
- [docs/learning/11-tradeoff-decisions.md](../learning/11-tradeoff-decisions.md)
- [docs/learning/12-aws-mlops.md](../learning/12-aws-mlops.md)
