# 프로젝트 이해 요약 — 내가 이해한 것이 맞는지 검증용

> 작성: Jun (인프라 리드) / 2026-05-05
> 목적: 나와 Claude 가 같은 그림을 그리고 있는지 확인. 틀린 부분은 직접 수정.

---

## 1. 프로젝트 정체

**무엇을**: 공장 내 CCTV 영상에서 지게차 ↔ 작업자 충돌 위험을 실시간 감지하고 대시보드로 경보.

**왜**: 사고 발생 후 확인이 아니라, 충돌 2~3초 전에 경보 → 회피 가능.

**타깃**: 지게차가 운행되는 중소 제조 공장. CCTV 시스템이 이미 구축되어 있다는 전제.

**포지션**: 학습/포트폴리오 프로젝트 → 실 운영 확장 가능한 구조로 시작.

---

## 2. 핵심 기술 결정 (확정)

| 결정 | 선택 | 이유 |
|---|---|---|
| 영상 소스 | 기존 CCTV NVR 에서 RTSP 직접 pull | 카메라 재설치 불필요, 표준 프로토콜 |
| 추론 위치 | 엣지 (현장 GPU PC) | latency 0.2~0.3초 목표, 클라우드 RTT 불가능 |
| 추론 모델 | YOLOv8s (MVP) → TensorRT FP16 (Phase 4) | CPU → GPU 전환 시 3~5배 속도 향상 |
| 객체 추적 | DeepSORT | track_id 지속성, 충돌 판정에 필수 |
| 충돌 판정 | TTC (Time-To-Collision) + 거리 임계 | 위험 점수 0~100 연속값 |
| 알림 | 대시보드 WebSocket 실시간 표시 (1차) | SMS/사이렌은 Phase 5+ |
| 백엔드 | FastAPI + WebSocket | 실시간 push 필수 |
| 프론트 | Streamlit (MVP) → React (Phase 4) | 대시보드 품질 중요해지는 시점 전환 |
| DB 전략 | Polyglot — PG / Redis / 로컬 디스크 | 데이터 종류별 최적 저장소 분리 |
| 컨테이너 | docker compose (MVP) → k3s (Phase 5+) | 단일 머신 → 다중 머신 |

---

## 3. 아키텍처 — 엣지가 뚱뚱한 이유 (정상인가?)

### 결론: 정상이고, 이 도메인에서는 불가피하다

공장 현장 CCTV → 클라우드로 실시간 전송이 불가능한 3가지 이유:

1. **대역폭**: 1080p 1대 = 4~8 Mbps. 10대 = 40~80 Mbps 업로드. 공장 인터넷이 버티질 못함.
2. **지연**: 클라우드 RTT 100~200 ms + 추론 30 ms = 총 300 ms+. 목표 0.3초 달성 불가.
3. **보안/규정**: 공장 내부 영상을 외부 클라우드로 못 보내는 보안 정책 다수.

→ **영상 처리는 엣지에서 해야 함. 이건 틀린 게 아니라 설계의 결과.**

### 그렇다면 엣지를 어떻게 가볍게 만드나?

**현재 (MVP)**: GPU PC 1대에 추론 + 백엔드 + DB + 프론트 다 몰림.

**개선 방향 (Phase 4)**: 역할을 두 머신으로 분리.

```
[GPU 엣지 박스]              [공장 내부 서버 (일반 PC/서버)]
RTSP ingest                  FastAPI backend
YOLO + DeepSORT              PostgreSQL
충돌 판정            →       Redis
ffmpeg clip                  Prometheus + Grafana
                             nginx + frontend
```

GPU가 필요한 작업만 GPU 박스에 남기고, 나머지는 네트워크로 분리.
두 머신이 공장 LAN 안에 있으면 레이턴시 영향 없음 (<1ms 내부 네트워크).

MVP 단계에선 한 PC에 다 올려도 무방. 기능 검증 후 분리.

---

## 4. CCTV 영상 클립 전략

### 문제

위험 감지 시점 t 에서 t-5s ~ t+5s 영상이 필요.
- t+5s: 감지 후 5초 더 기다리면 됨 → 쉬움
- **t-5s: 이미 지나간 과거** → 어떻게 저장?

### "CCTV에서 나중에 가져오면 되지 않나?" 에 대한 답변

가능한 방법이지만 제약이 있음:

