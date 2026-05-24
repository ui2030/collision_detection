# CI/CD 파이프라인 설계 및 기록

> 이 문서는 **현재 구축된 내용 + 앞으로 할 것**을 모두 기록한다.
> CI/CD를 처음 보는 팀원도 "왜 이렇게 돼 있나"를 이해할 수 있도록 설명을 붙였다.

> **Jenkins 설정 담당자라면 이 순서로 읽어라:**
> 1. 이 파일 (`02-cicd-setup.md`) — 전체 전략 + 현재 GitHub Actions 구조 파악
> 2. [04-jenkins-infra.md](04-jenkins-infra.md) — Jenkins 서버를 어디서 어떻게 운영할지 결정
> 3. [03-jenkins-migration.md](03-jenkins-migration.md) — 실제 설치 + 설정 단계별 가이드

---

## CI/CD 란?

- **CI (Continuous Integration, 지속적 통합)**: 코드를 push/PR 할 때마다 자동으로 테스트·검사를 돌려서, 망가진 코드가 main에 들어오는 걸 막는 것
- **CD (Continuous Deployment, 지속적 배포)**: main에 머지된 코드를 자동으로 실서버에 올리는 것

이 프로젝트에서는:
- **CI** → GitHub Actions (이미 구축됨)
- **CD** → Jenkins (Phase 5에서 추가 예정)

---

## 현재 상태 (2026-05-08 기준)

| 단계 | 도구 | 상태 |
|------|------|------|
| PR 품질 게이트 (lint/test) | GitHub Actions | ✅ 운영 중 |
| Docker 이미지 빌드 확인 | GitHub Actions | 🔲 추가 예정 |
| 의존성 자동 업데이트 PR | Dependabot | ✅ 운영 중 |
| main 머지 후 실서버 배포 | Jenkins | 🔲 Phase 5 예정 |

---

## GitHub Actions — 현재 구축된 CI

### 파일 위치

```
.github/
└── workflows/
    └── ci.yml       ← PR/push 시 자동 실행
```

### 전체 워크플로우 (`.github/workflows/ci.yml`)

```yaml
name: CI

on:
  push:
    branches: [main]   # main에 직접 push 될 때 (머지 포함)
  pull_request:        # 모든 브랜치의 PR 오픈/업데이트 시

jobs:
  lint-test:
    runs-on: ${{ matrix.os }}   # 아래 matrix에 정의된 OS에서 실행
    strategy:
      fail-fast: false           # 한 OS 실패해도 다른 OS는 계속 실행
      matrix:
        os: [ubuntu-latest, macos-latest, windows-latest]
        python-version: ["3.11"]
    steps:
      - uses: actions/checkout@v6           # 코드를 CI 서버로 가져옴

      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip                         # pip 캐시로 설치 속도 향상

      - name: Install
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"            # dev 그룹만 설치 (ML deps 제외)

      - name: Lint (ruff)
        run: ruff check src tests            # import 정렬, 미사용 변수 등 검사

      - name: Type check (mypy)
        run: mypy src
        continue-on-error: true             # mypy 실패해도 PR 차단 안 함 (경고만)

      - name: Test (pytest)
        run: pytest                          # tests/ 전체 실행
```

### 왜 3개 OS에서 돌리나?

팀이 Mac + Windows 혼용이라, 한 OS에서만 테스트하면 놓치는 버그가 생긴다. 특히:
- `pathlib.Path` 대신 슬래시 하드코딩한 경우 → Windows에서만 실패
- 줄바꿈 CRLF/LF 혼용 → 한쪽에서만 실패

`fail-fast: false` 로 설정해서 Ubuntu가 실패해도 Windows 결과를 같이 볼 수 있다.

### 왜 mypy는 `continue-on-error: true` 인가?

현재 `pyproject.toml` mypy 설정이 `strict = false` 라서 타입 오류가 있어도 PR을 막으면 과하다. 경고 수준으로만 운영하고, 나중에 타입 커버리지가 올라가면 엄격하게 바꿀 예정.

### 트리거 구조

```
PR 오픈 / 업데이트
    → lint-test (ubuntu + mac + windows 병렬)
    → 3개 모두 통과해야 PR 머지 가능 (branch protection)

main push (PR 머지 후)
    → 동일 검사 한 번 더 실행
    → 여기서 실패하면 Slack/이메일 알림 (미설정, 추후 추가)
```

### GitHub Actions 흐름 전체 그림

