# CI/CD 개념과 설계 기준 전체 정리

## 0. 문서 목적

이 문서는 지게차 충돌방지 프로젝트에서 CI/CD를 어떻게 이해하고, 어떤 구조로 설계해야 하는지 정리한 문서입니다.

현재 핵심 문제는 Jenkins 명령어 하나를 고치는 것이 아니라, 다음 내용을 명확히 구분하는 것입니다.

```text
개발은 어디에서 하는가?
검증은 어디에서 하는가?
이미지는 어디에 저장하는가?
운영 서버는 무엇을 실행하는가?
CI 과정에서 생기는 데이터는 어디에 쌓이는가?
운영 중 생기는 데이터는 어떻게 관리하는가?
```

최종 목표는 다음과 같습니다.

```text
서버에서 직접 build와 실험을 반복하지 않는다.
CI에서 검증된 Docker 이미지만 운영 서버에서 실행한다.
CI와 CD의 역할을 분리한다.
운영 서버의 용량 증가 원인을 통제 가능한 수준으로 줄인다.
서버를 옮겨도 재현 가능한 구조를 만든다.
```


## 1. 기본 용어 정리

### 1.1 로컬

로컬은 개발자가 직접 사용하는 컴퓨터입니다.

이 프로젝트 기준으로는 다음이 로컬입니다.

```text
집 데스크탑.
교육원 데스크탑.
```

로컬에서 하는 일은 다음과 같습니다.

```text
코드 수정.
Docker Compose 로컬 실행 확인.
문서 작성.
Git commit.
Git push.
간단한 사전 검증.
```

로컬은 운영 서버가 아닙니다.

```text
로컬은 개발 장소입니다.
서버는 운영 장소입니다.
```

### 1.2 서버

서버는 외부에서 접속할 수 있도록 서비스를 실행해두는 컴퓨터입니다.

예를 들어 EC2 인스턴스가 서버입니다.

서버에서 하는 일은 다음과 같습니다.

```text
검증된 Docker 이미지 pull.
컨테이너 실행.
서비스 제공.
운영 로그 저장.
운영 데이터 저장.
```

서버에서 하면 안 되는 일은 다음과 같습니다.

```text
개발용 실험 반복.
git pull 후 직접 build 반복.
npm install 반복.
pip install 반복.
Jenkins CI 찌꺼기 방치.
운영 데이터와 테스트 데이터를 섞어 저장.
```

### 1.3 GitHub

GitHub는 코드 저장소입니다.

GitHub에는 다음을 저장합니다.

```text
소스 코드.
Dockerfile.
Jenkinsfile.
docker-compose 파일.
문서.
스크립트.
브랜치.
PR 기록.
```

GitHub에 저장하면 안 되는 것은 다음입니다.

```text
.env 실제 비밀값.
서버 비밀번호.
SSH private key.
대용량 영상 데이터.
운영 DB 데이터.
실제 모델 대용량 파일.
```

### 1.4 Jenkins

Jenkins는 자동 검증과 자동 배포를 실행하는 도구입니다.

Jenkins의 역할은 다음입니다.

```text
GitHub에서 코드 checkout.
CI 검증 실행.
Docker 이미지 build.
필요 시 Docker Registry에 push.
필요 시 운영 서버 배포 명령 실행.
```

Jenkins는 운영 서버처럼 서비스를 계속 제공하는 곳이 아닙니다.

### 1.5 Docker 이미지

Docker 이미지는 실행 가능한 서비스 패키지입니다.

비유하면 다음과 같습니다.

```text
Dockerfile = 조립 설명서.
Docker image = 조립 완료된 실행 패키지.
Docker container = 이미지를 실제로 실행한 상태.
```

예를 들어 backend를 실행하려면 다음이 필요합니다.

```text
Python 버전.
필수 라이브러리.
소스 코드.
환경 변수.
실행 명령어.
```

Docker 이미지는 이런 실행 조건을 묶어둔 패키지입니다.

### 1.6 Docker Registry

Docker Registry는 Docker 이미지를 저장하는 곳입니다.

