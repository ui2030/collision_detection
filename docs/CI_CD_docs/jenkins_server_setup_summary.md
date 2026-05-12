# Jenkins 서버 구축 작업 정리

## 1. 현재 목표

이번 작업의 목표는 **Jenkins CI/CD 서버를 EC2에 별도로 구축**하는 것입니다.

최종 서버 구조는 아래처럼 분리합니다.

```text
GitHub
→ collision-jenkins-server
→ CI 실행
→ 추후 collision-app-server에 SSH로 배포 명령 실행
```

서버 역할은 다음과 같습니다.

```text
collision-jenkins-server
→ Jenkins CI/CD 서버
→ GitHub webhook 수신
→ Jenkins Multibranch Pipeline 실행
→ Docker Compose 기반 CI 검증
→ 추후 앱 서버에 SSH 배포 명령 실행

collision-app-server
→ 실제 애플리케이션 배포 서버
→ frontend, backend, inference 컨테이너 실행
```

현재 작업 대상은 **collision-jenkins-server**입니다.

---

## 2. EC2 Jenkins 서버 기본 선택 사항

### 서버 이름

```text
collision-jenkins-server
```

### AMI

```text
Ubuntu Server 24.04 LTS
```

Ubuntu 26도 선택 가능하지만, Jenkins와 Docker 운영 자료가 더 안정적인 Ubuntu 24.04 LTS를 선택하기로 했습니다.

### 아키텍처

```text
64비트(x86)
```

선택 이유:

```text
Jenkins, Docker, Docker Compose, Python/Node/Docker image 호환성이 가장 무난함
Arm은 일부 이미지나 패키지에서 호환성 문제가 생길 수 있음
```

### 인스턴스 타입

초기 테스트:

```text
t3.small
```

메모리 부족 시 변경:

```text
t3.medium
```

Jenkins와 Docker build는 메모리를 많이 사용할 수 있으므로, 빌드가 느리거나 실패하면 `t3.medium`으로 올리는 방향입니다.

### 스토리지

```text
30GiB gp3
```

선택 이유:

```text
Jenkins 플러그인, workspace, Docker image cache가 쌓임
프리 티어 범위 내에서 시작하기 좋은 용량
```

EFS, FSx, S3 파일 시스템은 추가하지 않습니다.

---

## 3. VPC와 네트워크 설정

### VPC

```text
기본 VPC 사용
```

기본 VPC를 사용하는 이유:

```text
테스트용 EC2 서버를 빠르게 인터넷에 연결하기 쉬움
기본 public subnet과 internet gateway 구성이 이미 있음
```

### 서브넷

```text
기본 설정 없음 또는 자동 선택
```

### 퍼블릭 IP 자동 할당

```text
활성화
```

필요한 이유:

```text
내 PC에서 SSH 접속 필요
브라우저에서 Jenkins 접속 필요
GitHub webhook이 Jenkins로 접근할 수 있어야 함
```

---

## 4. 보안 그룹 설정

### 보안 그룹 이름

```text
collision-jenkins-sg
```

### 보안 그룹 설명

```text
Security group for Jenkins CI/CD server
```

### 초기 테스트용 인바운드 규칙

테스트 단계에서는 위치 무관으로 열었습니다.

```text
SSH        22     0.0.0.0/0
HTTP       80     0.0.0.0/0
HTTPS      443    0.0.0.0/0
Custom TCP 18080  0.0.0.0/0
```

각 규칙 설명은 다음처럼 구분합니다.

```text
SSH 22
→ SSH access for server administration

HTTP 80
→ HTTP access for Nginx and certificate challenge

HTTPS 443
→ HTTPS access for Jenkins reverse proxy

Custom TCP 18080
→ Temporary direct access to Jenkins web UI
```

### 보안상 최종 목표

Nginx + HTTPS + 도메인 설정 완료 후에는 아래처럼 줄이는 것이 목표입니다.

```text
SSH 22
→ My IP 또는 VPN 권장

HTTP 80
→ 0.0.0.0/0

HTTPS 443
→ 0.0.0.0/0

Custom TCP 18080
→ 삭제
```

18080은 Jenkins 직접 접속용 임시 포트입니다.  
최종적으로는 외부에서 직접 접근하지 못하게 닫고, Nginx를 통해 443으로 접근하게 만듭니다.

---

## 5. 키 페어와 SSH 접속

