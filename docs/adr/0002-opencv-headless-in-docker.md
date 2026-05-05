# 2. Docker 환경에서 opencv-python-headless 강제 교체

Date: 2026-05-05

## Status

Accepted

## Context

inference 컨테이너는 `python:3.11-slim` 베이스 이미지 위에서 동작한다.
`pyproject.toml`에 `opencv-python-headless`를 명시했음에도 서버 기동 시 다음 에러가 발생했다.

```
ImportError: libxcb.so.1: cannot open shared object file: No such file or directory
```

원인: `ultralytics` 패키지가 자신의 의존성 목록에 `opencv-python`(GUI 빌드)을 포함하고 있다.
pip는 `pyproject.toml`에 `opencv-python-headless`를 명시해도, ultralytics가 요구하는
`opencv-python`을 추가로 설치한다.

- `opencv-python` — GUI 포함 빌드. `libxcb`, `libGL` 등 X11/디스플레이 라이브러리 필요.
- `opencv-python-headless` — GUI 없는 빌드. 카메라 읽기·이미지 처리 기능은 동일. 디스플레이 라이브러리 불필요.

`python:3.11-slim`에는 X11 라이브러리가 없으므로, `opencv-python`이 설치되면 `import cv2` 자체가 실패한다.

## Decision

`Dockerfile`의 pip install 단계 마지막에 `opencv-python`을 제거하고 `opencv-python-headless`로 교체한다.

```dockerfile
RUN pip install --upgrade pip \
    && pip install -e ".[inference]" \
    && pip uninstall -y opencv-python || true \
    && pip install "opencv-python-headless>=4.9"
```

`|| true` 는 opencv-python이 원래 없는 경우(미래 ultralytics 버전에서 의존성 제거 시)에도
빌드가 실패하지 않도록 하는 방어 코드다.

## Consequences

- 서버 환경(Docker)에서 `import cv2`가 정상 동작한다.
- 카메라 프레임 읽기, 이미지 처리 등 OpenCV 기능은 headless에서도 동일하게 지원된다.
- GUI 창 띄우기(`cv2.imshow`)는 headless에서 불가능하지만, 서버 코드에서는 사용하지 않는다.
- ultralytics 버전 업그레이드 시 의존성이 변경될 수 있으므로, 빌드 후 `pip show opencv-python`으로 재확인을 권장한다.
