## lightweight inference 기본 CI 비판적 리뷰

### 확인한 문제

기본 CI는 inference를 완전히 제외하면 안 된다.
실제 inference 서버의 FastAPI 앱 기동과 health endpoint는 확인해야 한다.

하지만 운영용 inference Dockerfile을 기본 CI에서 사용하면 torch, ultralytics, DeepSORT, CUDA 계열 패키지 때문에 CI가 과하게 무거워진다.

### 수정 판단

기본 CI에서는 실제 `services/inference/server.py`를 실행한다.
단, 환경변수로 RTSP loop와 backend push loop를 끈다.

### 운영 영향 점검

환경변수 기본값을 true로 두므로 기존 로컬/운영 실행은 바뀌지 않는다.
CI에서만 docker-compose.ci.yml이 false 값을 주입한다.

### 남은 과제

실제 YOLO 모델 로드, DeepSORT 동작, RTSP 연결 검증은 통합 테스트와 수동/예약 테스트에서 다룬다.