GitHub가 코드를 저장한다면, Docker Registry는 실행 가능한 이미지를 저장합니다.

대표 예시는 다음입니다.

```text
Docker Hub.
GitHub Container Registry, GHCR.
AWS ECR.
```


## 2. CI와 CD의 차이

### 2.1 CI란 무엇인가

CI는 Continuous Integration입니다.

이 프로젝트에서 CI는 다음 질문에 답하는 검증 과정입니다.

```text
이 코드가 깨지지 않았는가?
Docker Compose 설정이 유효한가?
프론트엔드가 빌드되는가?
백엔드가 실행 가능한가?
인퍼런스 서버가 실행 가능한가?
Docker 이미지로 만들 수 있는가?
컨테이너를 짧게 띄웠을 때 health check가 통과하는가?
```

CI는 배포가 아닙니다.

```text
CI = 검증.
```

### 2.2 CD란 무엇인가

CD는 검증된 결과물을 서버에 배포하는 과정입니다.

Docker 기반 CD에서는 보통 다음 흐름을 사용합니다.

```text
CI에서 Docker 이미지 build.
Docker Registry에 image push.
운영 서버에서 image pull.
운영 서버에서 컨테이너 실행.
배포 후 health check.
```

CD는 다음 질문에 답합니다.

```text
검증된 결과물을 운영 서버에서 안전하게 실행할 수 있는가?
```

```text
CD = 배포.
```


## 3. 전체 CI/CD 구조

권장 구조는 다음입니다.

```text
[개발자 PC]
코드 수정
git commit
git push
    ↓
[GitHub]
브랜치 저장
PR 관리
    ↓
[Jenkins CI]
코드 checkout
설정 검증
빌드 검증
이미지 빌드
짧은 실행 검증
    ↓
[Docker Registry]
검증된 이미지 저장
    ↓
[운영 서버]
이미지 pull
컨테이너 실행
서비스 제공
```

핵심 원칙은 다음입니다.

```text
개발자 PC는 코드를 만드는 곳입니다.
GitHub는 코드를 저장하는 곳입니다.
Jenkins는 코드를 검증하고 이미지를 만드는 곳입니다.
Registry는 이미지를 저장하는 곳입니다.
운영 서버는 검증된 이미지를 실행하는 곳입니다.
```

역할이 섞이면 안 됩니다.


## 4. 브랜치 기준 동작 방식

### 4.1 feature 또는 chore 브랜치

예시 브랜치입니다.

```text
chore/ec2-deploy
feat/CI
refactor/ci-cd-pipeline
```

이 브랜치에서는 CI만 실행합니다.

```text
코드 checkout.
Compose 설정 검증.
빌드 검증.
Docker 이미지 빌드 가능 여부 확인.
컨테이너 짧은 실행.
health check.
cleanup.
```

feature 브랜치에서는 운영 서버에 배포하지 않습니다.

### 4.2 main 브랜치

main은 최종 기준 브랜치입니다.

main에서는 CI를 다시 실행한 뒤, 성공하면 CD를 실행할 수 있습니다.

```text
main checkout.
CI 재검증.
Docker image build.
Docker Registry push.
운영 서버 deploy.
배포 후 health check.
```

운영 서버는 main 기준으로 검증된 결과만 실행해야 합니다.


## 5. CI 단계 상세 설명

### 5.1 코드 checkout

checkout은 Jenkins가 GitHub에서 빌드 대상 브랜치의 코드를 가져오는 작업입니다.

예를 들어 `chore/ec2-deploy` 브랜치에 push하면 Jenkins는 다음을 수행합니다.

```text
GitHub 저장소에 접속.
대상 브랜치 확인.
그 브랜치의 코드를 Jenkins workspace에 다운로드.
그 코드 안의 Jenkinsfile 실행.
```

로컬 명령어로 비유하면 다음과 비슷합니다.

```bash
git clone <repository-url>
git checkout chore/ec2-deploy
git pull origin chore/ec2-deploy
```

Jenkinsfile에서는 보통 다음처럼 표현합니다.

```groovy
checkout scm
```

