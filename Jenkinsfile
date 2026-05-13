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
        // Multibranch Pipeline 대상 브랜치 checkout.
        checkout scm
      }
    }

    stage('Prepare CI Context') {
      steps {
        script {
          // 브랜치명에 포함된 / 같은 문자를 Compose project name에 안전한 문자로 변경.
          def safeBranch = env.BRANCH_NAME
            .replaceAll('[^a-zA-Z0-9_-]', '-')
            .toLowerCase()

          // Docker Compose project name은 소문자만 허용하므로 소문자로 고정.
          env.CI_SAFE_BRANCH = safeBranch

          // build별 Compose project 격리.
          env.COMPOSE_PROJECT_NAME = "collision-ci-${env.CI_SAFE_BRANCH}-${env.BUILD_NUMBER}"
        }

        echo "BRANCH_NAME = ${env.BRANCH_NAME}"
        echo "CHANGE_ID = ${env.CHANGE_ID}"
        echo "GIT_COMMIT = ${env.GIT_COMMIT}"
        echo "COMPOSE_PROJECT_NAME = ${env.COMPOSE_PROJECT_NAME}"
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
        // main 브랜치에서만 mock RTSP 기반 inference-backend 통합 흐름 검증.
        sh 'sh scripts/integration/integration-compose-config.sh'
        sh 'sh scripts/integration/integration-build.sh'
        sh 'sh scripts/integration/integration-up.sh'
        sh 'sh scripts/integration/integration-health-check.sh'
        sh 'sh scripts/integration/integration-log-check.sh'
      }
      post {
        success {
          // 통합 테스트 성공 image만 보존한다.
          // 최근 성공 image 2개를 남기고 오래된 main 통합 테스트 image는 자동 정리한다.
          sh 'KEEP_RECENT=2 REMOVE_CURRENT_IMAGES=false sh scripts/integration/integration-cleanup.sh'
        }
        failure {
          // 통합 테스트 실패 image는 다음 검증에 재사용되지 않도록 삭제한다.
          // 컨테이너, 네트워크, 테스트 volume도 함께 정리한다.
          sh 'REMOVE_CURRENT_IMAGES=true sh scripts/integration/integration-cleanup.sh'
        }
        aborted {
          // 중단된 build image도 신뢰하기 어렵기 때문에 실패와 동일하게 삭제한다.
          sh 'REMOVE_CURRENT_IMAGES=true sh scripts/integration/integration-cleanup.sh'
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