# Jenkins 서버 인프라 전략 메모

> Jenkins 서버를 어디서, 어떻게 운영할지 결정하기 위한 메모.
> 아직 미결. 팀 상황(비용, 접근 권한)에 따라 선택.

---

## 선택지 비교

| 방법 | 비용 | 셋업 난이도 | 유지보수 | 권장 상황 |
|------|------|------------|---------|----------|
| **AWS EC2** | 월 $15~30 (t3.small) | 중간 | 직접 관리 | 실습/포트폴리오용, 공인 IP 필요 |
| **GCP Compute Engine** | AWS와 비슷 | 중간 | 직접 관리 | GCP 익숙한 경우 |
| **로컬 서버 (팀원 PC)** | 무료 | 쉬움 | 항상 켜둬야 함 | 초기 테스트만. 운영 부적합 |
| **Docker on 기존 서버** | 무료 (서버 이미 있으면) | 쉬움 | 컨테이너 관리 | 이미 서버가 있는 경우 |
| **Jenkins Cloud (CloudBees)** | 유료 | 매우 쉬움 | 관리 불필요 | 팀 예산 있을 때 |

**현재 추천: AWS EC2 t3.small (프리 티어 기간 있으면 t2.micro)**

---

## AWS EC2 권장 스펙

| 항목 | 값 | 이유 |
|------|-----|------|
| 인스턴스 타입 | t3.small (2vCPU, 2GB RAM) | Jenkins + Docker 동시 실행 최소 사양 |
| OS | Ubuntu 22.04 LTS | Jenkins 공식 지원, 안정적 |
| 스토리지 | 30GB gp3 | Docker 이미지 빌드 공간 필요 |
| 보안 그룹 인바운드 | 8080 (Jenkins UI), 22 (SSH) | 22는 팀원 IP만, 8080은 GitHub Actions IP 허용 |

> **주의**: Jenkins UI(8080)는 외부에 완전히 열지 말고 팀원 IP whitelist 또는 VPN 뒤에 두는 게 안전하다.
> GitHub webhook은 GitHub의 IP 대역에서만 오므로 GitHub IP 범위만 허용 가능.
> GitHub IP 대역 확인: <https://api.github.com/meta> 의 `hooks` 배열

---

## Docker로 Jenkins 운영하는 방법 (대안)

별도 서버 없이 기존 서버에 Docker로 Jenkins를 올리는 방법.
Jenkins 자체를 컨테이너로 운영.

```bash
# Jenkins 컨테이너 실행
docker run -d \
  --name jenkins \
  -p 8080:8080 \
  -p 50000:50000 \
  -v jenkins_home:/var/jenkins_home \
  -v /var/run/docker.sock:/var/run/docker.sock \    # 호스트 Docker 사용 가능하게
  jenkins/jenkins:lts
```

> `-v /var/run/docker.sock:/var/run/docker.sock` — Jenkins 컨테이너 안에서 `docker` 명령어가
> 호스트의 Docker 데몬을 쓸 수 있게 해준다. Jenkins에서 `docker compose build` 가 동작하는 원리.

장점: 서버 이미 있으면 추가 비용 없음
단점: Jenkins 컨테이너와 Docker-in-Docker 권한 관리가 복잡해질 수 있음

---

## 보안 고려사항

### 해야 할 것

- [ ] SSH 키 기반 접속만 허용 (비밀번호 로그인 비활성화)
  ```bash
  # /etc/ssh/sshd_config
  PasswordAuthentication no
  ```
- [ ] Jenkins 관리자 계정 강력한 비밀번호 설정
- [ ] Credentials는 Jenkins Credentials Store에만 저장 (코드에 하드코딩 절대 금지)
- [ ] Jenkins 플러그인 정기 업데이트 (보안 패치)
- [ ] 보안 그룹: 22(SSH)는 팀원 IP만 허용

### 하지 말아야 할 것

- Jenkins에 root 권한으로 로그인 (jenkins 계정 사용)
- Docker Hub 비밀번호를 Jenkinsfile에 직접 쓰기
- 8080 포트를 전체 public에 열기

---

## 비용 예시 (AWS EC2 t3.small)

| 항목 | 월 비용 (us-east-1 기준) |
|------|------------------------|
| EC2 t3.small | ~$15 |
| EBS 30GB gp3 | ~$2.4 |
| 데이터 전송 (소량) | ~$1 |
| **합계** | **~$18~20/월** |

프리 티어(신규 계정 첫 12개월): t2.micro 750시간 무료 → Jenkins만 올리면 사실상 무료.
단, t2.micro는 1GB RAM이라 Docker build 시 느릴 수 있음.

---

## 결정 기록

| 날짜 | 결정 | 이유 |
|------|------|------|
| (미결) | 서버 방식 결정 필요 | Phase 5 킥오프 시 팀 논의 |

---

## 참고

- Jenkins 마이그레이션 가이드: [docs/proposals/03-jenkins-migration.md](03-jenkins-migration.md)
- AWS EC2 시작 가이드: <https://docs.aws.amazon.com/ec2/latest/userguide/EC2_GetStarted.html>
- GitHub IP 대역 (webhook): <https://api.github.com/meta>
