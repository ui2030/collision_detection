# Jenkins 마이그레이션 가이드

> 이 문서는 **CI/CD 담당자**가 읽는 것을 기준으로 작성했다.
> 현재 GitHub Actions로 CI(테스트/린트)가 돌고 있고,
> 여기서 Jenkins를 추가해 **배포 자동화(CD)**까지 완성하는 게 목표다.

---

## 먼저 읽어야 할 파일

1. [docs/proposals/02-cicd-setup.md](02-cicd-setup.md) — 전체 CI/CD 전략 및 현재 GitHub Actions 구조 설명
2. [docs/proposals/04-jenkins-infra.md](04-jenkins-infra.md) — Jenkins 서버를 어디서 어떻게 운영할지 인프라 전략
3. [.github/workflows/ci.yml](../../.github/workflows/ci.yml) — 현재 GitHub Actions 파일 (이걸 건드리지 않고 Jenkins를 추가함)

---

## 현재 상태 요약

```
지금:
  PR → GitHub Actions (lint/test) → 머지 → 끝 (배포 없음)

목표:
  PR → GitHub Actions (lint/test) → 머지 → Jenkins (build/push/deploy) → 실서버 반영
```

GitHub Actions와 Jenkins는 **역할이 다르므로 대체가 아니라 추가**다.
GitHub Actions는 그대로 두고, Jenkins는 머지 후 배포만 담당한다.

---

## 전체 작업 순서

| 단계 | 작업 | 위치 |
|------|------|------|
| 1 | Jenkins 서버 설치 | 서버 (EC2 or 로컬) |
| 2 | Jenkins 플러그인 설치 | Jenkins 웹 UI |
| 3 | GitHub → Jenkins webhook 연결 | GitHub 설정 + Jenkins 설정 |
| 4 | `Jenkinsfile` 작성 | 이 repo (`Jenkinsfile`) |
| 5 | Jenkins Credentials 등록 | Jenkins 웹 UI |
| 6 | Jenkins Pipeline Job 생성 | Jenkins 웹 UI |
| 7 | 첫 실행 테스트 | Jenkins 웹 UI |

---

## 1단계: Jenkins 서버 설치

서버 선택은 [04-jenkins-infra.md](04-jenkins-infra.md) 를 먼저 읽어라. 여기서는 Ubuntu 기준으로 설명.

```bash
# Ubuntu 22.04 기준
sudo apt update
sudo apt install -y openjdk-17-jdk

# Jenkins 공식 저장소 추가
curl -fsSL https://pkg.jenkins.io/debian/jenkins.io-2023.key | sudo tee \
    /usr/share/keyrings/jenkins-keyring.asc > /dev/null
echo deb [signed-by=/usr/share/keyrings/jenkins-keyring.asc] \
    https://pkg.jenkins.io/debian binary/ | sudo tee \
    /etc/apt/sources.list.d/jenkins.list > /dev/null

sudo apt update
sudo apt install -y jenkins

# 서비스 시작
sudo systemctl start jenkins
sudo systemctl enable jenkins    # 서버 재시작 시 자동 실행
```

초기 비밀번호 확인:
```bash
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
```

브라우저에서 `http://<서버IP>:8080` 접속 → 위 비밀번호 입력 → 초기 설정 마법사 진행.

**Docker도 Jenkins가 사용할 수 있게 설정:**
```bash
sudo apt install -y docker.io
sudo usermod -aG docker jenkins    # jenkins 계정에 docker 권한 부여
sudo systemctl restart jenkins
```

---

## 2단계: Jenkins 플러그인 설치

Jenkins 웹 UI → **Manage Jenkins → Plugins → Available plugins** 에서 설치:

| 플러그인 | 용도 |
|---------|------|
| `Git` | Git repo 체크아웃 |
| `GitHub Integration` | GitHub webhook 수신 |
| `Pipeline` | `Jenkinsfile` 기반 파이프라인 |
| `Docker Pipeline` | Jenkinsfile에서 `docker.build()` 사용 |
| `Credentials Binding` | 시크릿을 환경변수로 주입 |
| `SSH Agent` | 실서버 SSH 배포 |

설치 후 Jenkins 재시작.

---

## 3단계: GitHub → Jenkins Webhook 연결

