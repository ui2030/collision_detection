#!/bin/sh
# Python 공통 패키지와 최소 smoke test를 Docker 안에서 실행하는 스크립트

set -e

SMOKE_IMAGE="collision-ci-smoke:latest"
SMOKE_DOCKERFILE=".ci-smoke.Dockerfile"

# smoke test용 임시 Dockerfile 생성.
cat > "${SMOKE_DOCKERFILE}" <<'EOF'
FROM python:3.11-slim
WORKDIR /workspace

# 패키지 설치에 필요한 기본 파일 복사.
COPY pyproject.toml README.md ./

# 공통 Python 소스와 테스트 코드 복사.
COPY src/ ./src/
COPY tests/ ./tests/

# 테스트 의존성 설치.
RUN python -m pip install --upgrade pip
RUN pip install -e ".[dev]"

# 최소 smoke test 실행.
CMD ["pytest", "-q", "tests/test_smoke.py"]
EOF

# smoke test 이미지 빌드.
docker build -t "${SMOKE_IMAGE}" -f "${SMOKE_DOCKERFILE}" .

# smoke test 실행.
docker run --rm "${SMOKE_IMAGE}"