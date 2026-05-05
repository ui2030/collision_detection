# ─────────────────────────────────────────────────────────────────────────────
# Frontend 컨테이너 Dockerfile
# 역할: Streamlit 대시보드 (영상 업로드 UI, 충돌 이벤트 표시)
# 설치 그룹: [app] — streamlit, fastapi, uvicorn, httpx, redis, pandas 등
#            ML 라이브러리(torch 등)는 포함 안 함 → inference 컨테이너 전담
#
# ※ Streamlit 은 자체 내장 서버를 포함하므로 uvicorn 없이 직접 실행.
#   CMD = ["streamlit", "run", "app.py", ...]
# ─────────────────────────────────────────────────────────────────────────────

FROM python:3.11-slim

# PYTHONDONTWRITEBYTECODE: .pyc 캐시 파일 생성 안 함 (이미지 크기 절약)
# PYTHONUNBUFFERED:        출력 버퍼링 없이 stdout 즉시 출력 (docker logs 바로 보임)
# PIP_NO_CACHE_DIR:        pip 다운로드 캐시 저장 안 함 (레이어 크기 절약)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# ── Step 1: 공유 패키지 + [app] deps 설치 ────────────────────────────────────
# pyproject.toml / README.md 를 먼저 복사해서 pip install 레이어를 캐시.
# 소스 코드(app.py 등)가 바뀌어도 pyproject.toml 이 그대로면 이 레이어 재사용 → 빠름.
COPY pyproject.toml README.md ./
COPY src/ ./src/

# pip install -e ".[app]" 분해:
#   -e    editable install. src/ 를 복사하지 않고 포인터 파일(egg-link)만 생성.
#         dev 환경의 bind mount 와 결합 → 파일 저장만 해도 컨테이너에 즉시 반영.
#   [app] pyproject.toml 의 [project.optional-dependencies] 중 app 그룹만 설치.
#         (fastapi, uvicorn[standard], httpx, python-multipart, redis, streamlit, pandas)
RUN pip install --upgrade pip && pip install -e ".[app]"

# ── Step 2: 서비스 코드 복사 ─────────────────────────────────────────────────
# pyproject.toml 은 그대로고 서비스 코드(app.py)만 바뀐 경우 이 레이어만 무효화.
COPY services/frontend/ ./svc/

# Streamlit 기본 포트 8501
EXPOSE 8501

WORKDIR /app/svc

# streamlit run: Streamlit 내장 서버로 app.py 를 실행.
# --server.port: 포트 지정 (기본값도 8501 이지만 명시)
# --server.address=0.0.0.0: 컨테이너 외부에서 접근 가능하도록 모든 인터페이스에서 수신.
#                            127.0.0.1 로 하면 컨테이너 안에서만 접근 가능.
# dev 환경에서는 docker-compose.override.yml 이 bind mount 로 app.py 를 실시간 반영.
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
