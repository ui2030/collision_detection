# Git 협업 전략

> 실무 표준 기반 trunk-based 워크플로우.
> CI/CD 친화적이며, squash merge로 선형 히스토리를 유지한다.
> 원본 초안: `gitconvention.txt` (2026-05-08 기준으로 이 파일로 정리)

---

## 전략 요약

| 레이어 | 전략 | 이유 |
|--------|------|------|
| Branching | Trunk-based (`main` + 단명 feature 브랜치) | 빠른 통합, 충돌 최소화, CI/CD 표준 |
| Merge | Squash and Merge | PR 1개 = 커밋 1개 → 깔끔한 히스토리, 쉬운 revert |
| Rebase | 로컬에서 `git rebase origin/main` | 머지 전 최신 main 따라잡기 (선형 히스토리) |
| 커밋/PR 컨벤션 | Conventional Commits | 변경 성격 명확화, 자동화 도구 호환 |
| Branch Naming | `<type>/<짧은-설명>` | 예: `feat/rtsp-loop`, `fix/iqr-nan` |
| PR 정책 | 작게 + 1명 이상 리뷰 + CI 통과 | 1~3일 내 머지 가능한 크기 유지 |

---

## 브랜치 네이밍

```
<type>/<짧은-설명>
```

| Type | 용도 | 예시 |
|------|------|------|
| `feat` | 새 기능 | `feat/mjpeg-stream` |
| `fix` | 버그 수정 | `fix/rtsp-reconnect` |
| `refactor` | 리팩터링 | `refactor/frame-slot` |
| `docs` | 문서 | `docs/onboarding-restructure` |
| `chore` | 설정/의존성 | `chore/numpy-upgrade` |
| `test` | 테스트 추가 | `test/inference-smoke` |
| `exp` | 실험/탐색 | `exp/deepsort-baseline` |

규칙: **소문자 + 하이픈**만. 언더스코어, 대문자, 슬래시 2개 이상 금지.

---

## 커밋 컨벤션 (Conventional Commits)

```
<type>: <변경 내용 요약 (50자 이내)>
```

예시:

```
feat: MJPEG 스트림 endpoint 추가 (GET /stream.mjpg)
fix: RTSP 재연결 루프 누락 수정
refactor: FrameSlot 단일 슬롯 패턴으로 리팩터링
chore: opencv-python 4.13으로 업그레이드
docs: first-run.md 신규 — Docker 첫 실행 가이드
test: inference /health 스모크 테스트 추가
```

> PR 제목 = squash 후 main 커밋 메시지 → **PR 제목도 같은 형식**으로 작성.

pre-commit의 `conventional-pre-commit` 훅이 형식을 자동 검사한다. 형식 틀리면 커밋 거부됨.

---

## 작업 플로우

### 1단계 — 로컬 작업

```bash
# main에서 브랜치 시작
git checkout main
git pull origin main
git checkout -b feat/some-feature

# ... 작업 + 커밋 (여러 번 해도 됨, squash되니까) ...

# main이 변경됐으면 따라잡기
git fetch origin
git rebase origin/main

git push origin feat/some-feature
```

### 2단계 — PR 오픈

- GitHub에서 PR 생성 → CI 자동 실행
- 팀원 1명 이상 리뷰
- 리뷰 반영 → 같은 브랜치에 커밋 + push → PR 자동 업데이트

### 3단계 — 머지

- GitHub **"Squash and merge"** 버튼 클릭
- PR의 모든 커밋 → main 커밋 1개로 합쳐짐
- PR 제목이 곧 커밋 메시지

### 4단계 — 머지 후 정리

```bash
git checkout main
git pull origin main
git branch -d feat/some-feature     # 로컬 브랜치 삭제
# 원격 브랜치: GitHub Settings "Automatically delete head branches" 설정 시 자동 삭제
```

> 머지된 브랜치를 재사용하면 squash 특성상 충돌이 발생한다. 다음 작업은 반드시 main에서 새 브랜치를 딴다.

---

## PR 작성 가이드

**원칙**

- 1 PR = 1 목적
- 500줄 이내, 파일 20개 이내, 1~3일 내 머지 가능한 크기

**본문 템플릿**

```markdown
## What
- 무엇을 바꿨는가

## Why
- 왜 바꿨는가 (배경/문제)

## How to test
- 검증 방법 / 재현 절차

## Related
- Closes #이슈번호
```

---

## GitHub 레포 권장 설정

| 설정 | 값 | 이유 |
|------|-----|------|
| Default branch | `main` | — |
| Require PR before merging | On | main 직접 push 차단 |
| Require status checks (CI) | On | 테스트 통과 강제 |
| Require 1 approval | On | 코드 리뷰 강제 |
| Allow squash merging only | On | 머지 방식 통일 |
| Automatically delete head branches | On | 머지 후 브랜치 자동 정리 |

Settings → Branches → Add branch ruleset 에서 설정.

---

## 금지사항

- `main` 직접 push
- `main` force push
- 리뷰 없는 셀프 머지 (긴급 hotfix 제외)
- `--no-verify` 로 pre-commit 우회
- 500줄 이상의 거대 PR
- 머지된 브랜치 재사용

---

## 채택 근거

- **Trunk-based**: CI/CD 표준. Git Flow보다 통합 주기 짧아 충돌 최소화.
- **Squash Merge**: 선형 히스토리 유지, `git revert`로 PR 단위 롤백 가능.
- **Conventional Commits**: 변경 성격이 커밋 제목만 봐도 명확. pre-commit 자동 검사.

---

## 관련 파일

- pre-commit 훅 설정: [.pre-commit-config.yaml](../.pre-commit-config.yaml)
- CI 워크플로우: [.github/workflows/ci.yml](../.github/workflows/ci.yml)
- Claude Code 작업 가이드: [CLAUDE.md](../CLAUDE.md) `## Git 협업 전략`