### Jenkins 쪽 설정

1. Jenkins 웹 UI → **Manage Jenkins → Security**
2. "GitHub Hook trigger for GITScm polling" 체크 확인
3. Jenkins URL을 외부에서 접근 가능하게 설정 (EC2라면 보안 그룹 8080 포트 열기)

### GitHub 쪽 설정

1. `collision_detection` repo → **Settings → Webhooks → Add webhook**
2. Payload URL: `http://<Jenkins서버IP>:8080/github-webhook/`
3. Content type: `application/json`
4. 트리거: "Just the push event" 또는 "Send me everything"
5. **Active** 체크 → Add webhook

> **중요**: Jenkins 서버가 공인 IP가 있어야 GitHub에서 webhook을 쏠 수 있다.
> 로컬 개발 서버라면 `ngrok` 으로 임시 터널을 뚫거나, 나중에 EC2로 이전.

---

## 4단계: `Jenkinsfile` 작성

이 파일을 **repo 루트**에 `Jenkinsfile` 이름으로 생성한다. Jenkins가 자동으로 인식함.

```groovy
pipeline {
    // 어느 Jenkins 에이전트에서 실행할지 (any = 아무 에이전트나)
    agent any

    // 파이프라인 전체에서 쓸 환경변수
    environment {
        IMAGE_NAME = "collision-detection"
        IMAGE_TAG  = "${env.BUILD_NUMBER}"    // Jenkins 빌드 번호를 태그로 사용
    }

    stages {
        // 1) 코드 가져오기
        stage('Checkout') {
            steps {
                checkout scm    // Jenkins Job에 설정된 repo에서 코드 가져옴
            }
        }

        // 2) Docker 이미지 빌드
        stage('Build') {
            steps {
                sh 'docker compose build'
            }
        }

        // 3) Docker Hub에 이미지 push
        stage('Push') {
            steps {
                // Jenkins Credentials에 저장된 Docker Hub 인증 사용
                withCredentials([usernamePassword(
                    credentialsId: 'DOCKER_HUB_CREDENTIALS',
                    usernameVariable: 'DOCKER_USER',
                    passwordVariable: 'DOCKER_PASS'
                )]) {
                    sh """
                        docker login -u ${DOCKER_USER} -p ${DOCKER_PASS}
                        docker tag ${IMAGE_NAME} ${DOCKER_USER}/${IMAGE_NAME}:${IMAGE_TAG}
                        docker push ${DOCKER_USER}/${IMAGE_NAME}:${IMAGE_TAG}
                    """
                }
            }
        }

        // 4) 실서버에 배포
        stage('Deploy') {
            steps {
                // Jenkins Credentials에 저장된 SSH 키 사용
                sshagent(['DEPLOY_SSH_KEY']) {
                    withCredentials([string(credentialsId: 'SERVER_HOST', variable: 'HOST')]) {
                        sh """
                            ssh -o StrictHostKeyChecking=no ubuntu@${HOST} '
                                cd /home/ubuntu/collision_detection &&
                                git pull origin main &&
                                docker compose pull &&
                                docker compose up -d
                            '
                        """
                    }
                }
            }
        }

        // 5) 배포 후 헬스 체크
        stage('Smoke Test') {
            steps {
                withCredentials([string(credentialsId: 'SERVER_HOST', variable: 'HOST')]) {
                    sh """
                        sleep 10    # 서버 기동 대기
                        curl -f http://${HOST}:8000/health || exit 1
                        curl -f http://${HOST}:8080/health || exit 1
                    """
                }
            }
        }
    }

    // 파이프라인 완료 후 (성공/실패 모두) 실행
    post {
        success {
            echo "배포 성공: ${IMAGE_NAME}:${IMAGE_TAG}"
            // 나중에 Slack 알림 추가 가능
        }
        failure {
            echo "배포 실패: 로그 확인 필요"
            // 나중에 Slack 알림 추가 가능
        }
    }
}
```

**Jenkinsfile을 repo에 커밋:**

```bash
git checkout -b feat/jenkinsfile
# Jenkinsfile 작성 후
git add Jenkinsfile
git commit -m "feat: Jenkinsfile 추가 — Jenkins CD 파이프라인"
git push origin feat/jenkinsfile
# → PR → 머지
```

---