### 키 페어 이름

```text
collision-jenkins-key
```

### 파일 형식

```text
.pem
```

### SSH 접속 명령

Windows PowerShell에서 실행합니다.

```powershell
ssh -i .\collision-jenkins-key.pem ubuntu@EC2_PUBLIC_IP
```

실제 접속 예시:

```powershell
ssh -i .\collision-jenkins-key.pem ubuntu@18.223.151.165
```

### 주의한 점

처음에 `172.31.x.x` 형태의 Private IPv4로 접속을 시도했는데, 이는 외부 Windows PC에서 접속할 수 없는 내부 IP였습니다.

외부 접속은 반드시 EC2의 Public IPv4를 사용해야 합니다.

```text
Private IPv4
→ AWS VPC 내부용
→ 예: 172.31.36.181
→ 외부 PC에서 직접 접속 불가

Public IPv4
→ 인터넷 접속용
→ 예: 18.223.151.165
→ SSH 접속에 사용
```

---

## 6. Windows pem 권한 문제

### 발생한 오류

```text
WARNING: UNPROTECTED PRIVATE KEY FILE!
Permissions for '.\collision-jenkins-key.pem' are too open.
This private key will be ignored.
```

또는:

```text
Load key ".\collision-jenkins-key.pem": Permission denied
```

### 원인

Windows에서 `.pem` 파일에 다른 사용자/그룹 권한이 붙어 있었고, SSH가 보안상 개인키 사용을 거부했습니다.

확인된 권한 예시:

```text
DESKTOP-0419HH2\CodexSandboxUsers:(I)(RX)
NT AUTHORITY\SYSTEM:(I)(F)
BUILTIN\Administrators:(I)(F)
DESKTOP-0419HH2\human:(I)(F)
```

### Windows PowerShell 기준 권한 정리 명령

PowerShell에서는 Linux의 `chmod 400` 대신 `icacls`를 사용합니다.

```powershell
icacls .\collision-jenkins-key.pem /inheritance:r
icacls .\collision-jenkins-key.pem /grant:r "$env:USERNAME:R"
icacls .\collision-jenkins-key.pem /remove "Users"
icacls .\collision-jenkins-key.pem /remove "Everyone"
icacls .\collision-jenkins-key.pem /remove "Authenticated Users"
```

특정 그룹 권한 제거 예시:

```powershell
icacls .\collision-jenkins-key.pem /remove "DESKTOP-0419HH2\CodexSandboxUsers"
```

### chmod와의 차이

Linux, macOS, WSL에서는 일반적으로 아래를 사용합니다.

```bash
chmod 400 collision-jenkins-key.pem
```

Windows PowerShell에서는 ACL 권한 체계를 사용하므로 `icacls`를 쓰는 것이 정확합니다.

### 장소 이동과 pem 권한

`.pem` 권한 수정은 장소가 바뀔 때마다 하는 작업이 아닙니다.

```text
같은 컴퓨터
같은 pem 파일
같은 파일 위치
권한 설정 완료
→ 다시 수정할 필요 없음
```

다른 컴퓨터에서 접속하려면 해당 컴퓨터에 `.pem` 파일을 복사하고, 그 컴퓨터에서 최초 1회 권한을 정리해야 합니다.

---

## 7. Docker 설치

### 실행 위치

EC2 Ubuntu 터미널.

### 설치 명령

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg

sudo install -m 0755 -d /etc/apt/keyrings

curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

sudo systemctl enable docker
sudo systemctl start docker

sudo usermod -aG docker ubuntu
```

`usermod` 이후에는 SSH를 종료했다가 다시 접속해야 합니다.

```bash
exit
```

재접속 후 확인:

```bash
docker version
docker compose version
```

---

## 8. GitHub private repository 접근 준비

### 방식

EC2 Jenkins 서버에서 GitHub 저장소를 clone하기 위해 Deploy Key를 사용합니다.

### EC2에서 SSH key 생성

```bash
ssh-keygen -t ed25519 -C "collision-jenkins-server-deploy-key"
```

전부 Enter로 진행합니다.

public key 확인:

```bash
cat ~/.ssh/id_ed25519.pub
```

### GitHub에 Deploy Key 등록

GitHub 저장소에서:

```text
Settings
→ Deploy keys
→ Add deploy key
```

입력값:

```text
Title
→ collision-jenkins-server-deploy-key

