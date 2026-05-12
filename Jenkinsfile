pipeline {
  agent any

  options {
    // Jenkins Console Output에 각 로그의 실행 시각 표시.
    timestamps()

    // 같은 브랜치에서 빌드가 동시에 여러 개 실행되지 않도록 제한.
    // Docker 포트와 컨테이너 이름 충돌을 줄이는 목적.
    disableConcurrentBuilds()
  }

  environment {
    // 애플리케이션 기본 Compose 파일.
    APP_COMPOSE_FILE = 'docker-compose.yml'

    // Jenkins CI 실행 시 앱 설정을 덮어쓰는 Compose 파일.
    CI_COMPOSE_FILE = 'docker-compose.ci.yml'

    // docker-compose.ci.yml의 ${FRONTEND_PORT:-18501}에 주입되는 CI 전용 host 포트.
    // 컨테이너 내부 포트는 기존과 동일하게 frontend 80, backend 8080, inference 8000을 사용.
    FRONTEND_PORT = '18501'
    BACKEND_PORT = '18081'
    INFERENCE_PORT = '18000'
  }

  stages {
    stage('Checkout') {
      steps {
        // 멀티브랜치 파이프라인에서 현재 빌드 대상 브랜치의 코드 가져오기.
        checkout scm
      }
    }

    stage('Branch Info') {
      steps {
        // Jenkins가 어떤 브랜치와 커밋을 빌드하는지 확인하기 위한 로그.
        echo "BRANCH_NAME = ${env.BRANCH_NAME}"
        echo "CHANGE_ID = ${env.CHANGE_ID}"
        echo "GIT_COMMIT = ${env.GIT_COMMIT}"
      }
    }

    stage('Docker Compose Config Check') {
      steps {
        // 기본 앱 compose와 CI override를 합친 최종 설정 검증.
        // compose 문법 오류, 포트 매핑, 환경변수 병합 결과를 빌드 전에 확인.
        sh 'docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} config'
      }
    }

    stage('Python Smoke Test') {
      steps {
        sh '''
          # 테스트 전용 임시 이미지 이름.
          SMOKE_IMAGE="collision-ci-smoke:build-${BUILD_NUMBER}"

          # Jenkins workspace에 임시 Dockerfile 생성.
          SMOKE_DOCKERFILE=".ci-smoke.Dockerfile"

          # Python 공통 패키지와 최소 테스트만 검증하는 임시 Dockerfile 작성.
          # 아직 backend/inference 전체 통합 테스트 전 단계이므로 smoke test만 수행.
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

          # 테스트 이미지 빌드.
          docker build -t "$SMOKE_IMAGE" -f "$SMOKE_DOCKERFILE" .

          # pytest 실행.
          docker run --rm "$SMOKE_IMAGE"
        '''
      }
    }

    /*
    stage('Frontend Lint and Build') {
      steps {
        dir('services/frontend') {
          sh '''
            # 추후 프론트 구현이 본격화되면 활성화.
            # package-lock.json이 안정적으로 관리되면 npm install보다 npm ci 권장.
            npm ci

            # TypeScript 타입 검사.
            npm run lint

            # Vite production build 검증.
            npm run build
          '''
        }
      }
    }
    */

    /*
    stage('Python Lint') {
      steps {
        sh '''
          # 추후 Python 코드 스타일 기준이 합의되면 활성화.
          # 현재는 기존 코드가 ruff/black 기준을 모두 만족하지 않을 수 있어 주석 처리.
          LINT_IMAGE="collision-ci-python-lint:build-${BUILD_NUMBER}"
          LINT_DOCKERFILE=".ci-python-lint.Dockerfile"

          printf '%s\\n' \
            'FROM python:3.11-slim' \
            'WORKDIR /workspace' \
            'COPY pyproject.toml README.md ./' \
            'COPY src/ ./src/' \
            'COPY services/ ./services/' \
            'COPY tests/ ./tests/' \
            'RUN python -m pip install --upgrade pip' \
            'RUN pip install -e ".[dev,app]"' \
            'CMD ["sh", "-c", "ruff check src services tests && black --check src services tests"]' \
            > "$LINT_DOCKERFILE"

          docker build -t "$LINT_IMAGE" -f "$LINT_DOCKERFILE" .
          docker run --rm "$LINT_IMAGE"
        '''
      }
    }
    */

    stage('Build App Images') {
      steps {
        // Jenkins 자기 자신은 빌드 대상에서 제외.
        // CI 대상은 애플리케이션 서비스인 frontend, backend, inference.
        sh 'docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} build frontend backend inference'
      }
    }

    stage('Start App Services') {
      steps {
        // health check에 필요한 backend와 inference만 먼저 실행.
        // frontend는 아직 UI 구현 전이므로 현재 단계에서는 기동 검증 대상에서 제외.
        sh 'docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} up -d inference backend'
      }
    }

    stage('Backend Health Check') {
      steps {
        sh '''
          # backend 서버 기동 대기.
          sleep 10

          # backend 컨테이너 내부에서 자신의 health endpoint 확인.
          # 컨테이너 내부 localhost 기준이므로 포트는 8080 사용.
          docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} exec -T backend \
            python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=10); print(r.status, r.read().decode())"
        '''
      }
    }

    stage('Inference Health Check') {
      steps {
        sh '''
          # inference 컨테이너 내부에서 자신의 health endpoint 확인.
          # 컨테이너 내부 localhost 기준이므로 포트는 8000 사용.
          docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} exec -T inference \
            python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=10); print(r.status, r.read().decode())"
        '''
      }
    }

    /*
    stage('Frontend Health Check') {
      steps {
        sh '''
          # 추후 프론트 화면 구현 후 활성화.
          # frontend 컨테이너가 Nginx로 정적 파일을 정상 서빙하는지 확인.
          docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} up -d frontend

          sleep 5

          docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} exec -T frontend \
            sh -c "wget -qO- http://127.0.0.1/ || exit 1"
        '''
      }
    }
    */
  }

  post {
    always {
      // CI 성공/실패와 관계없이 앱 컨테이너와 임시 이미지를 정리.
      // docker compose down을 쓰지 않는 이유는 Jenkins 실행 환경과 섞일 가능성을 줄이기 위함.
      sh '''
        docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} stop frontend backend inference || true
        docker compose -f ${APP_COMPOSE_FILE} -f ${CI_COMPOSE_FILE} rm -f frontend backend inference || true

        docker rmi "collision-ci-smoke:build-${BUILD_NUMBER}" || true
        docker rmi "collision-ci-python-lint:build-${BUILD_NUMBER}" || true

        rm -f .ci-smoke.Dockerfile || true
        rm -f .ci-python-lint.Dockerfile || true
      '''
    }

    success {
      echo 'CI 성공: compose 설정 확인, Python smoke test, 앱 이미지 빌드, backend/inference health check 완료'
    }

    failure {
      echo 'CI 실패: Jenkins Console Output에서 실패 stage와 실제 에러 로그 확인 필요'
    }
  }
}