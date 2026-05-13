# 프로젝트 현황 (STATUS)

> 세션 시작 시 Claude Code가 먼저 읽는 파일. 현재 Phase, 동작 여부, 미결 항목을 한눈에 파악하기 위함.
> 마지막 업데이트: 2026-05-13

## 현재 Phase

| Phase | 설명 | 상태 |
|-------|------|------|
| Phase 1 | mock RTSP → 프레임 읽기 루프 | ✅ 완료 |
| Phase 2-1 | MJPEG 스트림 endpoint (`GET /stream.mjpg`) | ✅ 완료 |
| Phase 2-2 | WebSocket 충돌 감지 broadcast (`WS /ws/detect`) | ✅ 완료 |
| Phase 2-3 | PostgreSQL 연동 + REST API 10종 + 데이터 거버넌스 | ✅ 완료 (PR #23, #26, #30~#34) |
| Phase 3 | YOLO + DeepSORT 실제 추론 연결 | 🔲 대기 |
| Phase 4 | React 대시보드 (Vite + TS) | 🔄 PR 심사 중 (#35) |
| Phase 5 | Jenkins CI/CD 파이프라인 | ✅ 완료 (PR #22, #29) |

## 동작 확인된 기능

| 기능 | 확인 방법 | 마지막 확인 |
|------|-----------|-------------|
| mock-camera RTSP 스트림 | `docker compose up` → `[cam] RTSP 연결 성공` 로그 | 2026-05-08 |
| inference `/stream.mjpg` | 브라우저 `http://localhost:8000/stream.mjpg` | 2026-05-08 |
| 백엔드 더미 알림 송출 | `USE_DUMMY_BROADCAST=true` 후 WS 메시지 확인 | 2026-05-12 |
| PostgreSQL 연동 | 호스트 5432, DBeaver 접속 / collision_events 테이블 생성 | 2026-05-12 |
| Jenkins CI | PR 열면 자동 빌드·테스트 실행 | 2026-05-13 |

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
| mock-camera (mediamtx) | 8554 | `rtsp://localhost:8554/test-cam` |
| inference (FastAPI) | 8000 | `/health`, `/stream.mjpg` |
| backend (FastAPI) | 8080 | REST 13종 + `WS /ws/detect` |
| frontend (React + Vite) | 5173 (dev) | `/` |
| PostgreSQL | 5432 | collision_events 테이블 |

## 미결 항목

- [ ] Phase 4 PR #35 (`feat/dashboard-frontend`) 머지 후 `localhost:5173` 실제 동작 확인
- [ ] Phase 3: YOLO + DeepSORT 실제 추론 연결 (inference 서비스)
- [ ] MinIO 연동 — 이벤트 캡처 이미지 저장 (`image_url` 필드 현재 null)
- [ ] proposal-06 충돌 이벤트 레이블링 + ring buffer 구현
- [ ] `collision_events` 에 `zone_id` 컬럼 추가 → GET /zones DB GROUP BY 전환 (현재 Python 좌표 분기)

## 결정 로그

| 날짜 | 결정 사항 | 이유 |
|------|-----------|------|
| 2026-05-05 | Trunk-based + Squash Merge | 선형 히스토리, CI/CD 친화적 |
| 2026-05-07 | mediamtx + ffmpeg로 RTSP mock | 실물 카메라 없이 mp4 반복 스트리밍 |
| 2026-05-07 | `FrameSlot` 단일 슬롯 패턴 | RTSP 루프 ↔ HTTP handler asyncio 공유 |
| 2026-05-08 | `docs/proposals/` 디렉토리 | 윤석 UI/레이아웃 "디자인"과 혼동 방지 |
| 2026-05-08 | Jenkins CI/CD 담당: 오윤석 | 팀 역할 분배 |
| 2026-05-09 | Frontend = React (Vite + TS) 확정 | 초기 scaffold Streamlit 잔재 정리 |
| 2026-05-12 | PostgreSQL async (asyncpg) | FastAPI async 패턴 일관성 |
| 2026-05-12 | 데이터 거버넌스 governance.py 분리 | 보존 기간/인증 키를 단일 파일에 집중 관리 |
| 2026-05-13 | KPI "현재 위험도" = WS 기반 | REST latest_risk 는 DB 저장 시점 기준, WS max(risk) 가 진짜 실시간 |
| 2026-05-13 | 차트 = 순수 SVG (라이브러리 없음) | 외부 의존성 추가 없이 Recharts 없이 구현 |

## 문서 지도

| 목적 | 파일 |
|------|------|
| 처음 Docker 띄우기 | [docs/first-run.md](first-run.md) |
| Python 환경 셋업 | [README.md](../README.md) |
| Cross-platform 코드 룰 | [docs/cross-platform.md](cross-platform.md) |
| 아키텍처 다이어그램 | [docs/architecture.md](architecture.md) |
| 설계 제안 & ADR | [docs/proposals/](proposals/) / [docs/adr/](adr/) |
| 데이터 거버넌스 정책 | [docs/data-governance.md](data-governance.md) |
| CI/CD 설계 | [docs/proposals/02-cicd-setup.md](proposals/02-cicd-setup.md) |
