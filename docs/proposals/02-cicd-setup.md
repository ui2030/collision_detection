# 설계 노트: Phase 5 CI/CD 파이프라인

> **Phase**: 5 (Phase 4 Streamlit 완료 후 진행)
> **상태**: 설계 단계 — 구현 전

## 배경

현재 코드 변경 → 수동 테스트 → 수동 배포 흐름이다. 팀이 늘어날수록 다음 문제가 생긴다:

- 누가 언제 뭘 배포했는지 추적 불가
- main에 머지되는 코드의 품질 보장 없음
- 모델 파일 포함 배포를 누가 어떻게 해야 할지 기준 없음

Phase 5에서 두 단계로 해결한다:
1. **GitHub Actions** — PR 열릴 때마다 자동 품질 검사 (lint/test/build)
2. **Jenkins** — main 머지 후 실제 서버 배포

## 역할 분리 이유

| 도구 | 역할 | 이유 |
|------|------|------|
| GitHub Actions | PR 품질 게이트 | GitHub 네이티브, 설정 간단, public repo 무료 |
| Jenkins | 배포 파이프라인 | 실서버 접근, 시크릿 관리, 더 복잡한 스테이지 필요 |

GitHub Actions만으로도 배포까지 가능하지만, 실서버 SSH/도커 레지스트리 시크릿이 많아지면 Jenkins가 관리하기 편함. 지금은 GitHub Actions 먼저 구축하고 Jenkins는 배포 단계에서 추가.

## GitHub Actions — PR 검사 (1단계)

파일 위치: `.github/workflows/ci.yml`

```yaml
# 트리거: PR 오픈/업데이트 시
on:
  pull_request:
    branches: [main]
```

스테이지 순서:

```
[lint] ruff + black --check
    ↓
[type-check] mypy src/
    ↓
[test] pytest (--cov=src)
    ↓
[build] docker compose build (이미지 빌드만, push 안 함)
```

- `make lint` → `make test` → `docker compose build` 순서로 실행
- 실패 시 PR 머지 차단 (branch protection rule 설정 필요)
- 시크릿: GitHub Actions 기본 `GITHUB_TOKEN` 만 사용 (별도 시크릿 불필요)

## Jenkins — 배포 파이프라인 (2단계)

파일 위치: `Jenkinsfile` (repo 루트)

```
main 머지 이벤트
    ↓
[checkout] git pull origin main
    ↓
[build] docker compose build
    ↓
[push] Docker Hub 또는 사설 레지스트리에 이미지 push
    ↓
[deploy] 실서버 SSH → docker compose pull + up -d
    ↓
[smoke-test] /health 엔드포인트 확인
    ↓
[notify] Slack 또는 이메일 알림
```

### 시크릿 관리

Jenkins Credentials Store 사용 (절대 코드에 하드코딩 금지):

| 시크릿 이름 | 용도 |
|------------|------|
| `DOCKER_HUB_CREDENTIALS` | Docker Hub 로그인 |
| `DEPLOY_SSH_KEY` | 실서버 SSH 키 |
| `SERVER_HOST` | 배포 대상 서버 주소 |

Jenkinsfile 안에서:
```groovy
withCredentials([usernamePassword(credentialsId: 'DOCKER_HUB_CREDENTIALS', ...)]) {
    sh 'docker login ...'
}
```

### 모델 파일 처리

YOLO 모델 `.pt` 파일은 Git에 올리지 않는다 (`.gitignore`).
배포 시 별도 처리:

- **옵션 A**: S3/GCS 버킷 → 배포 스크립트에서 `aws s3 cp` 로 내려받기
- **옵션 B**: Docker 이미지 빌드 시 ARG로 다운로드 URL 전달
- **결정 시점**: Phase 3 모델 연결 때 확정 예정

## 로컬 CI 시뮬레이션

Jenkins/Actions 없이 로컬에서 같은 검사 실행:

```bash
# GitHub Actions와 동일한 순서
make lint
make test
docker compose build
```

pre-commit도 같이 돌리면 커밋 전 완전 검사:
```bash
pre-commit run --all-files
make lint
make test
```

## 구현 순서 (Phase 5 킥오프 시)

1. `feat/github-actions-ci` 브랜치 생성
2. `.github/workflows/ci.yml` 작성 → PR
3. GitHub branch protection rule 설정 (CI 통과 필수)
4. `feat/jenkinsfile` 브랜치 생성
5. `Jenkinsfile` 작성 → Jenkins 서버 연결
6. 첫 배포 테스트

## 참고

- GitHub Actions 공식 문서: <https://docs.github.com/en/actions>
- Jenkins Pipeline 문법: <https://www.jenkins.io/doc/book/pipeline/syntax/>
- 이 프로젝트 Git 전략: [CLAUDE.md](../../CLAUDE.md) `## Git 협업 전략`
