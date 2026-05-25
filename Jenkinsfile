pipeline {
  agent any

  options {
    // Jenkins 로그에 실행 시각 표시.
    timestamps()

    // 같은 브랜치에서 동시에 여러 빌드가 도는 상황 방지.
    disableConcurrentBuilds()

    // Jenkins 기본 checkout을 끄고 Checkout stage에서 한 번만 checkout.
    skipDefaultCheckout(true)
  }

  parameters {
    // 운영 배포 수동 잠금.
    // main 브랜치 자동 빌드에서는 Docker Hub push까지만 실행하고,
    // 운영 서버 배포는 사람이 명시적으로 체크했을 때만 실행.
    booleanParam(
      name: 'ENABLE_PROD_DEPLOY',
      defaultValue: false,
      description: 'main 브랜치에서 운영 서버 배포까지 실행할 때만 체크'
    )
  }

  environment {
    // 기본 Compose 파일.
    APP_COMPOSE_FILE = 'docker-compose.yml'

    // CI 전용 Compose override 파일.
    CI_COMPOSE_FILE = 'docker-compose.ci.yml'

    // main 브랜치 통합 테스트 전용 Compose override 파일.
    INTEGRATION_COMPOSE_FILE = 'docker-compose.integration.yml'

    // Docker Hub namespace.
    // Docker Hub ID가 다르면 이 값을 실제 ID로 변경.
    DOCKERHUB_NAMESPACE = 'yunseok716'

    // 운영 서버 접속 사용자.
    // Ubuntu EC2 기준 기본 사용자는 보통 ubuntu.
    PROD_SSH_USER = 'ubuntu'

    // 운영 서버에서 compose 파일과 .env.prod가 위치할 디렉터리.
    PROD_DEPLOY_DIR = '/opt/collision-prod'
  }

  stages {
    stage('Checkout') {
      steps {
        // 이전 build에서 생긴 untracked 파일/디렉터리 찌꺼기 제거.
        // Docker bind mount가 없는 host 파일 경로를 디렉터리로 만든 경우,
        // 다음 checkout에서 파일 mount가 꼬일 수 있어 workspace를 먼저 비운다.
        deleteDir()

        // GitHub 기준으로 workspace를 다시 구성한다.
        checkout scm

        // 통합 테스트 mock-camera 설정과 Dockerfile이 파일로 checkout 되었는지 확인한다.
        // 이 경로가 디렉터리면 Docker build나 mediamtx 설정 로드가 실패한다.
        sh '''
          test -f infra/mediamtx/mediamtx.integration.yml
          test ! -d infra/mediamtx/mediamtx.integration.yml

          test -f infra/mediamtx/Dockerfile.integration
          test ! -d infra/mediamtx/Dockerfile.integration
        '''
      }
    }

    stage('Prepare CI Context') {
      steps {
        script {
          // 브랜치 이름에 포함된 / 같은 문자를 Docker Compose project name에 안전한 문자로 변경.
          // 예: feat/integration-ci -> feat-integration-ci
          def safeBranch = env.BRANCH_NAME
            .replaceAll('[^a-zA-Z0-9_-]', '-')
            .toLowerCase()

          // 다른 stage와 shell script에서 공통으로 쓰는 안전한 브랜치 이름.
          env.CI_SAFE_BRANCH = safeBranch

          // 기본 CI 전용 Compose project name.
          // 기본 CI cleanup이 통합 테스트 image를 지우지 않도록 통합 테스트와 이름을 분리한다.
          env.COMPOSE_PROJECT_NAME = "collision-ci-${env.CI_SAFE_BRANCH}-${env.BUILD_NUMBER}"

          // 통합 테스트 전용 Compose project name.
          // main 통합 테스트 성공 image는 이 이름으로 생성되고, 최신 성공 image 1개만 보존한다.
          env.INTEGRATION_PROJECT_NAME = "collision-integration-${env.CI_SAFE_BRANCH}-${env.BUILD_NUMBER}"
          // 운영 image tag.
          // Docker Hub에 push할 image를 main-<commit> 형식으로 추적하기 위해 사용.
          env.GIT_SHORT_SHA = sh(
            script: 'git rev-parse --short=7 HEAD',
            returnStdout: true
          ).trim()

          // main 브랜치 배포 image tag.
          // latest 대신 명확한 commit 기반 tag를 사용해 rollback과 추적을 쉽게 만든다.
          env.IMAGE_TAG = "main-${env.GIT_SHORT_SHA}"
        }

        echo "BRANCH_NAME = ${env.BRANCH_NAME}"
        echo "CHANGE_ID = ${env.CHANGE_ID}"
        echo "GIT_COMMIT = ${env.GIT_COMMIT}"
        echo "COMPOSE_PROJECT_NAME = ${env.COMPOSE_PROJECT_NAME}"
        echo "INTEGRATION_PROJECT_NAME = ${env.INTEGRATION_PROJECT_NAME}"
        echo "IMAGE_TAG = ${env.IMAGE_TAG}"
      }
    }

    stage('Compose Config Check') {
      steps {
        // Compose 최종 설정 검증.
        sh 'sh scripts/ci/ci-compose-config.sh'
      }
    }

    stage('Python Smoke Test') {
      steps {
        // Python 공통 패키지와 최소 테스트 검증.
        sh 'sh scripts/ci/ci-smoke-test.sh'
      }
    }

    stage('Build Images') {
      steps {
        // 기본 CI 대상 이미지 빌드.
        sh 'sh scripts/ci/ci-build.sh'
      }
    }

    stage('Start CI Stack') {
      steps {
        // PostgreSQL과 backend 실행.
        sh 'sh scripts/ci/ci-up.sh'
      }
    }

    stage('Health Check') {
      steps {
        // backend health endpoint 검증.
        sh 'sh scripts/ci/ci-health-check.sh'
      }
    }

    stage('Integration Test') {
      when {
        branch 'main'
      }
      steps {
        // main 브랜치에서만 mock RTSP 기반 inference-backend 통합 흐름을 검증한다.
        // 기본 CI와 통합 테스트 project name을 분리해 cleanup 충돌을 막는다.
        sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" sh scripts/integration/integration-compose-config.sh'

        // 실제 inference Dockerfile을 사용해 통합 테스트 image를 빌드한다.
        // 기본 CI의 lightweight inference와 달리 이 단계는 무겁기 때문에 main에서만 실행한다.
        sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" sh scripts/integration/integration-build.sh'

        // postgres, mock-camera, inference, backend를 통합 테스트 project로 실행한다.
        sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" sh scripts/integration/integration-up.sh'

        // backend와 inference가 실제로 기동됐는지 health endpoint로 확인한다.
        sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" sh scripts/integration/integration-health-check.sh'

        // mock RTSP 수신과 backend /internal/ingest WebSocket 연결 로그를 확인한다.
        sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" sh scripts/integration/integration-log-check.sh'
      }
      post {
        success {
          // 통합 테스트 성공 image만 보존한다.
          // 현재 정책은 최신 성공 main 통합 테스트 image 1개만 유지한다.
          sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" KEEP_RECENT=1 REMOVE_CURRENT_IMAGES=false sh scripts/integration/integration-cleanup.sh'
        }
        failure {
          // 통합 테스트 실패 image는 다음 검증에 재사용되지 않도록 삭제한다.
          // 컨테이너, 네트워크, 테스트 DB volume도 함께 정리한다.
          sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" REMOVE_CURRENT_IMAGES=true sh scripts/integration/integration-cleanup.sh'
        }
        aborted {
          // 중단된 build image도 신뢰하기 어렵기 때문에 실패와 동일하게 삭제한다.
          sh 'COMPOSE_PROJECT_NAME="${INTEGRATION_PROJECT_NAME}" REMOVE_CURRENT_IMAGES=true sh scripts/integration/integration-cleanup.sh'
        }
      }
    }

    stage('Build Release Images') {
      when {
        branch 'main'
      }
      steps {
        // Docker Hub에 push할 운영용 image를 명확한 tag로 빌드한다.
        // CI 내부 project image 이름은 테스트용이므로 운영 image 이름으로 다시 빌드한다.
        sh '''
          set -eu

          docker build \
            -t "${DOCKERHUB_NAMESPACE}/collision-frontend:${IMAGE_TAG}" \
            -f services/frontend/Dockerfile .

          docker build \
            -t "${DOCKERHUB_NAMESPACE}/collision-backend:${IMAGE_TAG}" \
            -f services/backend/Dockerfile .

          docker build \
            -t "${DOCKERHUB_NAMESPACE}/collision-inference:${IMAGE_TAG}" \
            -f services/inference/Dockerfile .

          # mock-camera release image는 통합 테스트와 동일한 testsrc2 기반 Dockerfile을 사용.
          # CI checkout 환경에는 mp4가 없을 수 있으므로 data/video/*.mp4에 의존하지 않는다.
          docker build \
            -t "${DOCKERHUB_NAMESPACE}/collision-mock-camera:${IMAGE_TAG}" \
            -f infra/mediamtx/Dockerfile.integration \
            .
        '''
      }
    }

    stage('Push Images To Docker Hub') {
      when {
        branch 'main'
      }
      steps {
        withCredentials([usernamePassword(
          credentialsId: 'dockerhub-credentials',
          usernameVariable: 'DOCKERHUB_USERNAME',
          passwordVariable: 'DOCKERHUB_TOKEN'
        )]) {
          // Docker Hub access token으로 로그인 후 운영 tag 이미지를 push한다.
          // token은 Jenkins Credential에서 가져오므로 코드에 직접 저장하지 않는다.
          sh '''
            set -eu

            echo "${DOCKERHUB_TOKEN}" | docker login \
              -u "${DOCKERHUB_USERNAME}" \
              --password-stdin

            docker push "${DOCKERHUB_NAMESPACE}/collision-frontend:${IMAGE_TAG}"
            docker push "${DOCKERHUB_NAMESPACE}/collision-backend:${IMAGE_TAG}"
            docker push "${DOCKERHUB_NAMESPACE}/collision-inference:${IMAGE_TAG}"
            docker push "${DOCKERHUB_NAMESPACE}/collision-mock-camera:${IMAGE_TAG}"

            docker logout
          '''
        }
      }
    }

    stage('Deploy Production') {
      when {
        allOf {
          // 운영 배포는 main 브랜치에서만 허용.
          branch 'main'

          // 운영 서버가 준비된 뒤 수동으로 체크한 경우에만 배포 실행.
          expression {
            return params.ENABLE_PROD_DEPLOY == true
          }
        }
      }
      steps {
        withCredentials([string(credentialsId: 'prod-host', variable: 'PROD_HOST')]) {
          sshagent(credentials: ['prod-ssh-key']) {
            // 운영 서버 host는 Jenkins Secret text에서 가져온다.
            // Jenkinsfile에는 운영 서버 IP나 도메인을 직접 남기지 않는다.
            sh '''
              set -eu

              ssh -o StrictHostKeyChecking=no "${PROD_SSH_USER}@${PROD_HOST}" "
                cd ${PROD_DEPLOY_DIR} &&

                if grep -q '^DOCKERHUB_NAMESPACE=' .env.prod; then
                  sed -i 's/^DOCKERHUB_NAMESPACE=.*/DOCKERHUB_NAMESPACE=${DOCKERHUB_NAMESPACE}/' .env.prod;
                else
                  echo 'DOCKERHUB_NAMESPACE=${DOCKERHUB_NAMESPACE}' >> .env.prod;
                fi &&

                if grep -q '^IMAGE_TAG=' .env.prod; then
                  sed -i 's/^IMAGE_TAG=.*/IMAGE_TAG=${IMAGE_TAG}/' .env.prod;
                else
                  echo 'IMAGE_TAG=${IMAGE_TAG}' >> .env.prod;
                fi &&

                sh scripts/deploy/deploy-prod.sh
              "
            '''
          }
        }
      }
    }

    stage('Production Health Check') {
      when {
        allOf {
          // 운영 health check는 운영 배포를 실행한 main 빌드에서만 수행.
          branch 'main'

          // 배포를 건너뛴 빌드에서는 운영 서버 확인도 같이 건너뜀.
          expression {
            return params.ENABLE_PROD_DEPLOY == true
          }
        }
      }
      steps {
        withCredentials([string(credentialsId: 'prod-host', variable: 'PROD_HOST')]) {
          sshagent(credentials: ['prod-ssh-key']) {
            // 운영 서버 host는 Jenkins Secret text에서 가져온다.
            // 배포를 실행한 서버와 같은 대상으로 health check를 수행한다.
            sh '''
              set -eu

              ssh -o StrictHostKeyChecking=no "${PROD_SSH_USER}@${PROD_HOST}" "
                cd ${PROD_DEPLOY_DIR} &&
                sh scripts/deploy/check-prod-health.sh
              "
            '''
          }
        }
      }
    }
  }
  
  post {
    always {
      // 성공/실패와 관계없이 CI 자원 정리.
      sh 'sh scripts/ci/ci-cleanup.sh'
    }

    success {
      echo 'CI 성공: compose 설정, smoke test, backend build, DB 연동, health check 완료'
    }

    failure {
      echo 'CI 실패: Jenkins Console Output에서 실패 stage와 실제 에러 로그 확인 필요'
    }
  }
}