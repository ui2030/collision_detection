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

## 브랜치 단위 정하는 법

가장 흔한 실수: **파일 단위로 브랜치를 나눈다.** 잦아져서 피곤해진다.
정답: **목적(goal) 단위로 나눈다.**

### 판단 기준 한 줄

> "이 브랜치를 PR 1개로 깔끔하게 설명할 수 있나?"
> - Yes → 적당한 크기
> - No (목적이 2개 이상) → 분리

### 좋은 패턴 / 나쁜 패턴

| 나쁨 (파일 단위) | 좋음 (목적 단위) |
|------------------|-----------------|
| `docs/status-md` | `docs/onboarding-restructure` (STATUS + first-run + CLAUDE.md 등 묶음) |
| `docs/cicd-02` | `docs/cicd-setup` (02 + 03 + 04 + git-strategy 묶음) |
| `feat/api-route` + `feat/api-schema` | `feat/user-api` (라우트 + 스키마 + 테스트 묶음) |

### 분리해야 하는 신호

- 브랜치 이름 짓는 게 막힘 ("이게 뭔 목적이지?")
- PR 설명을 한 문장으로 못 씀
- 리뷰어가 "이 PR이 너무 많은 걸 한다"고 할 것 같음
- 하나가 실패해도 나머지는 main에 넣고 싶음
- **다른 종류의 파일이 들어감** (문서 브랜치에 코드 추가 등)

### 한 브랜치에 묶어도 되는 신호

- 모든 변경이 같은 PR 본문 한 줄로 설명 가능
- 파일 수와 무관하게 "한 가지 일"
- 변경끼리 의존성 있음 (A 없이 B 못 머지)

### 이번 프로젝트 실제 사례 (2026-05-08)

| 브랜치 | 판단 |
|--------|------|
| `docs/onboarding-restructure` (STATUS + first-run + CLAUDE.md + git-strategy + Jenkins 가이드 묶음) | OK — 모두 "온보딩 문서 정리" 목적 |
| 같은 브랜치에 `Jenkinsfile` 추가 시도 | NO — 코드라서 목적 다름. `feat/jenkins-pipeline` 별도 |
| 파일 1개당 브랜치 1개 | NO — 5번 똑같은 push/PR 의식 반복 = 비효율 |

---

## PR 빈도가 너무 잦을 때

브랜치 → push → PR → 머지 사이클이 너무 잦으면 피곤하고 의식만 늘어난다. 줄이는 방법:

| 방법 | 언제 쓰나 |
|------|----------|
| **PR 단위 키우기** | 관련 커밋 5~10개 모아도 OK. 매 커밋마다 push 불필요 |
| **로컬 커밋만 누적** | 푸시는 "리뷰 받을 준비됐을 때". 며칠 안 push해도 안전 (`git reflog`로 복구 가능) |
| **Draft PR** | push되지만 "아직 리뷰 안 해도 됨" 명시. CI 도는 동안 작업 계속 |
| **PR 여러 개 동시 진행** | 하루치 모아서 저녁에 PR 2~3개 한 번에 만들기 |
| **셀프 머지 즉시** | CI 통과 + 본인 작업이면 리뷰 대기 없이 squash merge |

### 케이스별 대응

**커밋 너무 많이 쌓임 (예: 20개+)**
- 사실 목적 2~3개 섞임 → `git cherry-pick` 으로 PR 쪼개기
- 진짜 한 목적이지만 양 큼 → PR 본문에 영역별 섹션 나눠 설명
- 중간 단계가 의미 있음 → "1차 PR" 부터 머지 (예: scaffold만 먼저)
- **황금 기준**: 500줄 / 파일 20개 넘기 시작하면 분리 신호

**커밋 적은데 더 작업 남음**
- Draft PR 권장 — push해서 백업 + CI 검증, 머지 압박은 없음
- 아니면 그냥 push만 하고 PR은 완성 후 만들기
- 며칠 안에 끝날 거면 로컬에만 두기 (단 노트북 망가지면 위험)

### 3축 판단

```
PR 한 개의 적절성 = (목적 통일성) × (크기) × (리뷰 받을 준비)
```

- 목적 안 통일 → 분리
- 너무 큼 → 분리
- 미완성 → Draft PR 또는 push 보류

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