Key
→ EC2에서 출력한 public key

Allow write access
→ 체크하지 않음
```

체크하지 않는 이유:

```text
Jenkins 서버는 repository를 clone/pull만 하면 됨
push 권한은 필요 없음
```

### GitHub SSH 인증 확인

EC2 Ubuntu 터미널에서:

```bash
ssh -T git@github.com
```

---

## 9. 프로젝트 clone

### 실행 위치

EC2 Ubuntu 터미널.

```bash
sudo mkdir -p /opt
sudo chown -R ubuntu:ubuntu /opt
cd /opt

git clone git@github.com:leon4study/collision_detection.git
cd collision_detection

git checkout main
git pull origin main
```

확인할 파일:

```text
Jenkinsfile
docker-compose.jenkins.yml
jenkins/
docker-compose.yml
docker-compose.ci.yml
```

---

## 10. Jenkins 컨테이너 실행

### 실행 위치

EC2 Ubuntu 터미널, `/opt/collision_detection`.

```bash
docker compose -f docker-compose.jenkins.yml up -d --build jenkins
```

컨테이너 확인:

```bash
docker ps
```

예상 컨테이너:

```text
collision-jenkins
```

로그 확인:

```bash
docker logs -f collision-jenkins
```

Jenkins 초기 비밀번호 확인:

```bash
docker exec collision-jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

브라우저 접속:

```text
http://EC2_PUBLIC_IP:18080
```

현재 테스트 주소 예시:

```text
http://18.223.151.165:18080
```

---

## 11. Jenkins 초기 설정

### 브라우저에서 진행

```text
http://18.223.151.165:18080
```

진행 순서:

```text
1. 초기 비밀번호 입력
2. Install suggested plugins 선택
3. 관리자 계정 생성
4. Jenkins URL은 일단 임시로 http://EC2_PUBLIC_IP:18080 사용
```

나중에 Nginx + HTTPS + 도메인 설정 후 Jenkins URL을 아래처럼 변경합니다.

```text
https://jenkins.your-domain.com/
```

---

## 12. Jenkins 관리 화면 경고

### Built-in node 보안 경고

```text
Building on the built-in node can be a security issue.
```

의미:

```text
Jenkins controller 자체에서 빌드를 돌리는 것은 보안상 좋지 않음
나중에는 별도 Jenkins agent 서버를 두는 것이 더 안전함
```

현재 판단:

```text
초기 구축 단계에서는 Dismiss 가능
나중에 Jenkins controller/agent 분리 시 다시 처리
```

### CSP 경고

```text
Jenkins can enforce Content Security Policy (CSP).
```

의미:

```text
브라우저 보안 정책 관련 권고
XSS 같은 취약점 완화에 도움
```

현재 판단:

```text
초기 구축 단계에서는 Dismiss 가능
나중에 보안 강화 단계에서 검토
```

---

## 13. SSH Agent plugin과 SSH Build Agents plugin 차이

### SSH Agent plugin

용도:

```text
Jenkins Pipeline 안에서 SSH private key credential을 사용할 수 있게 함
나중에 Jenkins 서버가 앱 서버에 SSH 접속해 배포 스크립트를 실행할 때 사용 가능
```

예시:

```groovy
sshagent(credentials: ['ec2-app-ssh-key']) {
  sh '''
    ssh ubuntu@${EC2_HOST} '
      cd /opt/collision_detection &&
      ./scripts/deploy-ec2.sh
    '
  '''
}
```

### SSH Build Agents plugin

용도:

```text
Jenkins controller가 별도 Jenkins agent node를 SSH로 연결할 때 사용
빌드 실행 노드를 분리하는 플러그인
```

차이:

```text
SSH Agent plugin
→ 배포 명령 실행용 SSH key 주입

SSH Build Agents plugin
→ Jenkins 빌드 agent 노드 연결
```

현재 필요한 것:

```text
나중에 앱 서버 SSH 배포 자동화 시 SSH Agent plugin 사용 가능
SSH Build Agents plugin은 지금 필수 아님
```

---

## 14. Jenkins controller/agent 구조와 현재 구조 차이

현재 목표 구조:

```text
Jenkins 서버 따로
앱 배포 서버 따로
```

```text
collision-jenkins-server
→ CI/CD 실행 서버

collision-app-server
→ 실제 애플리케이션 실행 서버
```

Jenkins agent 구조:

