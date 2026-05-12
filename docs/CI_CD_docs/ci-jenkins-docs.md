# Jenkins CI 운영 문서

## 1. 문서 목적

이 문서는 지게차 충돌방지 프로젝트의 Jenkins 기반 CI 구조를 설명합니다.

현재 프로젝트는 로컬 Docker 환경에서 Jenkins를 실행하지만, 이후 EC2 서버 환경으로 Jenkins를 이동하는 것을 전제로 구성합니다.

## 2. 현재 CI 구성 요약

현재 CI는 Jenkins Multibranch Pipeline을 사용합니다.

목표는 `main` 브랜치에 병합되기 전에 애플리케이션이 최소 실행 가능한 상태인지 자동 검증하는 것입니다.

현재 CI에서 검증하는 범위입니다.

```text
1. GitHub push 또는 PR 변경 감지.
2. Jenkins Multibranch Pipeline 자동 실행.
3. Docker Compose 설정 검증.
4. Python smoke test 실행.
5. frontend, backend, inference 이미지 빌드.
6. backend, inference 컨테이너 실행.
7. health check 확인.
8. 실행된 앱 컨테이너와 임시 이미지 정리.
```

현재는 프론트엔드, 백엔드, 추론 로직이 초기 개발 단계이므로 복잡한 테스트는 아직 활성화하지 않습니다.

## 3. 파일 역할

### Jenkinsfile

Jenkins가 실행할 CI 파이프라인을 정의합니다.

현재 실행 흐름입니다.

```text
Checkout
Branch Info
Docker Compose Config Check
Python Smoke Test
Build App Images
Start App Services
Backend Health Check
Inference Health Check
Cleanup
```

### docker-compose.yml

애플리케이션 기본 실행 환경입니다.

관리 대상 서비스입니다.

```text
frontend
backend
inference
```

Jenkins 서비스는 이 파일에 두지 않습니다.

### docker-compose.ci.yml

Jenkins CI 실행 시 `docker-compose.yml` 위에 덮어쓰는 CI 전용 override 파일입니다.

이 파일은 단독 실행용이 아닙니다.

항상 아래처럼 기본 compose와 함께 사용합니다.

```powershell
docker compose -f docker-compose.yml -f docker-compose.ci.yml config
```

주요 목적입니다.

```text
1. 로컬 개발 포트와 CI 실행 포트 충돌 방지.
2. CI에서만 필요한 실행 조건 분리.
3. 이후 EC2 Jenkins 환경으로 이동할 때 수정 범위 축소.
```

### docker-compose.jenkins.yml

Jenkins 서버 실행 전용 Compose 파일입니다.

Jenkins 실행 명령입니다.

```powershell
docker compose -f docker-compose.jenkins.yml up -d jenkins
```

Jenkins 중지 명령입니다.

```powershell
docker compose -f docker-compose.jenkins.yml stop jenkins
```

### jenkins/Dockerfile

Jenkins 컨테이너 안에서 Docker CLI와 Docker Compose를 사용할 수 있도록 구성한 이미지입니다.

Jenkins 컨테이너는 Docker socket을 통해 host Docker daemon에 명령을 전달합니다.

## 4. 자주 쓰는 명령어

### 앱 개발 환경 실행

```powershell
docker compose up -d
```

이 명령은 기본적으로 `docker-compose.yml`과 `docker-compose.override.yml`을 읽습니다.

Jenkins는 실행되지 않습니다.

### Jenkins 실행

```powershell
docker compose -f docker-compose.jenkins.yml up -d jenkins
```

### Jenkins 접속

```text
http://localhost:18080
```

### ngrok(로컬 서버) 접속 - 로컬에서 서버를 열어놨을 시

```text
https://subprime-undertook-carbon.ngrok-free.dev
```

### CI compose 설정 검증

```powershell
docker compose -f docker-compose.yml -f docker-compose.ci.yml config
```

### Jenkins compose 설정 검증

```powershell
docker compose -f docker-compose.jenkins.yml config
```

### 현재 기본 앱 서비스 목록 확인

```powershell
docker compose config --services
```

여기에 `jenkins`가 나오면 분리가 잘못된 것입니다.

## 5. Jenkinsfile에서 앱 서비스만 빌드하는 이유

Jenkinsfile의 빌드 단계는 아래처럼 애플리케이션 서비스만 대상으로 합니다.

```groovy
sh 'docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} build frontend backend inference'
```

이유는 Jenkins가 CI를 실행하는 도구이고, CI 검증 대상은 애플리케이션이기 때문입니다.

```text
Jenkins
→ CI를 실행하는 서버.

frontend, backend, inference
→ CI가 검증해야 하는 애플리케이션.
```

Jenkins 이미지 자체는 아래 명령으로 별도 관리합니다.

```powershell
docker compose -f docker-compose.jenkins.yml build jenkins
```

## 6. PR에서 Jenkins 체크를 확인한다는 의미

PR에서 Jenkins 체크가 보인다는 것은 GitHub PR 화면에 Jenkins 빌드 결과가 표시된다는 뜻입니다.

정상적인 흐름입니다.

```text
1. feature 브랜치에서 PR 생성.
2. GitHub webhook이 Jenkins를 호출.
3. Jenkins가 해당 브랜치 또는 PR 빌드 실행.
4. Jenkins 빌드 결과가 GitHub PR의 Checks 영역에 표시.
5. 성공하면 초록색 체크 표시.
6. 실패하면 빨간색 X 표시.
```