checkout된 코드는 Jenkins workspace에 저장됩니다.

예시 위치입니다.

```text
/var/jenkins_home/workspace/<job-name>/
```

### 5.2 Compose 설정 검증

Docker Compose 설정 검증은 compose 파일이 Docker가 이해할 수 있는 형태인지 확인하는 작업입니다.

명령어 예시입니다.

```bash
docker compose -f docker-compose.yml -f docker-compose.ci.yml config
```

이 명령은 컨테이너를 실행하지 않습니다.

확인하는 내용은 다음입니다.

```text
YAML 문법이 맞는가?
들여쓰기가 맞는가?
services 구조가 맞는가?
environment 형식이 맞는가?
ports 형식이 맞는가?
volumes 형식이 맞는가?
compose 파일을 합쳤을 때 최종 설정이 유효한가?
.env 변수 치환이 정상적으로 되는가?
```

이 검증은 애플리케이션이 정상 동작하는지까지 확인하지는 않습니다.

### 5.3 프론트엔드 빌드 검증

프론트엔드가 React, Vite, TypeScript라면 보통 `package.json`을 보고 빌드 방식을 판단합니다.

확인 파일입니다.

```text
services/frontend/package.json
```

일반적인 명령어입니다.

```bash
npm ci
npm run build
```

`npm ci`는 `package-lock.json` 기준으로 의존성을 정확히 설치합니다.

`npm run build`는 `package.json`의 scripts에 정의된 build 명령을 실행합니다.

예시입니다.

```json
{
  "scripts": {
    "build": "vite build"
  }
}
```

이 경우 `npm run build`는 실제로 `vite build`를 실행합니다.

검증 가능한 내용은 다음입니다.

```text
TypeScript 오류.
React build 오류.
import 경로 오류.
누락된 패키지.
Vite 설정 오류.
```

### 5.4 백엔드 빌드 또는 검증

Python FastAPI 백엔드는 Java처럼 항상 별도 컴파일 산출물이 생기지 않습니다.

그래서 보통 다음을 검증합니다.

```text
Python 문법 오류 여부.
필수 모듈 import 가능 여부.
의존성 설치 가능 여부.
테스트 통과 여부.
Docker 이미지 빌드 가능 여부.
```

예시 명령어입니다.

```bash
python -m compileall .
python -c "import main"
pytest
```

실제 명령어는 프로젝트 구조와 Dockerfile, 실행 파일 위치를 보고 정해야 합니다.

### 5.5 인퍼런스 검증

인퍼런스 서비스는 YOLO, DeepSORT, OpenCV, RTSP 등 무거운 요소가 들어갈 수 있습니다.

기본 CI에서는 다음 정도만 빠르게 확인하는 것이 좋습니다.

```text
Python 문법 오류가 없는가?
필수 모듈 import가 가능한가?
서버가 뜨는가?
health endpoint가 응답하는가?
Docker 이미지가 빌드되는가?
```

실제 RTSP, YOLO 탐지, DeepSORT 추적은 기본 CI에서 매번 돌리지 않고 별도 통합 테스트로 분리합니다.

기본 CI에서는 다음과 같이 무거운 루프를 끌 수 있어야 합니다.

```text
ENABLE_RTSP_LOOP=false
```

### 5.6 Docker 이미지 빌드

Docker 이미지 빌드는 Dockerfile을 읽어서 실행 가능한 이미지를 만드는 과정입니다.

예시입니다.

```bash
docker build -t collision-backend:ci -f services/backend/Dockerfile .
```

Docker Compose를 사용할 수도 있습니다.

```bash
docker compose -f docker-compose.yml -f docker-compose.ci.yml build backend
```

이미지 빌드 과정에서 확인되는 내용은 다음입니다.

```text
Dockerfile이 유효한가?
필수 파일이 build context에 포함되어 있는가?
의존성 설치가 가능한가?
실행 환경이 구성되는가?
이미지가 생성되는가?
```

### 5.7 컨테이너 짧은 실행

CI에서 컨테이너를 짧게 띄운다는 뜻은 운영처럼 계속 켜두는 것이 아닙니다.

