# Integration Test Plan

## 1. 목적

이 문서는 지게차 충돌방지 프로젝트의 2단계 통합 테스트 기준을 정리한다.

현재 1차 통합 테스트는 실제 YOLO/DeepSORT 알고리즘 검증이 아니라, mock RTSP 기반 inference-backend streaming 연결 검증이다.

## 2. 현재 코드 기준

현재 `services/inference/server.py`는 mock RTSP 입력을 읽고 dummy `DetectionFrame`을 생성한다.

현재 흐름은 다음과 같다.

```text
mock-camera
→ inference rtsp_loop
→ dummy DetectionFrame 생성
→ backend_pusher
→ backend /internal/ingest
→ backend fan-out