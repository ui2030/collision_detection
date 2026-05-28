# 프로젝트 현황 (STATUS)

> 세션 시작 시 Claude Code가 먼저 읽는 파일. 현재 Phase, 동작 여부, 미결 항목을 한눈에 파악하기 위함.
> 마지막 업데이트: 2026-05-27 (윤석이형 측정 완료 — 최고스펙으로 시연 영상 촬영 마무리 / IMM PR 4 무기한 보류 / risk scoring 을 weighted 가중합으로 단일 전환 — legacy 폐기 / EC2 스펙·모델 선택 가이드 doc 02 추가)

## 현재 Phase

| Phase | 설명 | 상태 |
|-------|------|------|
| Phase 1 | mock RTSP → 프레임 읽기 루프 | ✅ 완료 |
| Phase 2-1 | MJPEG 스트림 endpoint (`GET /stream.mjpg`) | ✅ 완료 |
| Phase 2-2 | WebSocket 충돌 감지 broadcast (`WS /ws/detect`) | ✅ 완료 |
| Phase 2-3 | PostgreSQL 연동 + REST API 10종 + 데이터 거버넌스 | ✅ 완료 (PR #23, #26, #30~#34) |
| Phase 2-4 | 충돌 이벤트 Ring Buffer + Hysteresis 저장 | ✅ 완료 (PR #85 에서 episode_id 누락 복구까지) |
| Phase 3 | YOLO + BoT-SORT 실제 추론 연결 | ✅ 완료 (PR #54/#55, `USE_REAL_INFERENCE` 토글) |
| Phase 4 | React 대시보드 (Vite + TS) | ✅ 완료 (PR #36 기본 → #45 UI 개편 → **#86 features 구조 전면 리뉴얼**) |
| Phase 5 | Jenkins CI/CD 파이프라인 | ✅ 완료 (PR #22, #29) |
| Phase 6 | Docker Hub 배포 | 🔄 부분 완료 (mock-camera/inference 최신 / **frontend·backend 재푸시 필요**, 2026-05-22) |

## 동작 확인된 기능

| 기능 | 확인 방법 | 마지막 확인 |
|------|-----------|-------------|
| mock-camera RTSP 스트림 | `docker compose up` → `[cam] RTSP 연결 성공` 로그 | 2026-05-08 |
| inference `/stream.mjpg`, `/stream/{n}.mjpg` | 브라우저 `http://localhost:8000/stream.mjpg` | 2026-05-08 |
| 더미 트랙 2개 (지게차 ↔ 사람) | 중앙 수렴 시 CollisionAlert 자동 발생 + tracks_snapshot DB 저장 | 2026-05-14 |
| Ring Buffer + Hysteresis | 에피소드 종료 시 직전 10초 추론 결과 ring_buffer JSONB 저장 | 2026-05-22 (#85 episode_id 누락 복구 후 frontend 까지 도달 확인) |
| 백엔드 fan-out (inference→backend→frontend) | `/ws/detect` 구독 시 inference dummy/real 메시지 도달 확인 | 2026-05-22 (PR #86 신 대시보드 + dummy 흐름 동작 확인) |
| PR #86 신 대시보드 (features 구조) | `docker compose up` → http://localhost:5173 → 좌측 카메라 리스트/중앙 영상/우측 알림·차트 렌더 + 박스 움직임 + episode 시작/종료 로그 | 2026-05-22 |
| Docker Hub 4 image push (linux/amd64) | `leo4study/collision-{mock-camera,frontend,backend,inference}` `:latest` + `:2577310c` 양태그 push | 2026-05-22 (⚠ frontend/backend 는 PR #86 이전 — 재푸시 필요) |
| PostgreSQL 연동 | 호스트 5432, DBeaver 접속 / collision_events 테이블 생성 | 2026-05-12 |
| Jenkins CI | PR 열면 자동 빌드·테스트 실행 | 2026-05-13 |
| React 대시보드 (기본) | `npm run dev` → `http://localhost:5173` | 2026-05-13 |

## 백엔드 REST API 완성도

| 엔드포인트 | 용도 | PR |
|-----------|------|-----|
| `GET /health` | 헬스체크 | 초기 |
| `WS /ws/detect` | 실시간 충돌 감지 프레임 구독 | #24 |
| `POST /internal/ingest` | inference → backend 프레임 수신 | #24 |
| `GET /events` | 알림 이력 (페이지네이션) | #26 |
| `GET /stats/summary` | KPI 카드 (오늘 건수, 단계별) | #26 |
| `GET /stats/hourly` | 시간대별 막대 차트용 집계 | #30 |
| `GET /stats/risk-type` | 위험 유형 파이 차트용 | #30 |
| `GET /cameras` | 카메라 목록 + 상태 | #31 |
| `GET /system/status` | 업타임, 카메라 수 | #31 |
| `GET /heatmap` | predicted_point 좌표 집계 | #31 |
| `GET /stats/risk-history` | 위험도 추세 라인 차트용 | #32 |
| `GET /zones` | 구역별 위험 현황 | #33 |
| `POST /admin/cleanup` | 보존 기간 초과 이벤트 삭제 | #34 |

## 포트 / URL 표

| 서비스 | 포트 (호스트) | 주요 경로 |
|--------|--------------|-----------|
| mock-camera (mediamtx) | 8554 | `rtsp://localhost:8554/test-cam`, `/test-cam2` |
| inference (FastAPI) | 8000 | `/health`, `/stream.mjpg`, `/stream/{cam_id}.mjpg` |
| backend (FastAPI) | 8080 | REST 13종 + `WS /ws/detect` + `WS /internal/ingest` |
| frontend — dev (Vite) | 5173 | `/` — `npm run dev` 시 |
| frontend — prod (Nginx) | 8501 | `/` — `docker compose up` 시 |
| PostgreSQL | 5432 | collision_events 테이블 |

## 미결 항목

- [ ] **Docker Hub 재푸시** (frontend / backend) — main `9ff7b2cb` 기준. 현재 Hub `:latest` 는 PR #86 머지 이전 (SHA 2577310c). inference 는 코드 변화 없어 그대로 OK
- [ ] **PR 4 (feat/imm-evaluation)** — 무기한 보류 (정당성 탐색 메모리 박제 후). 재개 시 분류+예측+예방 3-stage 설계 — 메모리 `project_imm_nonlinear_justification.md` 참조
- [ ] **사각지대 모델링** — proposals/10 의 능력 4 (현재 가장 큰 격차). 미션 본체. IMM 정당성 방향 (B) 와 묶을지 별도 도입할지 설계
- [ ] 2대 카메라 동시 영상 + 실추론 성능 이슈 (#85 시점) — 튜닝 순서: VID_STRIDE=2 → mediamtx -r 15 → PUSH_EVERY_N_FRAMES=4 (docker stats 재측정 사이클). doc 02 §4 의 GPU 환경 가면 해소
- [ ] **병렬 처리 전략 코드 적용** — 카메라 N대 확장 시점에 단계별 도입. 산식·전략 비교·단계별 권장은 [notebooks/01-parallelism-strategy.ipynb](../notebooks/01-parallelism-strategy.ipynb), 구체 코드 작업 항목은 같은 노트북 §7
- [ ] proposal-06 사후 자동 레이블링 (충돌/지나침 판별 로직) — ring buffer 구현 완료, 레이블링 미착수
- [ ] `collision_events` 에 `zone_id` 컬럼 추가 → GET /zones DB GROUP BY 전환 (현재 Python 좌표 분기)
- [ ] 야간 모드 / 알림 버튼 실제 기능 연결 (현재 UI 버튼만 존재)
- [ ] ring_buffer 프론트엔드 활용 — 이벤트 상세 페이지에서 타임라인 재생 UI (현재 GET /events 응답에만 포함)
- [ ] mock-camera test-cam2 별도 영상 매핑 (현재 test5.mp4 / test6.mp4 매핑됨 — 확인 후 ✅ 옮길 것)

## 결정 로그

| 날짜 | 결정 사항 | 이유 |
|------|-----------|------|
| 2026-05-05 | Trunk-based + Squash Merge | 선형 히스토리, CI/CD 친화적 |
| 2026-05-07 | mediamtx + ffmpeg로 RTSP mock | 실물 카메라 없이 mp4 반복 스트리밍 |
| 2026-05-07 | `FrameSlot` 단일 슬롯 패턴 | RTSP 루프 ↔ HTTP handler asyncio 공유 |
| 2026-05-08 | `docs/proposals/` 디렉토리 | 프론트 UI/레이아웃 "디자인"과 혼동 방지 |
| 2026-05-08 | Jenkins CI/CD 담당 분배 | 팀 역할 분배 |
| 2026-05-09 | Frontend = React (Vite + TS) 확정 | 초기 scaffold Streamlit 잔재 정리 |
| 2026-05-12 | PostgreSQL async (asyncpg) | FastAPI async 패턴 일관성 |
| 2026-05-12 | 데이터 거버넌스 governance.py 분리 | 보존 기간/인증 키를 단일 파일에 집중 관리 |
| 2026-05-13 | KPI "현재 위험도" = WS 기반 | REST latest_risk 는 DB 저장 시점 기준, WS max(risk) 가 진짜 실시간 |
| 2026-05-13 | 차트 = 순수 SVG (라이브러리 없음) | 외부 의존성 추가 없이 Recharts 없이 구현 |
| 2026-05-14 | RiskLevel 용어 주의/위험/치명 → 주의/경고/위험 | "치명"이 현장 용어와 안 맞음; backend schemas + frontend 타입 동시 변경 |
| 2026-05-14 | tracks_snapshot DB 저장 | collision_events 에 당시 트랙 좌표 JSON 저장 — 이벤트 재현·레이블링 지원 (proposal-06 착수 요건) |
| 2026-05-14 | inference 다중 카메라 지원 | RTSP_URLS 환경변수(쉼표 구분) → cam_id별 FrameSlot 생성, `/stream/{cam_id}.mjpg` |
| 2026-05-15 | image_url 필드 제거 | NVR이 영상 저장 담당 — 별도 이미지 저장 불필요, 항상 NULL이었던 필드를 DB/스키마에서 완전 제거 |
| 2026-05-15 | Ring Buffer + Hysteresis + Episode Merging 구현 | 충돌 직전 10초 추론 결과를 에피소드 종료 시 1회 저장. ON(0.6)/OFF(0.3) 이중 임계값으로 chattering 방지, merge_gap(5s)으로 중복 저장 억제. ADR 0003 참고 |
| 2026-05-15 | ring_buffer 저장 시점 = 에피소드 종료 | 시작 시 저장보다 "충돌 직전+충돌+직후" 데이터 모두 캡처 가능 |
| 2026-05-22 | 다중 카메라 송신 = 단일 WS + cam_id 인터리브 (묶지 않음) | fps/추론시간 비대칭 + 라이브 정책 (최신 > 완전) + frontend 분배 단순화. 자세히는 docs/communication-interfaces.md §1-8 |
| 2026-05-22 | frontend builder base = node:22-slim (alpine 아님) + .dockerignore 에 node_modules 차단 | musl-glibc 호환 안전 + 호스트 node_modules 가 빌드 컨텍스트 침입 차단 (PR #88 문제 재발 방지). 학습 노트 30 |
| 2026-05-22 | Hub 이미지 더블 태그 (:latest + :{git-short-sha}) | 재현성/롤백. PR #87 의 ec2-deploy.md §7 에 명문화 |

## 문서 지도

| 목적 | 파일 |
|------|------|
| 처음 Docker 띄우기 (로컬) | [docs/first-run.md](first-run.md) |
| EC2 배포 (Docker Hub 이미지) | [docs/ec2-deploy.md](ec2-deploy.md) |
| EC2 스펙·모델 선택 (워크로드별 인스턴스·EBS·모델 가이드) | [docs/benchmarks/02-ec2-spec-planning.md](benchmarks/02-ec2-spec-planning.md) |
| inference 부하 측정 절차 (5단계 시나리오) | [docs/benchmarks/01-inference-load-test-plan.md](benchmarks/01-inference-load-test-plan.md) |
| Python 환경 셋업 | [README.md](../README.md) |
| Cross-platform 코드 룰 | [docs/cross-platform.md](cross-platform.md) |
| 아키텍처 다이어그램 | [docs/architecture.md](architecture.md) |
| 설계 제안 & ADR | [docs/proposals/](proposals/) / [docs/adr/](adr/) |
| 데이터 거버넌스 정책 | [docs/data-governance.md](data-governance.md) |
| CI/CD 설계 | [docs/proposals/02-cicd-setup.md](proposals/02-cicd-setup.md) |