## 5단계: Jenkins Credentials 등록

Jenkins 웹 UI → **Manage Jenkins → Credentials → System → Global credentials → Add Credentials**

### Docker Hub 인증 (`DOCKER_HUB_CREDENTIALS`)

- Kind: `Username with password`
- ID: `DOCKER_HUB_CREDENTIALS` (Jenkinsfile의 credentialsId와 일치해야 함)
- Username: Docker Hub 아이디
- Password: Docker Hub 비밀번호 또는 Access Token

> Docker Hub 비밀번호 대신 Access Token 권장: Docker Hub → Account Settings → Security → New Access Token

### 실서버 SSH 키 (`DEPLOY_SSH_KEY`)

- Kind: `SSH Username with private key`
- ID: `DEPLOY_SSH_KEY`
- Username: `ubuntu` (또는 실서버 SSH 계정명)
- Private Key: 실서버 접속용 `.pem` 파일 내용 붙여넣기

### 실서버 주소 (`SERVER_HOST`)

- Kind: `Secret text`
- ID: `SERVER_HOST`
- Secret: 실서버 IP 또는 도메인 (예: `52.78.xxx.xxx`)

---

## 6단계: Jenkins Pipeline Job 생성

Jenkins 웹 UI → **New Item → Pipeline**

1. 이름: `collision-detection-cd`
2. **Pipeline** 선택 → OK
3. 설정:
   - "GitHub project" 체크 → Project URL: `https://github.com/leon4study/collision_detection`
   - Build Triggers: "GitHub hook trigger for GITScm polling" 체크
   - Pipeline Definition: "Pipeline script from SCM"
     - SCM: Git
     - Repository URL: `https://github.com/leon4study/collision_detection.git`
     - Branch: `*/main`
     - Script Path: `Jenkinsfile`
4. Save

---

## 7단계: 첫 실행 테스트

1. Jenkins Job 화면 → **Build Now** 클릭 (수동 첫 실행)
2. 빌드 번호 클릭 → **Console Output** 으로 각 스테이지 로그 확인
3. 오류가 있으면 로그 하단의 에러 메시지 확인

**자주 나오는 오류:**

| 오류 | 원인 | 해결 |
|------|------|------|
| `docker: command not found` | jenkins 계정에 docker 권한 없음 | `sudo usermod -aG docker jenkins` 후 Jenkins 재시작 |
| `Host key verification failed` | SSH 첫 접속 시 known_hosts 없음 | `StrictHostKeyChecking=no` 옵션 추가 (Jenkinsfile에 이미 포함) |
| `invalid credentialsId` | Credentials ID 오타 | Jenkins Credentials에서 ID 정확히 복사 |
| `curl: (7) Failed to connect` | 실서버 포트 막혀 있음 | 실서버 보안 그룹에서 8000, 8080 포트 열기 |

---

## 수정이 필요한 파일 목록

이 가이드에서 새로 만들거나 수정하는 파일:

| 파일 | 작업 | 비고 |
|------|------|------|
| `Jenkinsfile` | 신규 생성 | repo 루트에 위치 |
| `.github/workflows/ci.yml` | Docker build 스테이지 추가 (선택) | 기존 파일 수정 |

Jenkins 서버 자체 파일 (repo 밖):
- Jenkins 설치 스크립트는 서버에서 직접 실행, repo에 포함 안 함

---

## 이후 개선 아이디어

- [ ] Slack 알림 연결 (Slack Notification 플러그인)
- [ ] 배포 실패 시 자동 롤백 (`docker compose up -d --previous` 또는 이전 이미지 태그로 재배포)
- [ ] Staging 환경 추가 (main 머지 → staging 자동 배포 → 수동 승인 → prod 배포)
- [ ] 이미지 태그 전략 개선 (BUILD_NUMBER 대신 git SHA 사용)

---

## 참고

- Jenkins 공식 문서: <https://www.jenkins.io/doc/book/pipeline/>
- Jenkins GitHub Integration 플러그인: <https://plugins.jenkins.io/github/>
- 전체 CI/CD 전략: [docs/proposals/02-cicd-setup.md](02-cicd-setup.md)
- Jenkins 서버 인프라 전략: [docs/proposals/04-jenkins-infra.md](04-jenkins-infra.md)