흐름은 다음입니다.

```text
컨테이너 실행.
health check.
정상 확인.
컨테이너 종료.
```

예시입니다.

```bash
docker compose -p collision-ci-123 -f docker-compose.yml -f docker-compose.ci.yml up -d backend inference
docker compose -p collision-ci-123 -f docker-compose.yml -f docker-compose.ci.yml down --remove-orphans
```

### 5.8 Health Check

Health Check는 서비스가 정상적으로 살아있는지 확인하는 기본 생존 검사입니다.

예시입니다.

```bash
curl http://backend:8080/health
curl http://inference:8000/health
```

확인 가능한 내용은 다음입니다.

```text
컨테이너가 실행 중인지.
서버 프로세스가 죽지 않았는지.
HTTP 요청에 응답하는지.
기본 라우터가 동작하는지.
환경 변수 오류로 바로 죽지 않는지.
```

확인할 수 없는 내용은 다음입니다.

```text
YOLO 탐지 정확도.
DeepSORT 추적 정확도.
실제 CCTV 환경에서의 안정성.
전체 비즈니스 로직 정확성.
장시간 성능.
```

Health Check는 기본 생존 확인입니다.


## 6. 실제 RTSP, YOLO, DeepSORT 테스트 분리

### 6.1 분리해야 하는 이유

실제 RTSP, YOLO, DeepSORT 검증은 무겁고 외부 환경 영향을 많이 받습니다.

매 push마다 실행하면 다음 문제가 생깁니다.

```text
CI 시간이 너무 길어짐.
RTSP 연결 상태 때문에 실패할 수 있음.
실패 원인이 코드인지 네트워크인지 헷갈림.
서버 자원을 많이 사용함.
로그와 임시 데이터가 많이 쌓임.
```

그래서 기본 CI와 분리합니다.

### 6.2 테스트 단계 분리

권장 단계는 다음입니다.

```text
1단계. 기본 CI 테스트.
2단계. 통합 테스트.
3단계. 수동 또는 예약 테스트.
```

### 6.3 기본 CI 테스트

목적입니다.

```text
서버가 뜨는가?
API가 응답하는가?
Docker 이미지가 빌드되는가?
```

특징입니다.

```text
RTSP loop 끔.
YOLO 장시간 추론 안 함.
DeepSORT 장시간 tracking 안 함.
빠르게 실행.
```

예시 환경 변수입니다.

```env
ENABLE_RTSP_LOOP=false
TEST_MODE=true
```

### 6.4 통합 테스트

목적입니다.

```text
짧은 샘플 영상 또는 mock RTSP를 사용해 전체 흐름이 작동하는지 확인.
```

검증 대상입니다.

```text
RTSP 입력 수신.
YOLO 코드 실행.
DeepSORT tracking 실행.
risk_score 계산.
결과 JSON 생성.
서버가 죽지 않음.
```

사용 데이터는 짧아야 합니다.

```text
5초 영상.
10초 영상.
프레임 30장.
사람 1명과 지게차 1대가 있는 샘플.
```

정확도 전체 평가는 여기서 하지 않습니다.

### 6.5 수동 또는 예약 테스트

목적입니다.

```text
실제 CCTV 또는 긴 영상에서 안정성 검증.
장시간 실행 시 메모리 누수 확인.
YOLO 탐지 품질 확인.
DeepSORT ID 유지 확인.
위험 점수 안정성 확인.
```

실행 시점입니다.

```text
main 배포 전 수동.
야간 예약.
중요 변경 후 별도 실행.
```

### 6.6 파일 구조 예시

```text
docker-compose.ci.yml
docker-compose.integration.yml
scripts/ci-smoke-test.sh
scripts/integration-test.sh
tests/
  smoke/
  integration/
  assets/
```


## 7. sh 파일 개념과 역할

### 7.1 sh 파일이란

`sh` 파일은 shell script 파일입니다.

쉽게 말해 명령어 묶음 파일입니다.

예를 들어 매번 다음을 직접 입력하는 대신.