| 방식 | 장점 | 단점 |
|---|---|---|
| **NVR에서 사후 pull** | 스토리지 부담 0 | NVR API 없으면 불가. 조회 오래 걸림. 이미 덮어쓴 경우 있음 |
| **Memory ring buffer** | 코드 단순 | 1카메라 720p 10fps 5초 ≈ 150MB. 다중 카메라 불가. 프로세스 죽으면 유실 |
| **ffmpeg segment (권장)** | 메모리 0. 다중 카메라 가능. 프로세스 죽어도 디스크에 보존 | ffmpeg 프로세스 관리 필요 |

### 추천 전략

대시보드에서 사건 발생 시 **즉시 클립 재생**이 필요하면 NVR 사후 pull은 안 됨.
NVR이 응답하는데 5~30초 걸리는 경우가 흔함.

```
MVP (Phase 1~3):  Memory ring buffer (단일 카메라, 코드 0줄 추가)
Phase 4:          ffmpeg segment (로컬 디스크에 5초 단위 파일 회전 보관)
Phase 5+:         Redis Stream + worker pool (다중 카메라)
```

### "롤링 기법" = Ring Buffer (순환 버퍼)

가장 최근 N초 frame만 메모리에 유지. 오래된 것은 자동 삭제.
Python으로는 `collections.deque(maxlen=N)` 이 그것.

---

## 5. DB 구성

### MVP 단계 (현재)

`_videos` in-memory dict → 컨테이너 재시작 시 초기화됨. 기능 검증용.

### Phase 3 이후 목표 구성

```
PostgreSQL (메타데이터)
├── cameras    — 카메라 ID, 이름, RTSP URL, 위치
├── events     — 충돌 이벤트 (timestamp, risk_score, bbox, clip_path, camera_id)
├── alerts     — 발송된 알림 이력
└── model_versions — 모델 배포 이력

로컬 디스크 (영상 파일)
└── data/clips/YYYYMMDD/cam01_20260505_103025.mp4  ← 실제 영상

Redis (실시간 캐시)
└── risk_score:{camera_id}  ← 대시보드 실시간 표시용 최근 점수
```

**영상 클립은 PostgreSQL에 안 넣음.** `events.clip_path` 컬럼에 파일 경로만 저장.
재생 시 nginx가 직접 파일 서빙 또는 presigned URL.

---

## 6. 팀 구조 & 협업 방식

| 역할 | 담당 | 작업 내용 |
|---|---|---|
| **인프라 리드 (Jun)** | Jun | 아키텍처 설계, docker compose, CI/CD 연동, 비용 분석 |
| **CI/CD 담당** | 협업자 | Jenkins/GitHub Actions 파이프라인 구축 |
| **데이터/모델 팀** | 나머지 팀원 | YOLO 학습, 모델 성능 향상, 라벨링 |

### 모델 팀과 협업 방식

```
models/
├── dev/      ← 모델 팀이 실험한 가중치 push 하는 폴더
├── staging/  ← 검증 통과한 모델
└── prod/     ← 운영 배포 모델 (Jun이 관리)
```

`inference` 컨테이너가 `models/prod/` 에서 모델 로드.
모델 팀이 `models/dev/` 에 push → Jun이 검증 후 `prod/` 로 이동.

---

## 7. 현재 상태 (2026-05-05)

```
완료 ✅
├── 3-컨테이너 skeleton (frontend/backend/inference)
├── docker compose 세팅 (base + override dev)
├── pyproject.toml optional-deps 그룹 분리 (inference/app/dev)
├── .dockerignore, .gitignore, .env.example
└── docs/learning/ 아키텍처 학습 노트 13개

미완료 🔲
├── docker compose up --build 첫 실행 검증
├── .env 파일 생성
├── Mock RTSP (mediamtx)
├── 실제 YOLO + DeepSORT 연결
├── PostgreSQL 컨테이너 추가
├── ffmpeg clip 저장
├── CI/CD (CI/CD 담당자와 협업)
└── Prometheus + Grafana 모니터링
```

---

## 8. 인프라 구축 로드맵

### Phase 0 — 지금 (Skeleton 완료)

- [x] docker compose 3-컨테이너 구조
- [x] pyproject.toml optional-deps 분리
- [ ] `docker compose up --build` 동작 검증
- [ ] `.env` 파일 생성

### Phase 1 — Mock RTSP + 실시간 파이프라인 thin slice

목표: 가짜 카메라 → 추론 → 콘솔 출력까지 end-to-end 동작

