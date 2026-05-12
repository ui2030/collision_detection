# EC2 배포 문서

## 1. 목적

이 문서는 지게차 충돌방지 프로젝트를 EC2 서버에서 Docker Compose 기반으로 실행하는 방법을 정리합니다.

현재 단계의 목표는 Jenkins 자동 배포가 아니라 EC2 수동 배포 검증입니다.

## 2. 배포 구조

```text
EC2
├─ frontend container
├─ backend container
└─ inference container