```bash
docker compose up -d
curl http://backend:8080/health
curl http://inference:8000/health
docker compose down
```

이를 `scripts/ci-smoke-test.sh`에 저장해두고 실행할 수 있습니다.

```bash
bash scripts/ci-smoke-test.sh
```

### 7.2 sh 파일을 쓰는 이유

이유는 다음입니다.

```text
Jenkinsfile을 깔끔하게 유지할 수 있음.
로컬에서도 Jenkins와 같은 명령을 실행할 수 있음.
반복 명령의 실수를 줄임.
배포 절차를 일관되게 만들 수 있음.
```

### 7.3 주요 sh 파일 역할

#### `scripts/ci-smoke-test.sh`

역할입니다.

```text
CI에서 backend와 inference가 정상 응답하는지 확인.
```

#### `scripts/integration-test.sh`

역할입니다.

```text
짧은 샘플 영상 또는 mock RTSP로 통합 테스트 실행.
```

#### `scripts/deploy-prod.sh`

역할입니다.

```text
운영 서버에서 새 이미지를 배포.
```

#### `scripts/check-prod-health.sh`

역할입니다.

```text
배포 후 운영 서비스가 정상인지 확인.
```

#### `scripts/rollback-prod.sh`

역할입니다.

```text
배포 실패 시 이전 이미지 태그로 되돌림.
```

#### `scripts/cleanup-ci-docker.sh`

역할입니다.

```text
CI 실행 후 남은 컨테이너, 네트워크, 불필요 이미지 정리.
```

주의할 점입니다.

```text
운영 서버 데이터 삭제용이 아님.
```


## 8. Docker Registry와 image push

### 8.1 이미지를 저장하는 이유

Docker 이미지를 Registry에 저장하는 이유는 다음입니다.

```text
운영 서버에서 다시 build하지 않기 위해서.
CI에서 검증한 것과 같은 이미지를 운영 서버에서 실행하기 위해서.
배포 시간을 줄이기 위해서.
롤백 가능한 버전을 남기기 위해서.
운영 서버에 build cache가 쌓이지 않게 하기 위해서.
```

### 8.2 이미지 이름과 태그

예시입니다.

```text
ghcr.io/leon4study/collision-backend:main-a1b2c3d
```

구성은 다음입니다.

```text
ghcr.io = Registry 주소.
leon4study = 계정 또는 조직.
collision-backend = 이미지 이름.
main-a1b2c3d = 이미지 태그.
```

태그는 버전 이름입니다.

권장 태그 예시입니다.

```text
main-a1b2c3d
pr-35-a1b2c3d
release-2026-05-13-a1b2c3d
```

`latest`만 쓰면 어떤 코드가 실행 중인지 추적하기 어렵습니다.

### 8.3 GHCR push 예시

```bash
docker build -t ghcr.io/leon4study/collision-backend:main-a1b2c3d -f services/backend/Dockerfile .
echo $CR_PAT | docker login ghcr.io -u leon4study --password-stdin
docker push ghcr.io/leon4study/collision-backend:main-a1b2c3d
```

### 8.4 Docker Hub push 예시

```bash
docker build -t leon4study/collision-backend:main-a1b2c3d -f services/backend/Dockerfile .
echo $DOCKERHUB_TOKEN | docker login -u leon4study --password-stdin
docker push leon4study/collision-backend:main-a1b2c3d
```

### 8.5 AWS ECR push 예시

```bash
aws ecr get-login-password --region ap-northeast-2   | docker login --username AWS --password-stdin 123456789012.dkr.ecr.ap-northeast-2.amazonaws.com

docker build -t collision-backend:main-a1b2c3d -f services/backend/Dockerfile .

docker tag collision-backend:main-a1b2c3d   123456789012.dkr.ecr.ap-northeast-2.amazonaws.com/collision-backend:main-a1b2c3d

docker push 123456789012.dkr.ecr.ap-northeast-2.amazonaws.com/collision-backend:main-a1b2c3d
```

ECR을 쓰려면 AWS에서 repository를 먼저 만들어야 합니다.

예시 repository입니다.