PR 화면에서 확인하는 위치입니다.

```text
GitHub PR 화면
→ Conversation 탭 하단
→ Checks 또는 All checks 영역
```

또는 다음 위치에서도 확인할 수 있습니다.

```text
GitHub PR 화면
→ Checks 탭
```

이 체크가 보여야 branch protection에서 `Require status checks to pass before merging`에 Jenkins 체크를 필수 조건으로 걸 수 있습니다.

## 7. Private repository에서 주의할 점

GitHub Free의 private repository에서는 branch protection 또는 required status check 사용이 계정과 저장소 소유 형태에 따라 제한될 수 있습니다.

가능 여부가 불확실하면 아래를 확인합니다.

```text
Repository Settings
→ Branches
→ Branch protection rules
→ main rule
→ Require status checks to pass before merging 항목 사용 가능 여부 확인
```

Jenkins가 빌드는 되는데 PR에 체크가 안 보이는 경우에는 아래를 확인합니다.

```text
1. Jenkins가 GitHub에 build status를 보고할 권한이 있는지 확인.
2. Jenkins GitHub credential이 private repository에 접근 가능한지 확인.
3. GitHub Branch Source Plugin 또는 Checks 관련 플러그인이 설치되어 있는지 확인.
4. Multibranch Pipeline이 PR discovery를 활성화했는지 확인.
5. 해당 체크가 최근 7일 안에 실행된 적이 있는지 확인.
```

## 8. Branch protection 권장 설정

`main` 브랜치에는 아래 규칙을 권장합니다.

```text
Require a pull request before merging.
Require approvals 1명 이상.
Require status checks to pass before merging.
Require branches to be up to date before merging.
Allow squash merging only.
Auto-delete head branches.
```

## 9. 현재 단계에서 활성화하지 않는 CI 항목

현재 프로젝트는 초기 단계이므로 아래 항목은 아직 주석 상태로 둡니다.

```text
Frontend Lint and Build.
Python Lint.
Frontend Health Check.
E2E Test.
Model Performance Test.
```

활성화 시점입니다.

```text
프론트 구조 확정 후.
→ Frontend Lint and Build 활성화.

백엔드 API 명세 확정 후.
→ FastAPI pytest 확장.

추론 위험도 계산 로직 확정 후.
→ risk score, TTC, bbox 변환 단위 테스트 추가.

샘플 영상과 모델 파일 기반 테스트가 필요할 때.
→ 일반 PR CI가 아니라 별도 수동 Jenkins Job 또는 nightly job으로 분리.
```

## 10. EC2 이동 시 변경 포인트

로컬에서 CI가 안정화되면 EC2로 Jenkins를 이동합니다.

이동 시 작업입니다.

```text
1. EC2에 Docker 설치.
2. EC2에 docker-compose.jenkins.yml 배치.
3. Jenkins 컨테이너 실행.
4. GitHub webhook URL을 EC2 Jenkins 주소로 변경.
5. Jenkins credential 재등록.
6. Multibranch Pipeline 재설정 또는 JCasC 도입.
7. PR 생성 시 Jenkins 체크 표시 확인.
```

## 11. 검증 체크리스트

CI 관련 파일을 수정한 뒤 아래 명령을 실행합니다.

```powershell
docker compose -f docker-compose.yml config
docker compose -f docker-compose.yml -f docker-compose.ci.yml config
docker compose -f docker-compose.jenkins.yml config
```

Jenkins 자동 실행 확인입니다.

```text
1. feature 브랜치에 commit push.
2. Jenkins Multibranch Pipeline 자동 실행 확인.
3. Console Output에서 최신 commit hash 확인.
4. GitHub PR Checks 영역에 Jenkins 결과 표시 확인.
```

## 12. 문제 발생 시 확인 순서

### Jenkins가 자동 실행되지 않을 때

```text
1. GitHub Webhook Recent Deliveries 확인.
2. Jenkins URL이 외부에서 접근 가능한지 확인.
3. Jenkins Multibranch Pipeline Scan Log 확인.
4. Jenkins credential 권한 확인.
```

### PR에 Jenkins 체크가 보이지 않을 때

```text
1. Jenkins 빌드는 실행됐는지 확인.
2. Jenkins가 GitHub에 상태를 보고하는 플러그인과 credential이 있는지 확인.
3. PR discovery가 켜져 있는지 확인.
4. GitHub branch protection에서 선택 가능한 status check 목록을 확인.
5. 최근 7일 내 해당 체크가 실행됐는지 확인.
```

### CI에서 포트 충돌이 날 때

```text
1. docker-compose.ci.yml 포트 확인.
2. Jenkinsfile의 FRONTEND_PORT, BACKEND_PORT, INFERENCE_PORT 확인.
3. docker compose -f docker-compose.yml -f docker-compose.ci.yml config 결과 확인.
```

## 13. 현재 CI 상태 요약

현재 CI는 로컬 Jenkins 기반이지만, 현업형 구조를 따라가기 위해 실행 환경을 분리했습니다.

```text
앱 실행 환경.
→ docker-compose.yml.

CI 실행 조건.
→ docker-compose.ci.yml.

Jenkins 실행 환경.
→ docker-compose.jenkins.yml.

CI 절차.
→ Jenkinsfile.
```

현재 목표는 CD가 아니라 CI 안정화입니다.

다음 목표는 PR에서 Jenkins 체크가 표시되게 만들고, main branch protection에서 Jenkins 체크 통과를 병합 조건으로 설정하는 것입니다.
