# Docker 포트 매핑 — 컨테이너 ↔ 호스트 사이의 다리

> "컨테이너 안에서 띄운 서버에 호스트 브라우저로 접속하려면 어떻게?" 의 답.

## 1. 왜 필요한가

Docker 컨테이너는 **격리된 네트워크 공간**을 가진다. 컨테이너 안에서 8080 포트로
서버를 띄워도, 호스트에서 `localhost:8080` 으로 접속하면 안 닿는다 — 호스트의
8080 포트와 컨테이너의 8080 포트는 별개의 공간이기 때문.

이 둘 사이를 연결하는 게 **포트 매핑 (port mapping / publishing)**.

```
[호스트 localhost:8080]  ←──── 매핑이 없으면 단절 ────→  [컨테이너 :8080]
```

```
[호스트 localhost:8080]  ←──── 매핑이 있으면 연결 ────→  [컨테이너 :8080]
                            (-p 8080:8080)
```

## 2. 문법

### `docker run -p`

```bash
docker run -p 8080:8080 my-image
        # 호스트포트:컨테이너포트
```

다른 호스트 포트로 매핑할 수도 있다:

```bash
docker run -p 9000:8080 my-image
# 호스트의 9000 → 컨테이너의 8080
# 브라우저: http://localhost:9000
```

### docker-compose.yml

```yaml
services:
  backend:
    ports:
      - "8080:8080" # 호스트:컨테이너
      - "${BACKEND_PORT:-8080}:8080" # 환경변수로 호스트 포트 변경 가능
```

우리 프로젝트의 [docker-compose.yml](../../docker-compose.yml) 가 이 패턴.

## 3. `localhost` 의 함정 — **두 가지 다른 의미**

`localhost` 는 항상 "**자기 자신**" 을 가리키는 별명. 문제는 "자기 자신" 의 기준이
**누가 말하느냐에 따라 다르다**는 것.

| 어디서 `localhost` 라고 했나           | 가리키는 곳           |
| -------------------------------------- | --------------------- |
| 호스트 (당신의 Mac) 의 터미널/브라우저 | 호스트 자기 자신      |
| 컨테이너 안의 프로세스                 | 그 컨테이너 자기 자신 |

이 차이가 가장 자주 막히는 함정. 컨테이너 안에서 `localhost:8080` 호출하면
**호스트의 8080 이 아니라 그 컨테이너의 8080** 을 가리킨다.

## 4. 실제 시나리오 — 우리 프로젝트 기준

### 시나리오 A: backend Docker + frontend 호스트 npm ✅

```
[Mac (호스트)]
│
├── 브라우저 ──── http://localhost:5173 ──┐
│                                          │
├── Vite dev server (npm run dev)  ◄───────┘
│   포트 5173 (호스트에서 직접 listen)
│   │
│   └── proxy: localhost:8080  ──┐
│                                 │
└── Docker                       │
    └── backend container        │
        :8080 ◄─ 매핑 8080:8080 ──┘
```

**왜 되는가**:

- Vite 가 호스트에서 돌아가니까 Vite 의 `localhost:8080` = 호스트 8080
- 호스트 8080 은 docker-compose ports 매핑으로 backend 컨테이너 8080 과 연결
- 결과: Vite proxy → 호스트:8080 → backend 컨테이너 ✓

### 시나리오 B: backend 호스트 uvicorn + frontend 호스트 npm ✅

```
[Mac (호스트)]
├── Vite dev server  포트 5173
│   └── proxy: localhost:8080 ──→ uvicorn 직결
└── uvicorn          포트 8080 (호스트에서 직접 listen)
```

매핑 자체가 없음. 둘 다 호스트에서 돌아가니까 `localhost:8080` 으로 그냥 닿음.

### 시나리오 C: 둘 다 Docker (`docker compose up`) ⚠

```
[Mac (호스트)]
└── Docker 네트워크
    ├── frontend container
    │   Vite dev :5173
    │   └── proxy: localhost:8080  ← ❌ 컨테이너 자기 자신 가리킴!
    │
    └── backend container :8080
```

**왜 안 되는가**:

- frontend 컨테이너 안에서 `localhost:8080` 은 frontend 컨테이너 자기 자신
- backend 컨테이너로 가려면 다른 방법 필요

**해결**: Docker 서비스명으로 호출 (다음 섹션).

## 5. 더 나은 패턴 — Docker network + 서비스명 통신

`docker-compose.yml` 의 같은 `networks` 안에 있는 컨테이너끼리는 **서비스명을
hostname 으로** 호출할 수 있다.

```yaml
services:
  backend:
    networks: [cd-net]
  frontend:
    networks: [cd-net]
networks:
  cd-net:
    driver: bridge
```