```text
collision-frontend
collision-backend
collision-inference
```

### 8.6 Registry 선택 기준

| 저장소 | 장점 | 단점 | 추천 상황 |
|---|---|---|---|
| GHCR | GitHub와 연결 쉬움 | AWS IAM 연동은 ECR보다 약함 | GitHub 중심 프로젝트 |
| Docker Hub | 가장 일반적이고 쉬움 | private 관리와 보안 설정 고려 필요 | 간단 실습, 공개 이미지 |
| AWS ECR | EC2/IAM과 연동 좋음 | AWS 설정 필요 | EC2 운영 서버 사용 |

EC2에 Jenkins와 운영을 둘 가능성이 높다면 AWS ECR이 가장 자연스럽습니다.


## 9. CD 단계 상세 설명

### 9.1 CD의 기본 흐름

main에 merge된 뒤 CD는 다음 흐름으로 동작합니다.

```text
main CI 재검증.
Docker 이미지 build.
이미지 tag 생성.
Docker Registry push.
운영 서버 접속.
운영 서버에서 image pull.
docker compose up -d.
배포 후 health check.
실패 시 로그 확인 또는 rollback.
```

### 9.2 운영 서버에서 build하지 않는 이유

운영 서버에서 build하면 다음이 쌓입니다.

```text
Docker build cache.
npm install 결과.
pip install 결과.
중간 image layer.
실패 빌드 잔여물.
```

그래서 운영 서버에서는 build하지 않고 pull만 해야 합니다.

나쁜 방식입니다.

```bash
git pull
docker compose build
docker compose up -d
```

좋은 방식입니다.

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

### 9.3 운영 compose의 핵심

운영용 compose는 `build`가 아니라 `image`를 써야 합니다.

좋은 예입니다.

```yaml
services:
  backend:
    image: <registry-url>/collision-backend:${IMAGE_TAG}
```

나쁜 예입니다.

```yaml
services:
  backend:
    build:
      context: .
      dockerfile: services/backend/Dockerfile
```

운영 compose에 `build`가 있으면 배포 때 서버에서 다시 build하게 됩니다.


## 10. 서버 구성 추천

### 10.1 최소 비용 구조

```text
EC2 1대.
Jenkins와 운영을 같은 서버에서 수행할 수 있음.
```

장점입니다.

```text
비용이 적음.
구성이 단순함.
```

단점입니다.

```text
Jenkins build와 운영 서비스가 CPU, 메모리, 디스크를 공유함.
용량 관리가 중요함.
실수하면 운영 컨테이너까지 영향받을 수 있음.
```

### 10.2 권장 학습 구조

```text
서버 A = Jenkins CI 서버.
서버 B = 운영 서버.
```

장점입니다.

```text
CI와 운영이 분리됨.
운영 서버가 build cache로 더러워지지 않음.
문제 원인 분리가 쉬움.
```

단점입니다.

```text
서버 비용이 증가함.
```

### 10.3 확장 구조

```text
Jenkins 서버.
운영 앱 서버.
DB/스토리지 서버.
필요 시 inference GPU 서버.
```

현재 학습 단계에서는 과할 수 있습니다.

### 10.4 현재 프로젝트 추천

현재 조건이 다음이라면.

```text
EC2에 Jenkins 서버를 만들었음.
운영도 같은 EC2에서 할 가능성이 있음.
GitHub와 Docker 기반 배포를 사용함.
```

추천 구조는 다음입니다.

```text
Registry는 AWS ECR 추천.
같은 EC2를 쓰더라도 Jenkins 영역과 운영 영역을 논리적으로 분리.
운영 compose는 반드시 image 기반.
CI compose project와 운영 compose project를 분리.
나중에 비용과 안정성 문제가 생기면 Jenkins 서버와 운영 서버를 분리.
```


## 11. 같은 EC2에서 Jenkins와 운영을 같이 할 때 주의점

같은 EC2에서 둘 다 할 수는 있습니다.

하지만 다음을 반드시 분리해야 합니다.