```text
Jenkins controller
→ Jenkins agent 서버
→ agent에서 build/test 실행
```

두 구조는 다릅니다.

```text
현재 구조
→ Jenkins 서버와 앱 서버 분리

agent 구조
→ Jenkins controller와 build 실행 node 분리
```

지금은 앱 서버 분리 CD 구조를 우선 진행하고, Jenkins agent 분리는 나중에 고도화 단계에서 다룹니다.

---

## 15. Multibranch Pipeline 설정

### Job 이름

```text
collision-multibranch-ci
```

### Display Name

```text
Collision Detection CI/CD Pipeline
```

### Description

```text
Jenkins Multibranch Pipeline for the forklift collision detection project.

This job scans GitHub branches and pull requests, runs CI checks from Jenkinsfile, and will later deploy the main branch to the EC2 application server through SSH.

Current scope:
- Run Docker Compose config validation.
- Run Python smoke tests.
- Build frontend, backend, and inference images.
- Run backend and inference health checks.
- Report Jenkins status checks to GitHub PRs.

Future CD scope:
- Connect from the Jenkins server to the EC2 application server over SSH.
- Execute scripts/deploy-ec2.sh on the application server after main branch CI succeeds.
```

### Branch Sources

```text
Add source
→ GitHub
```

### GitHub Credentials

GitHub repository 접근용 credential은 반드시 `Global`로 생성해야 합니다.

```text
Global
→ Jenkins, nodes, items, all child items에서 사용 가능
→ Multibranch Pipeline job에서 사용 가능

System
→ Jenkins system/node 관리용
→ Pipeline job에서 안 보일 수 있음
```

즉 GitHub credential은:

```text
Global 선택
Kind: Username with password
Username: GitHub 사용자명
Password: GitHub Personal Access Token
ID: github-token
Description: GitHub token for collision_detection repository
```

`System`에 만든 credential은 Job에서 보이지 않을 수 있습니다.

### Repository HTTPS URL

필드가 `Repository HTTPS URL`이면 전체 URL을 입력합니다.

```text
https://github.com/leon4study/collision_detection.git
```

단순히 아래처럼 입력하면 안 될 수 있습니다.

```text
leon4study/collision_detection
```

### Behaviors

초기 설정:

```text
Discover branches
Discover pull requests from origin
```

PR 전략:

```text
The current pull request revision
```

이 설정은 GitHub PR에서 `continuous-integration/jenkins/pr-head` 체크를 만듭니다.

나중에 추가할 수 있는 전략:

```text
Merging the pull request with the current target branch revision
```

이 설정은 `continuous-integration/jenkins/pr-merge` 체크를 만들 수 있습니다.

### Build Configuration

```text
Mode: by Jenkinsfile
Script Path: Jenkinsfile
```

### Scan Trigger

```text
Scan Multibranch Pipeline Triggers
→ Periodically if not otherwise run
```

초기에는 5분 정도로 설정 가능합니다.

---

## 16. EC2 Jenkins에서 Multibranch scan 후 상태

Multibranch Pipeline이 여러 브랜치를 감지했습니다.

예시 브랜치:

```text
main
chore/ec2-deploy
chore/add-frontend-package-lock
docs/infra-knowledge-base
docs/onboarding-docs-batch
feat/inference-backend-bridge
feat/jenkins-pipeline
feat/react-frontend-scaffold
feat/ws-detect-dummy-broadcast
fix/remove-container-name-pin
refactor/comments-backend-inference
```

대기열에 여러 빌드가 들어갔습니다.

```text
빌드 대기 목록: 9개
빌드 실행 상태: 2/2
```

오래 걸리는 이유:

```text
Jenkins가 각 브랜치의 Jenkinsfile을 감지하고 브랜치별 빌드를 실행하려고 함
t3.small에서 Docker build가 동시에 돌면 오래 걸릴 수 있음
```

현재 대응:

```text
당장 필요한 것은 main 또는 chore/ec2-deploy 빌드 1회 성공 확인
필요 없는 브랜치 빌드는 취소해도 됨
나중에 브랜치 필터를 걸어 빌드 대상을 제한하는 것이 좋음
```

브랜치 필터 예시:

```text
main chore/*
```

---

## 17. Nginx + HTTPS + 도메인 + 접근 제어 계획

### 목표 구조

```text
https://jenkins.your-domain.com
→ EC2 Nginx 443
→ Jenkins container 127.0.0.1:18080
```

