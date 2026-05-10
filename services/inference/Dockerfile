# ─────────────────────────────────────────────────────────────────────────────
# File: services/inference/Dockerfile
#
# 무엇인가 (What)
# ─────────────────────────────────────────────────────────────────────────────
# inference 컨테이너 빌드 정의 — Python 3.11 + ML 의존성 + FastAPI 서버.
# YOLO + DeepSORT 추론을 담당하는 컨테이너 이미지를 생성한다.
#
# 왜 있는가 (Why)
# ─────────────────────────────────────────────────────────────────────────────
# - backend 와 분리된 별개 이미지 — torch / ultralytics 같은 ~700MB 무거운 ML
#   deps 를 backend 에는 포함시키지 않기 위해.
# - 추론 컨테이너만 따로 GPU 노드로 이동/스케일 가능 (Phase 8 다중 카메라 단계).
# - 보안 표면 최소화 — 모델 추론에 필요한 deps 만 설치 (fastapi/redis 등 API
#   계층 패키지는 [app] 그룹이라 여기선 제외).
#
# 어디에 쓰이는가 (Where)
# ─────────────────────────────────────────────────────────────────────────────
# - docker-compose.yml 의 inference 서비스가 이 Dockerfile 빌드 → 컨테이너 실행.
# - CI 파이프라인이 PR 마다 빌드 검증.
#
# 어떤 상황 (When)
# ─────────────────────────────────────────────────────────────────────────────
# - dev: docker-compose.override.yml 이 bind-mount + --reload 로 hot-reload.
# - prod: 이 파일만으로 빌드된 이미지 그대로 배포.
# - GPU 운영 시: 아래 ⚠ 블록 참고하여 베이스 이미지 교체 필요.
#
# 사용법 (How)
# ─────────────────────────────────────────────────────────────────────────────
#   docker compose build inference                # 빌드만
#   docker compose up inference                   # 빌드 + 실행
#   docker exec -it cd-inference sh               # 컨테이너 안 진입 (디버깅)
#
# 관련 파일 (Related)
# ─────────────────────────────────────────────────────────────────────────────
# - services/inference/server.py    ← 컨테이너 안에서 실행되는 FastAPI 앱
# - pyproject.toml                  ← [inference] optional-dependencies 정의
# - docs/adr/0002-opencv-headless-in-docker.md ← opencv-headless 강제 교체 배경
#
# ─────────────────────────────────────────────────────────────────────────────
# ⚠ GPU 사용 시 베이스 이미지 교체 필요:
#   FROM nvidia/cuda:12.1-cudnn8-runtime-ubuntu22.04
#   + RUN apt-get install -y python3.11 python3-pip ...
#   → torch 가 자동으로 CUDA 를 인식해서 GPU 사용.
#   현재 python:3.11-slim 은 CPU 전용. (PoC / CI 환경에서는 충분)
# ─────────────────────────────────────────────────────────────────────────────

FROM python:3.11-slim

# PYTHONDONTWRITEBYTECODE: .pyc 캐시 파일 생성 안 함 (이미지 크기 절약)
# PYTHONUNBUFFERED:        출력 버퍼링 없이 stdout 즉시 출력 (docker logs 바로 보임)
# PIP_NO_CACHE_DIR:        pip 다운로드 캐시 저장 안 함 (레이어 크기 절약)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# ── Step 1: 공유 패키지 + [inference] deps 설치 ───────────────────────────────
# pyproject.toml / README.md 를 먼저 복사해서 pip install 레이어를 캐시.
# 소스 코드(server.py 등)가 바뀌어도 pyproject.toml 이 그대로면 이 레이어 재사용 → 빠름.
COPY pyproject.toml README.md ./
COPY src/ ./src/

# pip install -e ".[inference]" 분해:
#   -e        editable install. src/ 를 복사하지 않고 포인터 파일(egg-link)만 생성.
#             dev 환경의 bind mount 와 결합 → 파일 저장만 해도 컨테이너에 즉시 반영.
#   [inference] pyproject.toml 의 [project.optional-dependencies] 중 inference 그룹만 설치.
#             (torch, ultralytics, opencv-python-headless, deep-sort-realtime, numpy)
#             torch 는 용량이 크므로 (CPU 빌드 ~700MB) 레이어 캐시가 특히 중요.
#
# ⚠ opencv-python-headless 강제 교체 이유 (ADR 0002 참고):
#   ultralytics 가 자체 의존성으로 opencv-python(GUI 빌드)을 자동 설치한다.
#   GUI 빌드는 libxcb 등 X11 라이브러리를 요구하는데, Docker slim 이미지에는 없어
#   ImportError: libxcb.so.1 으로 서버가 아예 뜨지 않는다.
#   pip install 후 opencv-python 을 제거하고 headless 버전으로 교체하면 해결된다.
RUN pip install --upgrade pip \
    && pip install -e ".[inference]" \
    && pip uninstall -y opencv-python || true \
    && pip install --force-reinstall "opencv-python-headless>=4.9"

# ── Step 2: 서비스 코드 복사 ─────────────────────────────────────────────────
# pyproject.toml 은 그대로고 서비스 코드(server.py)만 바뀐 경우 이 레이어만 무효화.
COPY services/inference/ ./svc/

# inference 서버는 8000 포트 사용 (backend: 8080, frontend: 8501 과 분리)
EXPOSE 8000

# svc/ 를 작업 디렉토리로 설정 → uvicorn 이 server.py 를 바로 찾음.
WORKDIR /app/svc

# server:app → server.py 파일의 app 객체 (backend 는 main:app 과 구분)
# dev 환경에서는 docker-compose.override.yml 이 이 CMD 를 --reload 옵션 버전으로 덮어씀.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