이 설정에서 frontend 컨테이너가:

- `http://backend:8080/health` → backend 컨테이너의 8080 으로 닿음 ✓
- `http://localhost:8080/health` → frontend 컨테이너 자기 자신 (실패)

**우리 프로젝트의 nginx.conf** 가 이 패턴:

```nginx
location /api/ {
    proxy_pass http://backend:8080/;   # ← 'backend' 는 docker-compose 서비스명
}
```

prod 모드 (Nginx) 에선 이게 동작. dev 모드 (Vite) 에서도 `vite.config.ts` 의
proxy target 을 `http://backend:8080` (서비스명) 으로 설정해두면 컨테이너 안에서도 동작한다.

### 5-1. `cd-net` 은 누가 만드나? — Compose 의 네트워크 자동 생성

`docker compose up` 했을 때, `docker network create cd-net` 같은 명령을 따로
안 쳤는데도 통신이 되는 이유는 **Compose 가 알아서 만들어주기 때문**.

동작 순서 (한 번의 `docker compose up` 안에서):

1. Compose 파일의 **top-level `networks:` 블록**을 읽음
2. 해당 이름의 네트워크가 **이미 있으면 재사용**, 없으면 **`bridge` 드라이버로 생성**
3. 생성되는 실제 이름은 `<프로젝트명>_<네트워크명>` — 우리 프로젝트는
   `collision_detection_cd-net`
   - 프로젝트명 기본값은 compose 파일이 있는 폴더명. `-p myproj` 옵션이나
     `COMPOSE_PROJECT_NAME` 환경변수로 override 가능.
4. 각 서비스의 `networks: - cd-net` 에 맞춰 컨테이너를 attach
5. 컨테이너 안의 DNS resolver 에 다른 서비스명들을 등록 (이걸로 `http://backend:8080` 가 동작)

확인 명령:

```bash
docker network ls | grep cd-net
# → collision_detection_cd-net   bridge   local

docker network inspect collision_detection_cd-net
# Containers 항목에 backend / frontend / inference / postgres 가 보여야 정상
```

### 5-2. top-level `networks:` 선언이 빠지면?

서비스 안에서 `networks: - cd-net` 만 쓰고 top-level 선언이 없으면 Compose 가 거부:

```text
service "backend" refers to undefined network cd-net
```

→ **반드시 top-level 에도 `networks: cd-net:` 가 있어야** 자동 생성 대상이 됨.

### 5-3. `networks:` 를 아예 안 쓰면?

서비스 어디에도 `networks:` 가 없으면 Compose 가 **default 네트워크**
(`<프로젝트명>_default`) 를 자동 생성하고 모든 서비스를 거기 붙임. 서비스명 DNS 도
똑같이 동작.

→ 그럼 왜 `cd-net` 을 굳이 명시했나? **이름을 명확히** (디버깅·로그 식별 쉬움) +
나중에 여러 네트워크 분리 (예: `cd-net` + `db-net` 으로 DB 격리) 로 확장할 여지를
열어둔 것.

### 5-4. 라이프사이클 — 언제 사라지나?

| 명령                       | 네트워크                | 볼륨 (`pg_data`)        |
| -------------------------- | ----------------------- | ----------------------- |
| `docker compose stop`      | 유지                    | 유지                    |
| `docker compose down`      | **제거**                | 유지                    |
| `docker compose down -v`   | 제거                    | **제거**                |
| `docker compose up` (재실행) | 없으면 재생성, 있으면 재사용 | 항상 재사용             |

볼륨은 `-v` 가 있어야 지워지지만 **네트워크는 `down` 만으로 사라진다** — 헷갈리지
말 것.

### 5-5. `external: true` — 외부 네트워크 재사용

여러 compose 프로젝트가 **하나의 공통 네트워크** 를 공유해야 할 때 사용:

```yaml
networks:
  cd-net:
    external: true   # Compose 가 만들지 않음, 이미 있어야 함
```

이 경우 사용자가 미리 `docker network create cd-net` 으로 만들어둬야 하고,
`docker compose down` 으로도 **삭제되지 않음**. 우리 프로젝트는 지금
external 안 쓰므로 **항상 자동 생성/삭제 모드**.

## 6. 자주 막히는 케이스 체크리스트