- [ ] `docker-compose.override.yml` 에 mediamtx 컨테이너 추가
- [ ] `data/samples/` 에 테스트 mp4 다운로드
- [ ] `services/inference/server.py` 에 OpenCV RTSP 읽기 루프 추가
- [ ] YOLO 모델 로드 + dummy 추론 (CPU)
- [ ] risk_score 콘솔 출력

**성공 기준**: `rtsp://mock-camera:8554/test-cam` 에서 프레임 받아 YOLO bbox 출력

### Phase 2 — DeepSORT + 충돌 판정

목표: track_id + TTC 계산 → risk_score 0~100

- [ ] DeepSORT 통합 (track_id 부여)
- [ ] TTC 또는 거리 임계 충돌 판정 로직
- [ ] `src/collision_detection/` 에 공통 유틸 추가 (collision_judge.py)
- [ ] risk_score WebSocket 으로 backend 에 전송

### Phase 3 — PostgreSQL + 이벤트 영속화

목표: 위험 이벤트 DB 저장 + 대시보드 조회

- [ ] `docker-compose.yml` 에 postgres 컨테이너 추가
- [ ] Alembic 마이그레이션 설정 (cameras, events 테이블)
- [ ] backend: in-memory dict → PostgreSQL 교체
- [ ] frontend: 이벤트 이력 테이블 표시

### Phase 4 — ffmpeg 클립 + Redis 캐시 + Adaptive fps

목표: ±5초 위험 영상 자동 저장 + 대시보드 실시간 점수

- [ ] recorder 컨테이너 (ffmpeg segment)
- [ ] Redis 컨테이너 추가 + backend 실시간 캐시
- [ ] Detection-density 기반 Adaptive fps (객체 없으면 fps 1)
- [ ] Event-driven escalation (risk >= 76 → fps 30)
- [ ] Streamlit → React 대시보드 전환 검토

### Phase 5 — CI/CD + Staging 환경 (CI/CD 담당자와 협업)

- [ ] GitHub Actions: PR 시 lint + pytest 자동 실행
- [ ] Jenkins: staging/prod 배포 파이프라인 (Jenkinsfile)
- [ ] docker-compose.staging.yml 추가
- [ ] Manual approval gate for prod deploy

### Phase 6 — 모니터링 (Prometheus + Grafana + Loki)

- [ ] inference 컨테이너에 `/metrics` endpoint 추가
- [ ] Prometheus 스크랩 설정
- [ ] Grafana 대시보드 (fps, latency, GPU 사용률, 알람 카운트)
- [ ] Loki 로그 집중화

### Phase 7 — 다중 카메라 + 엣지 분리

- [ ] RTSP worker pool (카메라 N대 × 워커)
- [ ] Redis Stream frame queue
- [ ] GPU 박스 / 공장 서버 2-머신 분리
- [ ] k3s 도입 검토

### Phase 8 — 클라우드 백업 + MLOps 1회 체험

- [ ] S3 버킷 (영상 클립 백업, 모델 레지스트리)
- [ ] Terraform으로 S3 + IAM 프로비저닝
- [ ] SageMaker training job 1회 체험 (이력서용)

---

## 9. 비용 추정 (1사이트, 1카메라, Phase 4 기준)

| 항목 | 월 비용 | 비고 |
|---|---|---|
| 엣지 PC (GPU) | $0 | 이미 구비한 것 가정 |
| 전기세 (GPU 상시 가동) | ~$15 | RTX 3060 ~150W × 24h × 30일 |
| 로컬 디스크 1TB | $0 (일회성 $50) | 영상 클립 보관 |
| AWS S3 백업 (1TB/월) | ~$23 | $0.023/GB |
| GitHub Actions CI | $0 | public repo 무제한 |
| **합계** | **~$38/월** | 클라우드 클 때 비해 매우 저렴 |

비교: 클라우드 추론 (EC2 g4dn.xlarge) = $400+/월

---

## 10. 이 문서를 읽고 수정해야 할 것들

아래 항목 중 틀린 것이 있으면 직접 수정 또는 알려주세요:

- [ ] CCTV NVR 이 RTSP 를 직접 노출하는지? (일부 NVR은 별도 SDK 필요)
- [ ] 카메라 목표 대수 (1대 → 최대 5대 맞는지?)
- [ ] GPU 머신 스펙 (RTX 3060 가정 맞는지?)
- [ ] 프로젝트 기간 / 발표 일정
- [ ] 지도교수/심사 기준 있다면 명시 필요
- [ ] CI/CD 담당자 합류 시점
