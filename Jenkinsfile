pipeline {
  agent any

  options {
    // 로그에 시간 표시
    timestamps()

    // 같은 브랜치에서 빌드가 겹치지 않게 제한
    disableConcurrentBuilds()
  }

  environment {
    // CI에서는 개발용 override 파일이 섞이지 않도록 기본 compose 파일만 사용
    COMPOSE_FILE = 'docker-compose.yml'
  }

  stages {
    stage('Checkout') {
      steps {
        // 멀티브랜치 파이프라인 기준 현재 브랜치 코드 가져오기
        checkout scm
      }
    }

    stage('Branch Info') {
      steps {
        // 현재 어떤 브랜치가 Jenkins에서 실행 중인지 확인
        echo "BRANCH_NAME = ${env.BRANCH_NAME}"
        echo "CHANGE_ID = ${env.CHANGE_ID}"
        echo "GIT_COMMIT = ${env.GIT_COMMIT}"
      }
    }

    stage('Docker Compose Config Check') {
      steps {
        // compose 문법 확인
        sh 'docker compose -f ${COMPOSE_FILE} config'
      }
    }

    stage('Build App Images') {
      steps {
        // Jenkins 자기 자신 제외, 앱 서비스만 빌드
        sh 'docker compose -f ${COMPOSE_FILE} build frontend backend inference'
      }
    }

    stage('Python Smoke Test') {
      steps {
        sh '''
          SMOKE_IMAGE="collision-ci-smoke:build-${BUILD_NUMBER}"
          SMOKE_DOCKERFILE=".ci-smoke.Dockerfile"

          printf '%s\\n' \
            'FROM python:3.11-slim' \
            'WORKDIR /workspace' \
            'COPY pyproject.toml README.md ./' \
            'COPY src/ ./src/' \
            'COPY tests/ ./tests/' \
            'RUN python -m pip install --upgrade pip' \
            'RUN pip install -e ".[dev]"' \
            'CMD ["pytest"]' \
            > "$SMOKE_DOCKERFILE"

          docker build -t "$SMOKE_IMAGE" -f "$SMOKE_DOCKERFILE" .
          docker run --rm "$SMOKE_IMAGE"
        '''
      }
    }

    stage('Backend Health Check') {
      steps {
        sh '''
          docker compose -f ${COMPOSE_FILE} up -d inference backend

          echo "backend 기동 대기"
          sleep 10

          docker compose -f ${COMPOSE_FILE} exec -T backend \
            python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=10); print(r.status, r.read().decode())"
        '''
      }
    }

    stage('Inference Health Check') {
      steps {
        sh '''
          docker compose -f ${COMPOSE_FILE} exec -T inference \
            python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=10); print(r.status, r.read().decode())"
        '''
      }
    }
  }

  post {
    always {
      // Jenkins 서비스는 같은 compose 파일에 있으므로 docker compose down 금지
      // 앱 서비스만 정리
      sh '''
        docker compose -f ${COMPOSE_FILE} stop frontend backend inference || true
        docker compose -f ${COMPOSE_FILE} rm -f frontend backend inference || true
        docker rmi "collision-ci-smoke:build-${BUILD_NUMBER}" || true
        rm -f .ci-smoke.Dockerfile || true
      '''
    }

    success {
      echo 'CI 성공: compose 설정 확인, 앱 이미지 빌드, 테스트, 헬스체크 완료'
    }

    failure {
      echo 'CI 실패: Jenkins Console Output에서 실패 단계 확인 필요'
    }
  }
}
