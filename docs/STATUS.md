# 프로젝트 현황 (STATUS)

> 세션 시작 시 Claude Code가 먼저 읽는 파일. 현재 Phase, 동작 여부, 미결 항목을 한눈에 파악하기 위함.

## 현재 Phase

| Phase          | 설명                                            | 상태                                       |
| -------------- | ----------------------------------------------- | ------------------------------------------ |
| Phase 1        | mock RTSP → 프레임 읽기 루프                    | ✅ 완료                                    |
| Phase 2 Step 1 | MJPEG 스트림 endpoint (`GET /stream.mjpg`)      | ✅ 완료                                    |
| Phase 2 Step 2 | WebSocket 충돌 감지 broadcast (`WS /ws/detect`) | ✅ 완료                                    |
| Phase 3        | YOLO + DeepSORT 추론 연결                       | 🔲 대기                                    |
| Phase 4        | React 대시보드 (Vite + TS)                      | 🔄 진행 중 (MJPEG 영상 레이어 겹치기 완료) |
| Phase 5        | CI/CD 파이프라인 (GitHub Actions + Jenkins)     | 🔲 대기                                    |

## 동작 확인된 기능

| 기능                     | 확인 방법                                                     | 마지막 확인 |
| ------------------------ | ------------------------------------------------------------- | ----------- |
| mock-camera RTSP 스트림  | `docker compose up` → `[cam] RTSP 연결 성공` 로그             | 2026-05-08  |
| inference `/health`      | `curl http://localhost:8000/health` → `{"status":"ok"}`       | 2026-05-08  |
| inference `/stream.mjpg` | 브라우저 `http://localhost:8000/stream.mjpg` → MJPEG 자동재생 | 2026-05-08  |
| 백엔드 더미 알림 송출    | USE_DUMMY_BROADCAST=true 활성화 후 가짜 데이터 검증           | 2026-05-12  |
| PostgreSQL 로컬 연동     | 호스트 포트 5432 개방 및 DBeaver GUI 클라이언트 접속 테스트   | 2026-05-12  |

## 포트 / URL 표

| 서비스                  | 포트 (호스트)                  | 주요 경로                           | 비고                             |
| ----------------------- | ------------------------------ | ----------------------------------- | -------------------------------- |
| mock-camera (mediamtx)  | 8554                           | `rtsp://localhost:8554/test-cam`    | RTSP only                        |
| inference (FastAPI)     | 8000                           | `/health`, `/stream.mjpg`, `/infer` | MJPEG 스트림 포함                |
| backend (FastAPI)       | 8080                           | `/health`                           | Phase 2 Step 2 에서 WS 추가 예정 |
| frontend (React + Vite) | 5173 (dev) / 8501 (prod nginx) | `/`                                 | Phase 4 에서 구현 예정           |

## 미결 항목

- [ ] Phase 2 Step 2: `WS /ws/detect` — dummy detection JSON broadcast (inference service)
- [ ] `refactor/teaching-comments` 브랜치: 전 코드 베이스 한국어 주석 추가 (6개 카테고리 커밋)
- [ ] `docs/pre-commit-workflow` 브랜치: pre-commit 훅 순서 & 흐름 가이드 작성
- [ ] Phase 3: YOLO + DeepSORT 실제 추론 연결
- [ ] Phase 5 CI/CD: GitHub Actions PR 자동 검사 + Jenkins 배포 파이프라인 (담당: 오윤석)

## 결정 로그

| 날짜       | 결정 사항                             | 이유                                                                               |
| ---------- | ------------------------------------- | ---------------------------------------------------------------------------------- |
| 2026-05-05 | Trunk-based + Squash Merge            | 선형 히스토리, CI/CD 친화적                                                        |
| 2026-05-07 | mediamtx + ffmpeg로 RTSP mock         | 실물 카메라 없이 mp4 반복 스트리밍                                                 |
| 2026-05-07 | `FrameSlot` 단일 슬롯 패턴            | RTSP 루프 ↔ HTTP handler asyncio 공유                                              |
| 2026-05-08 | `docs/design/` → `docs/proposals/`    | 윤석 UI/레이아웃 "디자인"과 혼동 방지                                              |
| 2026-05-08 | Jenkins CI/CD 담당: 오윤석            | 팀 역할 분배                                                                       |
| 2026-05-09 | Frontend = **React (Vite + TS)** 확정 | 처음부터 React 결정이었으나 초기 scaffold 에 Streamlit 잔재 있어 정리 PR 로 명시화 |

## 문서 지도

| 목적                         | 파일                                                                                          |
| ---------------------------- | --------------------------------------------------------------------------------------------- |
| 처음 Docker 띄우기           | [docs/first-run.md](first-run.md)                                                             |
| Python 환경 셋업             | [README.md](../README.md)                                                                     |
| Cross-platform 코드 룰       | [README.md §Cross-platform notes](../README.md) / [docs/cross-platform.md](cross-platform.md) |
| 아키텍처 다이어그램          | [docs/architecture.md](architecture.md)                                                       |
| 설계 제안 & ADR              | [docs/proposals/](proposals/) / [docs/adr/](adr/)                                             |
| CI/CD 설계 (Phase 5)         | [docs/proposals/02-cicd-setup.md](proposals/02-cicd-setup.md)                                 |
| Edge load reduction 아이디어 | [docs/proposals/01-edge-load-reduction.md](proposals/01-edge-load-reduction.md)               |
| Pre-commit 훅 흐름           | [docs/pre-commit-workflow.md](pre-commit-workflow.md) (작성 예정)                             |
