# Node base image (alpine vs slim) + rollup/npm native deps 함정

> 2026-05-22 frontend 컨테이너 빌드 실패 디버깅 노트.
> PR #86 (frontend 대시보드) 머지 후 `docker compose up --build` 가 두 번 연속 실패한 사례.

## 1. 무슨 일이 일어났나

### 증상

```
Error: Cannot find module @rollup/rollup-linux-arm64-musl.
npm has a bug related to optional dependencies (https://github.com/npm/cli/issues/4828).
Please try `npm i` again after removing both package-lock.json and node_modules directory.
```

→ Dockerfile 의 `npm run build` 단계에서 죽음. vite 가 내부적으로 쓰는 rollup 이 자기 native binary 못 찾는다는 에러.

### 시도한 fix 와 결과

| 시도 | 결과 | 이유 |
|---|---|---|
| 1. lock 삭제 후 재설치 (`rm -f package-lock.json && npm install`) | ❌ 동일 에러 | npm 버그 자체는 못 우회 |
| 2. base image `node:22-alpine` → `node:22-slim` 으로 교체 | ❌ 에러만 `arm64-musl` → `arm64-gnu` 로 바뀜 | base image 가 진짜 원인이 아니었음 |
| 3. `.dockerignore` 에 `node_modules/` 추가 | ✅ 성공 | **진짜 원인** |

### 진짜 원인

호스트 (Mac ARM macOS) 에 깔린 `services/frontend/node_modules` 가 Docker 빌드 컨텍스트에 포함돼서, Dockerfile 의 `COPY services/frontend/ ./` 단계에서 **컨테이너 안에서 막 설치된 Linux 바이너리 node_modules 를 호스트의 Mac 바이너리로 덮어쓰고 있었다.**

Dockerfile 흐름:

```dockerfile
COPY services/frontend/package*.json ./
RUN npm install                         # ← Linux arm64-gnu binary 설치됨
COPY services/frontend/ ./              # ← 호스트 node_modules 가 같이 들어와 덮어씀!
RUN npm run build                       # ← Mac binary 가 Linux 컨테이너에서 작동 안 함 → 에러
```

`.dockerignore` 에 `node_modules/` 가 없으면 호스트의 node_modules 가 그대로 따라온다. 빌드 컨텍스트 transferring 크기가 `64.64MB` 로 컸던 게 그 흔적이었음.

해결: `.dockerignore` 에 두 줄 추가

```
node_modules/
**/node_modules/
```

추가 후 빌드 컨텍스트 size 가 확 줄어들면 fix 적용된 것.

---

## 2. node:22-alpine vs node:22-slim — 왜 slim 으로 갈아끼웠나

진짜 원인은 dockerignore 였지만, base image 도 같이 바꿔놨다. 되돌리지 말고 그대로 둔 이유.

### libc 차이

| Base image | Linux distro | libc | 크기 |
|---|---|---|---|
| `node:22-alpine` | Alpine 3.x | **musl libc** | 가장 작음 (~50MB) |
| `node:22-slim` | Debian (slim) | **glibc** | 작음 (~150MB) |
| `node:22` | Debian (full) | glibc | 큼 (~400MB) |

**libc (C standard library)** 는 시스템 호출 (malloc, fork, ...) 의 구현체. musl 과 glibc 는 같은 API 스펙이지만 구현이 다름. 그래서:

- C/C++ 로 컴파일된 native binary 는 **libc 별로 따로 빌드돼야** 한다
- node 의 native module (esbuild, rollup, sharp, bcrypt, sqlite3 …) 들이 platform 별 binary 를 가짐
  - 예: `@rollup/rollup-linux-arm64-musl` vs `@rollup/rollup-linux-arm64-gnu`

### musl 의 단점 (왜 alpine 이 까다로운가)

1. **native binary 호환 ↓** — 많은 npm package 가 glibc 가정. musl 변종이 누락되거나 옛 버전인 경우 잦음.
2. **DNS resolver 동작 다름** — getaddrinfo 가 glibc 와 차이 있어 일부 패키지가 falling back 못 함.
3. **stack size 작음** (기본 80KB vs glibc 8MB) — V8 같이 deep recursion 쓰는 런타임이 segfault.
4. **debugging tool 부재** — gdb, strace 가 기본 안 깔림 (각자 apk add 해야).

### slim 의 장점

- glibc 기반 → **npm 의 native dep 호환이 디폴트**. alpine 보다 "그냥 되는" 경우 많음.
- Debian-slim 은 50MB 정도 크지만 native binary 설치 실패율이 낮아 **전체 빌드 시간/디버깅 시간으로 보면 더 이득** 인 경우 많음.
- 시스템 라이브러리 사용 시 `apt-get install` (Debian) 이 `apk add` (Alpine) 보다 패키지 풀이 큼.

### 우리 경우의 결론

- **최종 runtime stage 는 그대로 nginx:alpine** — 정적 파일 서빙만 하니 alpine 의 단점 (native deps) 영향 없음.
- **builder stage 만 slim** 으로 — npm install + rollup native binary 가 문제됐던 곳이라 여기만 안전한 환경으로.
- multi-stage 라 최종 이미지 크기에는 영향 0. `dist/` 만 copy 해 가니까.

> 다른 프로젝트에서도 *Node builder 는 slim, runtime 은 alpine* 패턴을 기본으로 가져가는 게 안전.

---

