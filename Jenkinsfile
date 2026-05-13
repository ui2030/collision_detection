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

  environment {
    // 기본 Compose 파일.
    APP_COMPOSE_FILE = 'docker-compose.yml'

    // CI 전용 Compose override 파일.
    CI_COMPOSE_FILE = 'docker-compose.ci.yml'

    // main 브랜치 통합 테스트 전용 Compose override 파일.
    INTEGRATION_COMPOSE_FILE = 'docker-compose.integration.yml'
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

        // 통합 테스트 mediamtx 설정이 파일로 checkout 되었는지 확인한다.
        // 이 경로가 디렉터리면 mock-camera가 /mediamtx.yml을 읽지 못한다.
        sh '''
          test -f infra/mediamtx/mediamtx.integration.yml
          test ! -d infra/mediamtx/mediamtx.integration.yml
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
        }

        echo "BRANCH_NAME = ${env.BRANCH_NAME}"
        echo "CHANGE_ID = ${env.CHANGE_ID}"
        echo "GIT_COMMIT = ${env.GIT_COMMIT}"
        echo "COMPOSE_PROJECT_NAME = ${env.COMPOSE_PROJECT_NAME}"
        echo "INTEGRATION_PROJECT_NAME = ${env.INTEGRATION_PROJECT_NAME}"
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