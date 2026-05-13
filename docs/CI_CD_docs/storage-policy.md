<!-- CI/CD 환경의 Docker 이미지, 캐시, 로그, 운영 데이터를 분리해서 관리하는 정책 문서 -->

# CI/CD Storage Policy

## 1. 목적

이 문서는 지게차 충돌방지 프로젝트의 CI/CD 과정에서 발생하는 Docker 이미지, build cache, volume, 로그, 운영 데이터를 어떻게 분리해서 관리할지 정리한다.

목표는 다음과 같다.

```text
CI 찌꺼기와 운영 데이터를 분리한다.
운영 서버에서 build를 반복하지 않는다.
CI에서 생긴 임시 이미지가 계속 쌓이지 않게 한다.
Jenkins 설정과 운영 데이터는 삭제 대상에서 제외한다.
Docker 정리 명령이 운영 컨테이너나 운영 volume에 영향을 주지 않게 한다.
```

## Integration CI local Docker image retention

통합 테스트는 실제 inference Dockerfile을 사용한다.
이 Dockerfile은 torch, ultralytics, opencv-python-headless, deep-sort-realtime 같은 무거운 의존성을 설치한다.

따라서 통합 테스트 종료 시 image를 매번 삭제하지 않는다.
매번 삭제하면 다음 main 통합 테스트에서 inference image를 다시 빌드해야 하므로 시간이 크게 늘어난다.

현재 정책은 다음과 같다.

- 통합 테스트 성공 시 현재 build image를 보존한다.
- 통합 테스트 실패 시 현재 build image를 삭제한다.
- 성공한 main 통합 테스트 image는 최신 1개 build만 보존한다.
- 1개를 초과한 오래된 성공 image는 자동 삭제한다.
- 자동 비교 검증은 현재 범위에 포함하지 않는다.

자동 삭제 대상 패턴은 다음과 같다.

```text
collision-integration-main-<BUILD_NUMBER>-backend:latest
collision-integration-main-<BUILD_NUMBER>-inference:latest
collision-integration-main-<BUILD_NUMBER>-mock-camera:latest
```