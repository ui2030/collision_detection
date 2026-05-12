# Jenkins 컨테이너에서 Docker CLI와 Docker Compose를 사용할 수 있게 구성하는 이미지
FROM jenkins/jenkins:lts-jdk21

# 관리자 계정으로 변경
USER root

# GitHub 코드 가져오기, Docker 저장소 등록에 필요한 기본 도구 설치
# 설치 가능한 프로그램 목록을 최신으로 갱신 && 필요한 프로그램을 자동 yes로 설치
RUN apt-get update && apt-get install -y \
    # HTTPS 인증서 관련 도구
    ca-certificates \
    # 인터넷 주소에서 파일을 다운로드 할 때 쓰는 도구
    curl \
    # 소프트웨어 저장소의 신뢰성을 확인하는 키 관련 도구
    gnupg \
    # 배포판 버전 정보를 확인하는 도구
    lsb-release \
    # GitHub 코드 가져오기용 Git 도구
    git \
    # 설치 후 남은 임시 패키지 목록을 지워 이미지 용량 줄임
    && rm -rf /var/lib/apt/lists/*

# Docker 공식 저장소 키 저장 폴더 생성
RUN install -m 0755 -d /etc/apt/keyrings

# Docker 공식 GPG 키 등록
RUN curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
    && chmod a+r /etc/apt/keyrings/docker.asc

# Docker CLI 설치를 위한 Docker 공식 저장소 등록
RUN echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list

# Jenkins 컨테이너 안에서 docker / docker compose 명령어 사용
RUN apt-get update && apt-get install -y \
    # Docker CLI 도구 설치
    docker-ce-cli \
    # Docker Compose 플러그인 설치
    docker-compose-plugin \
    # 설치 후 남은 임시 패키지 목록을 지워 이미지 용량 줄임
    && rm -rf /var/lib/apt/lists/*

# Jenkins 사용자로 다시 변경
USER jenkins