```
개발자 로컬
    pre-commit (ruff, black, trailing-whitespace, limit-files, ...)
        ↓ 통과하면 커밋
    git push origin feat/...
        ↓
GitHub PR 오픈
        ↓
GitHub Actions 자동 실행
    [ubuntu] lint → mypy → pytest
    [macos]  lint → mypy → pytest   (병렬)
    [windows] lint → mypy → pytest
        ↓ 3개 모두 통과
PR 머지 가능 상태
        ↓ Squash and Merge
main 업데이트
        ↓
GitHub Actions 한 번 더 실행 (main push 트리거)
```

---

## Dependabot — 의존성 자동 업데이트

### 파일 위치

```
.github/
└── dependabot.yml
```

### 설정 내용

```yaml
version: 2
updates:
  - package-ecosystem: "pip"
    directory: "/"
    schedule:
      interval: "weekly"        # 매주 pip 패키지 업데이트 PR 자동 생성
    open-pull-requests-limit: 5 # 동시에 열리는 PR 최대 5개

  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "monthly"       # 매달 actions 버전 업데이트 PR 자동 생성
```

Dependabot이 PR을 자동으로 열어주면, CI가 돌아서 테스트 통과 여부를 확인 후 머지하면 된다. 직접 `pip install --upgrade` 할 필요 없음.

---

## GitHub Actions — 추가 예정 (Docker build 확인)

현재 CI는 Python 코드만 검사한다. Dockerfile이 깨지는 경우를 잡으려면 Docker build 스테이지가 필요하다.

### 추가할 step (기존 `ci.yml` 에 append)

```yaml
      - name: Docker build check
        run: docker compose build
        # Docker Desktop이 GitHub Actions 러너에 기본 설치되어 있음
        # push는 하지 않음 — 빌드가 성공하는지만 확인
```

### 주의사항

- `ubuntu-latest` 에서만 돌리면 충분 (Docker는 Linux 환경이 기준)
- mac/windows matrix에 포함시키면 Docker Desktop 설치 시간이 길어져서 비효율적
- ML deps (`torch`, `ultralytics`) 는 ci.yml에서도 `pip install -e ".[dev]"` 만 설치하므로, Dockerfile 빌드 시 해당 이미지별 deps만 체크됨

---

## Jenkins — 배포 파이프라인 (Phase 5, 미구현)

### 왜 Jenkins인가?

GitHub Actions만으로도 배포까지 가능하다. 하지만:
- 실서버 SSH 키, Docker Hub 인증, 배포 대상 IP 등 시크릿이 많아질수록 GitHub Secrets 관리가 복잡해짐
- Jenkins는 배포 이력, 롤백, 알림을 한 곳에서 관리하기 좋음
- 팀에 Jenkins 경험자가 있어서 선택

### 배포 흐름 (목표)

```
main 머지 완료
    ↓
Jenkins webhook 수신 (GitHub → Jenkins)
    ↓
[checkout] git pull origin main
    ↓
[build] docker compose build
    ↓
[push] Docker Hub에 이미지 push (태그: 커밋 SHA)
    ↓
[deploy] 실서버 SSH 접속 → docker compose pull + up -d
    ↓
[smoke-test] /health 엔드포인트 응답 확인
    ↓
[notify] 배포 성공/실패 알림 (Slack 예정)
```

### Jenkinsfile 위치

```
collision_detection/
└── Jenkinsfile    ← repo 루트에 위치 (Jenkins가 자동 인식)
```

### 시크릿 관리

Jenkins Credentials Store 에 저장 — 절대 코드/설정파일에 하드코딩 금지:

| 시크릿 ID | 종류 | 용도 |
|-----------|------|------|
| `DOCKER_HUB_CREDENTIALS` | Username+Password | Docker Hub 로그인 |
| `DEPLOY_SSH_KEY` | SSH Private Key | 실서버 SSH 접속 |
| `SERVER_HOST` | Secret Text | 배포 대상 서버 주소 |

Jenkinsfile 안에서 참조하는 방법:

```groovy
withCredentials([usernamePassword(credentialsId: 'DOCKER_HUB_CREDENTIALS',
                                   usernameVariable: 'DOCKER_USER',
                                   passwordVariable: 'DOCKER_PASS')]) {
    sh 'docker login -u $DOCKER_USER -p $DOCKER_PASS'
}
```

### 모델 파일 처리

YOLO `.pt` 모델 파일은 Git에 올리지 않는다 (용량 크고 `.gitignore` 처리).
배포 시 별도 다운로드 필요 — 방법은 Phase 3 모델 연결 시 확정:

- **옵션 A**: S3/GCS 버킷 → 배포 스크립트에서 `aws s3 cp` 로 내려받기
- **옵션 B**: Docker 이미지 빌드 시 `ARG MODEL_URL` 로 다운로드 URL 주입

---

## 로컬에서 CI 동일하게 재현하기

> **`make lint` / `make test` 는 CI 도구가 아닙니다** — 그냥 셸 명령 (Makefile target).
> GitHub Actions / Jenkins 가 활성화돼있든 아니든, 누구나 본인 노트북에서 직접
> 실행할 수 있는 **검증 도구**. CI 는 같은 명령을 자동으로 돌려주는 환경일 뿐이고,
> 같은 `make lint` 가 로컬 / GitHub / Jenkins 어디서든 동일하게 동작합니다.
>
> 즉:
> - **CI 비활성화 상태에서도** `make lint` 는 100% 동작 → 푸시 전 본인이 직접 점검 가능.
> - **CI 활성화되면** PR 생성 시 같은 명령을 자동으로 돌려줘서 리뷰어/제출자가 결과만 확인.
>
> 두 경로는 배타적이지 않음 — 보통 **로컬 수동 점검 + CI 자동 점검** 둘 다 사용 (다중 안전망).

GitHub Actions 돌기 전에 (또는 CI 비활성화 상태라면) 로컬에서 미리 검사:

```bash
# 1단계: pre-commit (커밋 전 자동 실행됨, 수동 전체 검사도 가능)
pre-commit run --all-files

# 2단계: lint + test (CI 가 돌리는 것과 동일한 명령 — 어디서든 동작)
make lint      # ruff check src tests + mypy src
make test      # pytest

# 3단계: Docker build 확인 (추가 예정 스테이지)
docker compose build
```

이 세 단계가 로컬에서 다 통과하면 CI 가 있든 없든 PR 자체는 안전하게 머지 가능.

**CI 와 로컬의 차이점**:
- 로컬: 본인 OS / Python 버전에서만 검증
- CI: 여러 OS (ubuntu / macos / windows) × 여러 Python 버전 매트릭스 — 크로스 플랫폼 호환성까지 자동 체크
→ 로컬 통과 ≠ CI 100% 통과 보장. 하지만 90% 이상 잡힘.

---

## Phase 5 남은 작업

GitHub Actions CI는 이미 `.github/workflows/ci.yml` 로 운영 중. 남은 것:

1. `ci.yml` 에 Docker build 스테이지 추가 (`docker compose build` step)
2. GitHub branch protection rule 확인 (CI 통과 필수로 설정됐는지)
3. Jenkins 서버 구축 → [04-jenkins-infra.md](04-jenkins-infra.md) 참고
4. `feat/jenkinsfile` 브랜치 → `Jenkinsfile` 작성 → PR → 머지
5. GitHub webhook → Jenkins 연결
6. 첫 배포 테스트

상세 단계별 가이드: [03-jenkins-migration.md](03-jenkins-migration.md)

---

## 구현 이력 및 남은 작업

| 날짜 | 작업 | 상태 |
|------|------|------|
| 2026-05-08 이전 | `.github/workflows/ci.yml` 초기 구축 (lint/test, 3 OS 매트릭스) | ✅ 완료 |
| 2026-05-08 이전 | `dependabot.yml` 설정 (pip weekly, actions monthly) | ✅ 완료 |
| Phase 5 | `ci.yml` 에 Docker build 스테이지 추가 | 🔲 예정 |
| Phase 5 | GitHub branch protection rule 확인/강화 | 🔲 예정 |
| Phase 5 | `Jenkinsfile` 작성 + Jenkins 서버 연결 | 🔲 예정 |
| Phase 5 | 배포 smoke-test 자동화 | 🔲 예정 |
| Phase 5 | Slack 배포 알림 연결 | 🔲 예정 |

---

## 참고

- GitHub Actions 공식 문서: <https://docs.github.com/en/actions>
- Jenkins Pipeline 문법: <https://www.jenkins.io/doc/book/pipeline/syntax/>
- Dependabot 설정: <https://docs.github.com/en/code-security/dependabot>
- 이 프로젝트 Git 전략: [docs/git-strategy.md](../git-strategy.md)
- 현재 CI 파일: [.github/workflows/ci.yml](../../.github/workflows/ci.yml)
- Jenkins 마이그레이션 가이드 (CI/CD 담당자용): [03-jenkins-migration.md](03-jenkins-migration.md)
- Jenkins 서버 인프라 전략: [04-jenkins-infra.md](04-jenkins-infra.md)
