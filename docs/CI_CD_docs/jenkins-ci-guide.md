<!-- Jenkins 기반 CI 실행 구조를 설명하는 문서 -->

# Jenkins CI Guide

## CI 기준

이 프로젝트는 Jenkins를 공식 CI 도구로 사용한다.
GitHub Actions는 사용하지 않는다.

## CI 실행 흐름

1. 개발자가 feature 또는 fix 브랜치에 push한다.
2. GitHub webhook이 Jenkins Multibranch Pipeline을 호출한다.
3. Jenkins가 해당 브랜치의 Jenkinsfile을 실행한다.
4. Jenkins가 Docker Compose 설정을 검증한다.
5. Jenkins가 Python smoke test를 실행한다.
6. Jenkins가 필요한 서비스 이미지를 빌드한다.
7. Jenkins가 PostgreSQL과 backend를 실행한다.
8. Jenkins가 backend health check를 수행한다.
9. 성공 또는 실패와 관계없이 CI 컨테이너, 네트워크, 볼륨을 정리한다.

## 기본 CI에서 하지 않는 것

기본 CI에서는 다음 검증을 수행하지 않는다.

- 실제 RTSP 스트림 연결 검증
- YOLO 모델 로딩 검증
- DeepSORT tracking 검증
- 장시간 영상 추론 검증
- 운영 서버 배포

이 검증들은 무겁기 때문에 별도 integration test 또는 수동 검증으로 분리한다.

## PostgreSQL 처리 기준

backend는 시작 시점에 DB 연결과 테이블 생성을 수행한다.
따라서 backend health check를 위해 PostgreSQL은 CI에 포함한다.

단, CI DB는 테스트용 임시 DB이므로 CI 종료 후 다음 명령으로 삭제한다.

```bash
docker compose -p "$COMPOSE_PROJECT_NAME" -f docker-compose.yml -f docker-compose.ci.yml down -v --remove-orphans