| 증상                                         | 원인                                       | 해결                                                                    |
| -------------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------- |
| 호스트 브라우저에서 `localhost:8080` 안 닿음 | docker-compose 의 `ports` 매핑 누락        | `ports: ["8080:8080"]` 추가                                             |
| 매핑은 있는데 안 닿음                        | 컨테이너 안 서버가 `127.0.0.1` 에만 listen | `0.0.0.0` 으로 listen — `uvicorn --host 0.0.0.0`, Vite `--host 0.0.0.0` |
| 컨테이너 → 컨테이너 통신 실패                | `localhost` 사용 (자기 자신 가리킴)        | 서비스명 사용 (`http://backend:8080`)                                   |
| 같은 호스트 포트에 여러 서비스               | 두 컨테이너가 같은 호스트 포트 매핑        | 한쪽 호스트 포트 변경 (`9000:8080`)                                     |
| Mac 에서 가끔 5000 포트 안 됨                | macOS 의 AirPlay Receiver 가 5000 점유     | 시스템 설정에서 끄거나 다른 포트 사용                                   |

## 7. 우리 프로젝트의 포트 정리

| 서비스                 | 컨테이너 포트 | 호스트 매핑 (default)     | 비고                                    |
| ---------------------- | ------------- | ------------------------- | --------------------------------------- |
| frontend (prod, Nginx) | 80            | `${FRONTEND_PORT:-8501}`  | docker-compose.yml                      |
| frontend (dev, Vite)   | 5173          | 5173                      | docker-compose.override.yml `!override` |
| backend (FastAPI)      | 8080          | `${BACKEND_PORT:-8080}`   |                                         |
| inference (FastAPI)    | 8000          | `${INFERENCE_PORT:-8000}` | MJPEG + WS                              |
| mock-camera (mediamtx) | 8554          | 8554                      | RTSP                                    |

호스트 포트는 환경변수로 override 가능 — 다른 서비스와 충돌 시 변경.

## 8. 디버깅 팁

### 컨테이너 안에서 실제로 listen 중인지 확인

```bash
docker exec -it cd-backend sh -c "netstat -tlnp || ss -tlnp"
# tcp  0.0.0.0:8080  LISTEN  → 외부 접근 가능
# tcp  127.0.0.1:8080  LISTEN  → 컨테이너 내부에서만 접근 가능 (포트 매핑 무용)
```

### 호스트에서 매핑 확인

```bash
docker port cd-backend
# 8080/tcp -> 0.0.0.0:8080
```

### 컨테이너 → 컨테이너 통신 테스트

```bash
docker exec -it cd-frontend sh -c "wget -qO- http://backend:8080/health"
# {"status":"ok","service":"backend"}
```

## 9. 요약

- 컨테이너 격리 네트워크라 **포트 매핑 없으면 호스트에서 못 닿음**.
- `localhost` 는 **누가 말하느냐에 따라 의미가 달라짐** (호스트의 localhost vs 컨테이너의 localhost).
- 컨테이너 ↔ 컨테이너 통신은 **서비스명 (Docker network)** 사용. `localhost` 쓰면 자기 자신.
- 우리 프로젝트는 backend Docker + frontend 호스트 dev 조합으로 작업 중.
- 풀 Docker 모드 (모든 서비스 컨테이너) 는 vite.config.ts 환경변수화 후 가능.

## 관련 파일

- [`docker-compose.yml`](../../docker-compose.yml) — prod/공통 ports
- [`docker-compose.override.yml`](../../docker-compose.override.yml) — dev 전용 매핑
- [`services/frontend/vite.config.ts`](../../services/frontend/vite.config.ts) — dev proxy (`backend:8080` 서비스명 사용)
- [`services/frontend/nginx.conf`](../../services/frontend/nginx.conf) — prod proxy (서비스명 사용)

---

## 보너스: DBeaver 로 PostgreSQL 접속하기

컨테이너 안 PostgreSQL 에 GUI 클라이언트로 접속할 때도 같은 포트 매핑 원리가 적용된다.

`docker-compose.yml` 의 postgres 서비스:

```yaml
ports:
  - "${POSTGRES_PORT:-5432}:5432"
```

DBeaver (호스트에서 실행) 에서 접속 정보:

| 항목     | 값          | 이유                                     |
| -------- | ----------- | ---------------------------------------- |
| Host     | `localhost` | DBeaver 는 호스트에서 실행 → 호스트 5432 |
| Port     | `5432`      | 호스트 포트 매핑                         |
| Database | `collision` | 초기 DB 이름                             |
| User     | `collision` | 초기 superuser                           |
| Password | `collision` | 초기 password                            |

> `postgres` 라고 입력하면 안 된다 — `postgres` 는 Docker 네트워크 안 서비스명이므로
> 호스트의 DBeaver 에선 해석 불가.

### `No database selected` 에러 발생 시

DBeaver 에서 연결 후 SQL 편집창에서 쿼리를 날리면 이 에러가 날 수 있다.
왼쪽 트리 → `Databases` → `collision` 우클릭 → **Set Active** 로 활성 DB 를 고정하면 해결된다.
