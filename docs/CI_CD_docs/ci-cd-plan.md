<!-- Jenkins 기반 CI/CD 수정 계획을 정리하는 문서 -->

# CI/CD 수정 계획

## 목표

이 프로젝트의 CI는 Jenkins만 사용한다.
GitHub Actions는 CI 실행 도구로 사용하지 않는다.

## 현재 문제

- CI에서 frontend, backend, inference host port를 열고 있어 포트 충돌 가능성이 있다.
- PostgreSQL이 새로 추가되었지만 CI cleanup 대상에 명확히 포함되어 있지 않다.
- Jenkins build마다 Docker Compose project가 분리되지 않아 컨테이너, 네트워크, 볼륨 충돌 가능성이 있다.
- 기본 CI에서 inference 이미지까지 매번 빌드하면 torch, ultralytics, DeepSORT 의존성 때문에 검증 시간이 길어진다.
- 기존 Jenkins 문서는 현재 방향성과 맞지 않아 새 구조 기준으로 재작성한다.

## 수정 방향

- Jenkinsfile에서 build별 Compose project name을 생성한다.
- CI compose에서는 host port를 모두 제거한다.
- PostgreSQL은 backend 실행에 필요하므로 CI에 포함한다.
- CI 종료 시 `docker compose down -v --remove-orphans`로 테스트 컨테이너와 볼륨을 정리한다.
- 기본 CI는 빠른 검증 중심으로 유지한다.
- YOLO, DeepSORT, RTSP 검증은 기본 CI가 아니라 별도 integration 단계로 분리한다.


## 통합 테스트 image 보존 정책

통합 테스트 image는 통합 테스트 성공 여부에 따라 다르게 처리한다.

성공한 경우는 다음과 같이 처리한다.

- 현재 build image를 보존한다.
- 최근 성공 main 통합 테스트 image 2개만 유지한다.
- 2개를 초과한 오래된 성공 image는 자동 삭제한다.

실패한 경우는 다음과 같이 처리한다.

- 현재 build image를 삭제한다.
- 실패 image가 다음 통합 테스트에서 재사용되지 않도록 한다.
- Docker build cache는 삭제하지 않는다.

이 정책은 Jenkins 서버 로컬 Docker image에만 적용한다.
Registry image는 추후 ECR Lifecycle Policy로 별도 관리한다.