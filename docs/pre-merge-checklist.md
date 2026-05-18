# 통합 PR 머지 전 체크리스트

> 큰 변경(서비스 통합, 모델 도입, 인프라 재구성 등) PR 머지 직전 확인 사항.
> 작은 docs PR / 단순 fix PR 에는 과한 항목이 많으니 선별 적용.
>
> 초안 적용 PR: `feat/phase3-yolo-deepsort-wireup` (YOLO+BoT-SORT 실추론 연결)
> 향후 Phase 4 (다중 카메라), Phase 5 (실 RTSP), Phase 6 (배치 분석) 통합 PR 에도 재사용.

## A. 환경 / 포팅성

- [ ] Windows 절대경로 모두 제거 (`C:\...`, `D:\...`)
- [ ] `pathlib.Path` 사용 (`/` 슬래시 하드코딩 X)
- [ ] 모델/설정 경로는 환경변수 또는 `Path(__file__).parent` 기반 (이식성)
- [ ] LF 줄바꿈 (pre-commit 자동 처리되니 보통 신경 X)
- [ ] PyTorch 디바이스: `cuda`/`mps`/`cpu` 자동 분기 (README "Cross-platform notes" §2 의 `get_device()` 템플릿 참고)
- [ ] 한쪽 OS (Mac 만 / Windows 만) 에서만 동작하는 코드 금지

## B. 의존성

- [ ] `pyproject.toml` 의 적절한 그룹에 deps 추가 (`[inference]` / `[backend]` / `[dev]`)
- [ ] 새 라이브러리 도입 시 **사유 문서** (`docs/proposals/`) 작성
- [ ] inference / backend Dockerfile 빌드 성공 (`docker compose build`)
- [ ] 빌드 후 컨테이너 import 에러 없음 — 예: `docker compose run inference python -c "from server import app"`
- [ ] CPU 빌드 기준 — GPU 가정 코드 있으면 fallback 처리

## C. 스키마 정합성 (3-way mirror)

`DetectionFrame` 관련 타입은 **세 곳에 동시에 정의**돼 있다. 한쪽 바꾸면 셋 다 갱신.

- [ ] `services/backend/schemas.py` (Pydantic, source of truth)
- [ ] `services/inference/schemas.py` (backend 미러)
- [ ] `services/frontend/src/types/detection.ts` (TS 미러)
- [ ] 세 곳 변경 시 PR 본문에 명시
- [ ] `docs/communication-interfaces.md` 갱신 (스키마 표 일치)

## D. 기존 동작 호환

- [ ] **Dummy 모드 여전히 동작** — `USE_REAL_INFERENCE` 미설정(기본 false) 시 inference 가 dummy 트랙 생성 → backend fan-out 정상 동작
- [ ] 기존 frontend overlay 가 새 출력으로 깨지지 않음
- [ ] **DB 마이그레이션 필요한가?** schema 변경 시 PR 본문에 명시 + 마이그레이션 스크립트 포함
- [ ] **하위 호환** — 기존 PR/PR 머지된 환경에서도 새 코드 띄울 수 있나? (env var 누락 시 기본값으로 동작)

## E. 실행 검증

- [ ] `docker compose up` 으로 전체 스택 기동 성공
- [ ] mock-camera + inference 연결 후 `DetectionFrame` push 정상 (`docker compose logs inference`)
- [ ] frontend 에서 트랙 박스 / 위험도 표시
- [ ] 영상 1분 이상 돌려 메모리 누수 없음 (`docker stats` 모니터링)
- [ ] 모델/설정 없이 기동 시 **명확한 에러** (`FileNotFoundError` 메시지에 해결 방법 포함)
- [ ] 실 RTSP 환경 (Seungbo 영상 / 실 카메라) 도 가능하면 검증

## F. 문서

- [ ] `docs/architecture.md` 의 해당 서비스 설명이 새 구조 반영
- [ ] 환경변수 추가 시 README 또는 `.env.example` 갱신
- [ ] **알고리즘 선택 (모델 / 추적기 / 임계값) 변경 시 사유 문서** — `docs/proposals/` 또는 ADR
- [ ] CHANGELOG.md 의 `[Unreleased]` 섹션 갱신 (사용자 영향 있는 변경만)

## G. 코드 품질

- [ ] `make lint` 통과 (ruff + mypy)
- [ ] `make test` 통과
- [ ] 새 함수에 docstring (특히 `services/` 안의 공개 함수)
- [ ] 매직 넘버는 상수로 분리 + 주석으로 이유 설명

## H. 머지 직후 (PR 머지자 책임)

- [ ] **Squash and Merge** 선택 (Regular merge / Rebase 금지 — 팀 규칙)
- [ ] PR 제목이 Conventional Commits 형식 (`type(scope): subject`)
- [ ] 원격 브랜치 자동 삭제 (GitHub 설정) 또는 수동 삭제
- [ ] `docs/STATUS.md` 의 해당 Phase 항목 갱신
- [ ] 머지된 후 main 에 squash 커밋 1개만 생긴 거 확인 (`git log --oneline -3`)

## 사용 방법

새 통합 PR 만들 때:
1. 이 파일 복사해서 PR 본문 안에 붙여넣기
2. 해당 안 되는 항목은 ~~취소선~~ 처리하거나 N/A 명시
3. 모든 체크박스 확인된 후 머지

추가하면 좋은 카테고리가 생기면 이 파일 갱신하는 PR 작성.