### 현재 임시 구조

```text
http://EC2_PUBLIC_IP:18080
→ Jenkins 직접 접속
```

### 최종 목표

```text
외부 공개:
80, 443

외부 비공개:
18080
```

### 진행 순서

```text
1. Jenkins 직접 접속으로 초기 설정 완료
2. 도메인 준비
3. 도메인 A 레코드를 EC2 Public IP 또는 Elastic IP로 연결
4. EC2에 Nginx 설치
5. Nginx reverse proxy 설정
6. Certbot으로 HTTPS 인증서 발급
7. Jenkins URL을 https://도메인으로 변경
8. GitHub webhook URL을 https://도메인/github-webhook/으로 변경
9. 보안 그룹에서 18080 삭제
```

### Nginx reverse proxy 개념 설정

```nginx
server {
    listen 80;
    server_name jenkins.example.com;

    location / {
        proxy_pass http://127.0.0.1:18080;

        proxy_http_version 1.1;
        proxy_request_buffering off;
        proxy_buffering off;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

---

## 18. 도메인 관련 정리

HTTPS를 정식으로 적용하려면 도메인이 필요합니다.

예시:

```text
jenkins.example.com
```

DNS A 레코드:

```text
Type: A
Name: jenkins
Value: EC2_PUBLIC_IP 또는 Elastic IP
```

테스트에서는 일반 Public IPv4를 사용할 수 있지만, EC2를 stop/start하면 IP가 바뀔 수 있습니다.

도메인을 안정적으로 쓰려면 Elastic IP를 사용하는 것이 좋습니다.

---

## 19. 앞으로 바로 이어서 할 일

현재 Jenkins 빌드가 돌아가는 동안 로컬에서는 앱 배포 서버용 파일을 준비할 수 있습니다.

`chore/ec2-deploy` 브랜치에서 추가할 파일:

```text
docker-compose.prod.yml
.env.prod.example
scripts/deploy-ec2.sh
docs/cd-ec2.md
```

각 파일 역할:

```text
docker-compose.prod.yml
→ 앱 배포 서버에서 사용할 운영용 Compose override

.env.prod.example
→ 앱 서버에 만들 .env 예시

scripts/deploy-ec2.sh
→ 앱 서버에서 main 최신 코드를 받아 재배포하는 스크립트

docs/cd-ec2.md
→ EC2 앱 배포 절차 문서
```

### 이후 전체 흐름

```text
1. EC2 Jenkins 서버에서 CI 동작 확인
2. 로컬에서 앱 서버 배포 파일 준비
3. collision-app-server EC2 생성
4. 앱 서버에 Docker 설치
5. 앱 서버에 GitHub deploy key 등록
6. 앱 서버에서 프로젝트 clone
7. 앱 서버에서 docker compose.prod 조합으로 수동 배포
8. 수동 배포 성공 후 Jenkinsfile에 Deploy stage 추가
9. Jenkins가 앱 서버에 SSH 접속해 deploy-ec2.sh 실행하도록 자동화
```

---

## 20. 비판적 리뷰

현재까지 진행한 Jenkins 서버 구축은 방향이 맞습니다.

좋은 점:

```text
Jenkins 서버와 앱 서버를 분리하는 구조로 설계함
Jenkins를 EC2에 올려 로컬 의존성을 줄이는 방향으로 이동 중
Docker 기반 Jenkins 실행 구조를 유지함
GitHub private repo 접근을 Deploy Key/PAT 방식으로 분리함
Nginx + HTTPS + 도메인으로 전환할 계획을 세움
```

주의할 점:

```text
22와 18080을 0.0.0.0/0으로 오래 열어두면 위험함
Nginx + HTTPS 설정 후 18080은 삭제해야 함
Jenkins controller에서 직접 빌드하는 것은 장기적으로 보안/성능상 좋지 않음
t3.small은 여러 브랜치 Docker build에 부족할 수 있음
Credentials는 System이 아니라 Global scope로 만들어야 Multibranch Pipeline에서 보임
```

수정 또는 고도화 예정:

```text
Jenkins branch scan 필터링
pr-merge 체크 추가
Nginx + HTTPS + 도메인 적용
18080 직접 접근 차단
Jenkins 서버 → 앱 서버 SSH 배포 자동화
나중에 Jenkins agent 분리 검토
```