```text
Jenkins workspace와 운영 디렉토리 분리.
CI Docker Compose project name과 운영 project name 분리.
CI 컨테이너와 운영 컨테이너 분리.
CI cleanup과 운영 데이터 cleanup 분리.
```

예시 디렉토리입니다.

```text
/opt/jenkins
/opt/collision-prod
```

예시 project name입니다.

```text
CI project name = collision-ci-${BUILD_NUMBER}
운영 project name = collision-prod
```

예시 명령입니다.

```bash
docker compose -p collision-ci-123 -f docker-compose.yml -f docker-compose.ci.yml up -d
docker compose -p collision-prod -f docker-compose.prod.yml up -d
```


## 12. 용량 관리

### 12.1 Jenkins 영역

쌓이는 데이터입니다.

```text
workspace.
빌드 로그.
Docker build cache.
임시 Docker image.
CI 컨테이너.
CI 네트워크.
```

관리 방법입니다.

```text
CI 종료 시 compose down.
오래된 빌드 기록 제한.
workspace cleanup.
Docker builder prune 정책.
불필요 이미지 정리.
```

### 12.2 Docker Registry 영역

쌓이는 데이터입니다.

```text
서비스별 Docker image.
태그별 image.
```

관리 방법입니다.

```text
main 최신 이미지 유지.
직전 롤백용 이미지 유지.
오래된 태그 정리.
불필요한 PR 이미지 정리.
```

### 12.3 운영 서버 영역

쌓이는 데이터입니다.

```text
pull 받은 Docker image.
운영 컨테이너 로그.
이벤트 이미지.
짧은 이벤트 클립.
모델 파일.
DB volume 또는 DB 연결 데이터.
```

관리 방법입니다.

```text
운영 서버에서 build 금지.
현재 이미지와 직전 롤백 이미지 유지.
Docker 로그 제한은 측정 후 결정.
이벤트 이미지 보관 기간 결정.
DB 데이터 보관 기간 결정.
volume prune 금지.
```

주의할 명령입니다.

```bash
docker system prune -a
```

운영 서버에서 함부로 실행하면 롤백용 이미지나 필요한 리소스까지 삭제될 수 있습니다.

### 12.4 Docker 로그

Docker 로그는 `docker logs backend`로 보이는 출력 기록입니다.

제한할 수 있는 것은 Docker 로그뿐입니다.

제한하지 않는 것입니다.

```text
이벤트 이미지.
CCTV 영상.
DB 데이터.
모델 파일.
Docker image.
```

로그 제한 값은 임의로 정하지 않고, 실제 로그 증가량을 측정한 뒤 정합니다.

### 12.5 영상과 이벤트 데이터

지게차 프로젝트에서 가장 위험한 용량 증가는 영상과 이미지입니다.

권장 정책입니다.

```text
원본 CCTV 영상 전체 저장은 기본적으로 하지 않음.
위험 이벤트 발생 시점의 스냅샷만 저장.
필요할 경우 짧은 클립만 저장.
보관 기간을 정함.
DB에는 파일 자체가 아니라 경로와 메타데이터 저장.
```

예시 정책입니다.

```text
이벤트 스냅샷 30일 보관.
긴 영상 저장 안 함.
중요 이벤트만 별도 백업.
상세 추론 로그는 개발 환경에서만 저장.
```


## 13. 파일별 역할 정리

### `Jenkinsfile`

역할입니다.

```text
Jenkins가 CI/CD를 어떤 순서로 실행할지 정의.
```

포함 단계입니다.

```text
checkout.
compose config.
frontend build.
backend check.
inference check.
Docker build.
smoke test.
image push.
deploy.
cleanup.
```

### `docker-compose.yml`

역할입니다.

```text
공통 서비스 구조 정의.
```

가능하면 다음만 둡니다.

```text
서비스 이름.
공통 네트워크.
공통 environment.
공통 depends_on.
```

환경별 설정은 분리하는 것이 좋습니다.

### `docker-compose.local.yml`

역할입니다.

```text
개발자 PC에서 실행할 설정.
```

포함할 수 있는 것.

```text
host ports.
개발용 volume.
mock camera.
디버그 설정.
```