## 3. npm + rollup 의 platform-specific optional deps 버그 (#4828)

위 .dockerignore 가 진짜 원인이긴 하지만, 이 버그 자체도 알아둘 가치 있음. 같은 증상이 다른 맥락에서 또 나올 수 있다.

### 배경

rollup v4 부터 **native binding 으로 빌드 속도 ↑**. C++ 로 짠 native parser. 각 (OS, arch, libc) 조합마다 binary 가 다름:

- `@rollup/rollup-darwin-arm64` (Mac ARM)
- `@rollup/rollup-darwin-x64` (Mac Intel)
- `@rollup/rollup-linux-arm64-gnu` (Linux ARM, glibc)
- `@rollup/rollup-linux-arm64-musl` (Linux ARM, musl/alpine)
- `@rollup/rollup-linux-x64-gnu` (Linux Intel, glibc)
- `@rollup/rollup-win32-x64-msvc` (Windows)
- ... 등 10+ 가지

npm 은 이를 **optional dependencies** 로 처리. 현재 platform 에 맞는 것 하나만 설치, 나머지는 skip.

### npm 의 버그

`npm install` 이 platform-specific optional 을 결정할 때, `package-lock.json` 에 기록된 platform 정보 + 현재 환경을 비교한다. 하지만:

- lock 파일이 *다른* platform 에서 생성됐을 때 (예: Mac lock 을 Linux 컨테이너에서 사용) optional dep resolve 가 종종 실패
- `--include=optional`, `--force` 같은 옵션을 줘도 안 되는 케이스 존재
- npm 이슈 #4828 — 2023년부터 진행 중, 여러 sub-bug 가 묶여 있음

### 흔한 우회법 3개

| 방법 | 장점 | 단점 |
|---|---|---|
| `rm package-lock.json` 후 `npm install` | 항상 작동 | reproducibility ↓ (minor 버전 변동 가능) |
| `npm install --force` | 옵션 1개 | 항상 작동하진 않음 |
| 명시 설치 `npm install @rollup/rollup-linux-arm64-gnu --no-save` | 확실 | platform 별 if 분기 필요, 유지보수 ↑ |

우리 경우엔 위 방법들 다 필요 없었음 — **dockerignore 한 줄 추가** 가 진짜 fix 였음.

---

## 4. 교훈 / 다음에 같은 증상 만나면

### 빌드 컨텍스트 크기를 의심하라

```
=> [frontend internal] load build context
=> => transferring context: 64.64MB
```

→ 보통 프론트 소스만 보내면 1~5MB. **수십 MB ↑** 면 node_modules 같은 무거운 디렉토리가 새고 있다는 신호.

```
=> => transferring context: 244.04kB   ← dockerignore fix 후
```

→ 0.244MB. 정상.

### Dockerfile 의 `COPY src ./` 패턴은 .dockerignore 에 의존한다

`COPY services/frontend/ ./` 같이 디렉토리 통째로 copy 하는 줄이 있으면 *반드시* `.dockerignore` 에 다음을 명시해야 함:

```
node_modules/
**/node_modules/
dist/
build/
.cache/
```

호스트 dev 환경에서 생성된 산출물은 컨테이너로 절대 들어가면 안 됨 (platform/permissions/race 문제).

### lazy debugging: "에러 메시지 그대로 검색" 의 함정

`Cannot find module @rollup/rollup-linux-arm64-musl` 으로 검색하면 npm 버그 #4828 페이지가 1순위로 뜬다. 그래서 그 우회법 (lock 삭제 등) 을 따라하게 됨. **하지만 같은 에러를 일으키는 원인이 여럿 있고, dockerignore 누락은 그 중 하나**. 에러 메시지의 직접 원인 (rollup 못 찾음) 과 *근본 원인* (호스트 node_modules 침입) 을 분리해서 생각할 것.

진짜 원인 후보를 줄이는 방법:
1. npm 캐시 / lock 문제 → `npm install` 자체 단계에서 fail 하거나 warning 떠야 함. 빌드 단계 (`npm run build`) 에서야 죽는다면 install 은 잘 됐다는 뜻 → install 결과물이 *나중에 손상* 됐을 가능성 (= COPY 가 덮어쓴 케이스).
2. base image 문제 → image 만 바꿨을 때 에러 메시지의 platform suffix 가 바뀌어야 함 (`-musl` → `-gnu` 같이). 메시지 form 자체는 그대로면 image 가 원인 아님.

---

## 관련 파일

- [services/frontend/Dockerfile](../../services/frontend/Dockerfile) — base image 교체 + lock 삭제 워크어라운드 적용
- [.dockerignore](../../.dockerignore) — node_modules / dist 차단 추가
- [24-docker-compose-layering.md](24-docker-compose-layering.md) — compose 파일 5개 계층 (관련: dev/prod base image 분리)
- [02-src-layout-and-docker.md](02-src-layout-and-docker.md) — Python 쪽 빌드 컨텍스트와 비슷한 패턴

## 참고 링크

- [npm/cli#4828](https://github.com/npm/cli/issues/4828) — optional dependencies 버그 트래커
- [rollup native binding 설명](https://rollupjs.org/troubleshooting/#error-cannot-find-module-for-the-current-platform)
- [Alpine vs Debian for Node](https://medium.com/swlh/alpine-slim-stretch-buster-jessie-bullseye-bookworm-what-are-the-differences-in-docker-62171ed4531d)