### `docker-compose.ci.yml`

역할입니다.

```text
Jenkins CI 검증용 설정.
```

특징입니다.

```text
host ports 없음.
container_name 없음.
RTSP loop 비활성화.
healthcheck.
CI용 environment.
```

### `docker-compose.integration.yml`

역할입니다.

```text
짧은 샘플 영상 또는 mock RTSP 통합 테스트 설정.
```

### `docker-compose.prod.yml`

역할입니다.

```text
운영 서버 배포용 설정.
```

특징입니다.

```text
build 없음.
image 사용.
env_file 사용.
restart 정책.
운영 volume.
운영 포트.
```

### `.env.example`

역할입니다.

```text
공통 환경 변수 예시.
```

### `.env.ci.example`

역할입니다.

```text
CI 환경 변수 예시.
```

### `.env.prod.example`

역할입니다.

```text
운영 환경 변수 예시.
```

실제 `.env.prod`는 GitHub에 올리면 안 됩니다.

### `scripts/ci-smoke-test.sh`

역할입니다.

```text
기본 CI health check 실행.
```

### `scripts/integration-test.sh`

역할입니다.

```text
짧은 RTSP, YOLO, DeepSORT 통합 테스트 실행.
```

### `scripts/deploy-prod.sh`

역할입니다.

```text
운영 서버 배포 실행.
```

### `scripts/check-prod-health.sh`

역할입니다.

```text
배포 후 health check 실행.
```

### `scripts/rollback-prod.sh`

역할입니다.

```text
배포 실패 시 이전 이미지로 되돌림.
```

### `scripts/cleanup-ci-docker.sh`

역할입니다.

```text
CI 찌꺼기 정리.
```

운영 데이터 삭제용이 아닙니다.

### `docs/CI_CD_docs/`

역할입니다.

```text
CI/CD 설계, 체크리스트, 배포 절차, 저장 정책, 롤백 절차 문서 보관.
```

추천 문서입니다.

```text
ci-cd-concept.md
ci-cd-plan.md
checklist.md
context-notes.md
deploy-guide.md
rollback-guide.md
storage-policy.md
```


## 14. 최종 설계 원칙

최종 설계 원칙은 다음입니다.

```text
CI는 검증입니다.
CD는 배포입니다.
운영 서버는 build 장소가 아닙니다.
Docker Registry는 검증된 이미지를 저장하는 곳입니다.
운영 서버는 Registry에서 이미지를 pull해서 실행합니다.
기본 CI와 실제 RTSP/YOLO/DeepSORT 통합 테스트는 분리합니다.
sh 파일은 반복 명령을 재사용 가능하게 묶는 파일입니다.
Jenkins, Registry, 운영 서버, 운영 데이터의 용량 관리를 분리합니다.
```

한 문장으로 정리하면 다음입니다.

```text
개발자 PC에서 코드를 만들고, Jenkins가 검증하고, Registry가 이미지를 보관하고, 운영 서버는 검증된 이미지만 받아서 실행하는 구조가 가장 안정적인 CI/CD 구조입니다.
```


## 15. 현재 프로젝트에 적용할 때의 판단 순서

기존 파일을 수정할 때는 다음 순서로 판단합니다.

```text
1. 현재 docker-compose.ci.yml이 CI 전용 구조인지 확인.
2. CI에서 host port를 열고 있는지 확인.
3. container_name이 고정되어 있는지 확인.
4. Jenkinsfile이 고유 CI project name을 쓰는지 확인.
5. RTSP loop를 CI에서 끌 수 있는지 확인.
6. 실제 RTSP/YOLO/DeepSORT 통합 테스트가 기본 CI와 분리되어 있는지 확인.
7. Docker image push 구조가 있는지 확인.
8. 운영 compose가 build가 아니라 image를 쓰는지 확인.
9. ECR 또는 다른 Registry 선택이 명확한지 확인.
10. 운영 서버 용량 관리 정책이 문서화되어 있는지 확인.
```

이 기준에 맞지 않으면 기존 코드를 과감하게 수정하는 것이 맞습니다.
