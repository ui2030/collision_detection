# 24. Docker Compose 파일 계층화 (Layering) — base/override 패턴

> 이 프로젝트는 `docker-compose.yml` 외에 4개의 override 파일을 같이 쓴다.
> "왜 한 파일에 다 안 넣고 쪼개?" 의 답 + 자주 만나는 함정 + Phase 3 통합 시 만난 실제 케이스.

---

## 0. 우리 레포의 compose 파일들

```
collision_detection/
├── docker-compose.yml             ← base — 모든 서비스 기본 정의
├── docker-compose.override.yml    ← dev — 로컬 개발용 자동 적용
├── docker-compose.prod.yml        ← prod — 운영 배포용
├── docker-compose.ci.yml          ← CI — Jenkins 검증용
└── docker-compose.integration.yml ← integration test — Mock RTSP 등
```

각각 5KB ~ 1KB 정도. base 가 가장 큼.

---

## 1. 왜 쪼개놨나

한 파일에 환경별 다른 값을 다 넣으면:

- if/else 가 없는 YAML 에서 환경 분기 불가능
- "운영에선 ports 노출 안 함, dev 에선 노출함" 같은 차이를 표현 못 함
- 환경변수로 모든 걸 표현하면 yml 이 추상화 늪에 빠짐

해결책: **base + override 패턴**.
- base 에 공통 정의 (모든 환경 공유)
- override 에 환경별 차이만 (덮어쓸 부분)

---

## 2. 자동 적용 규칙

```mermaid
flowchart LR
    Base["📄 docker-compose.yml<br/>(base, 모든 환경 공통)"]
    Dev["📄 docker-compose.override.yml<br/>(dev — 자동 적용)"]
    Prod["📄 docker-compose.prod.yml"]
    CI["📄 docker-compose.ci.yml"]

    CmdDev["💻 docker compose up<br/>(아무 옵션 X)"]
    CmdProd["💻 docker compose -f base -f prod up"]
    CmdCI["💻 docker compose -f base -f ci up"]

    Base ==> CmdDev
    Dev ==> CmdDev
    Base ==> CmdProd
    Prod ==> CmdProd
    Base ==> CmdCI
    CI ==> CmdCI

    CmdDev --> DevC["🐳 dev 컨테이너<br/>= base + override 합쳐진 결과"]
    CmdProd --> ProdC["🐳 prod 컨테이너"]
    CmdCI --> CIC["🐳 CI 컨테이너"]

    style Base fill:#fff3e0,stroke:#e65100
    style Dev fill:#e8f5e9,stroke:#2e7d32
```

| 명령 | 적용되는 파일 |
|---|---|
| `docker compose up` | base + override.yml (자동) |
| `docker compose -f docker-compose.yml up` | base 만 (override 무시) |
| `docker compose -f base -f prod up` | base + prod |
| `docker compose -f base -f ci up` | base + ci |

**핵심**: 그냥 `docker compose up` 만 치면 dev override 가 항상 자동 적용된다. 다른 환경은 명시적으로 `-f` 지정.

> Mac/Linux/Windows 다 동일. WSL2 도 동일.

---

## 3. Merge 규칙 (우선순위)

후순위 파일이 앞 파일을 덮어쓰는데, 필드 종류마다 동작이 다르다.

| 필드 | Merge 동작 |
|---|---|
| `image`, `command`, `user` | 통째로 교체 (override 값으로) |
| `environment` (리스트 형식) | **key 단위로 교체** (같은 key 면 덮어쓰기, 다른 key 면 추가) |
| `volumes`, `ports`, `expose` | 합쳐짐 (additive — 양쪽 모두 적용) |
| `depends_on` | 합쳐짐 |
| `build` | 통째로 교체 |

### Environment 의 함정 — 시각화

```
   base (docker-compose.yml)              override (docker-compose.override.yml)
  ┌────────────────────────┐              ┌────────────────────────┐
  │ backend.environment    │              │ backend.environment    │
  │ - FOO=base             │              │ - FOO=override         │  ← 같은 키
  │ - BAR=base             │              │ - BAZ=new              │  ← 새 키
  └────────────────────────┘              └────────────────────────┘
              ↓                                       ↓
              └──────────────────┬────────────────────┘
                                 ↓
                         🔀 자동 merge
                                 ↓
                  ┌────────────────────────┐
                  │ 최종 backend env       │
                  │ - FOO=override  ✅ 덮어씀  (override 이김)
                  │ - BAR=base      ✅ 유지   (override 에 없으니 그대로)
                  │ - BAZ=new       ✅ 추가   (override 가 새로 넣음)
                  └────────────────────────┘
```

YAML 로 표현:
```yaml
# docker-compose.yml (base)
environment:
  - FOO=base
  - BAR=base

# docker-compose.override.yml
environment:
  - FOO=override
  - BAZ=new
```

결과:
- `FOO=override` (덮어씀)
- `BAR=base` (override 에 없으니 base 그대로)
- `BAZ=new` (override 가 추가)

**dict 형식과 list 형식이 다를 수 있다** — 우리 프로젝트는 list 사용 (`- KEY=VAL`).

---

## 4. host env vs override 파일 — 우선순위 함정

이게 **Phase 3 통합에서 만난 실제 함정**.

```mermaid
flowchart TB
    subgraph SA["✅ 시나리오 A — host env 가 적용되는 경우"]
        A1["base.yml:<br/>- VAR=${'$'}{VAR:-false}"]
        A2["host shell:<br/>export VAR=true"]
        A3["→ 컨테이너 env<br/>VAR=true ✅"]
        A1 --> A3
        A2 --> A3
    end

    subgraph SB["❌ 시나리오 B — host env 무시되는 함정"]
        B1["base.yml:<br/>- VAR=${'$'}{VAR:-false}"]
        B2["override.yml:<br/>- VAR=true   ← 명시값!"]
        B3["host shell:<br/>export VAR=false"]
        B4["→ 컨테이너 env<br/>VAR=true ❌<br/>host 무시됨"]
        B1 --> B4
        B2 --> B4
        B3 -.-> B4
    end

    style SA fill:#e8f5e9
    style SB fill:#ffebee
```

**왜 host 가 무시되나?** override 가 base 의 `${VAR:-default}` 줄을 **통째로 명시값으로 덮어씀** → host env 가 끼어들 자리 없음.

### `${VAR:-default}` 문법

```yaml
# docker-compose.yml
environment:
  - USE_DUMMY_BROADCAST=${USE_DUMMY_BROADCAST:-false}
```

해석:
- host 환경에 `USE_DUMMY_BROADCAST` 변수 있으면 → 그 값 사용
- 없으면 → `false` (default)

### 명시값으로 박힐 때

```yaml
# docker-compose.override.yml
environment:
  - USE_DUMMY_BROADCAST=true   # 명시값 — host env 무시
```

**이 경우 host shell 에서 `USE_DUMMY_BROADCAST=false` 해도 무시되고 true 가 적용된다.**

이유: override 파일이 base 의 `${VAR:-default}` 줄을 통째로 교체. host env 가 끼어들 자리가 없어짐.

### 결론

- "host env 로 override 가능하게 하려면" → base yml 의 `${VAR:-default}` 패턴 유지 + override 파일에 같은 키를 적지 말 것
- 반대로 "이 환경에선 무조건 이 값" 이 필요하면 → override 파일에 명시값으로 박기

이 둘이 **양립 불가** 라는 게 핵심.

---

## 5. 실제 케이스 — Phase 3 통합 시 만난 4-박스 문제

```mermaid
sequenceDiagram
    participant Inf as 🎯 inference<br/>(Phase 3 신규 dummy)
    participant Back as 🛠️ backend<br/>(Phase 2 잔재 dummy)
    participant WS as 📡 /ws/detect
    participant FE as 🖥️ frontend

    Note over Inf,FE: 문제 — 두 dummy 가 동시에 push

    rect rgb(227, 242, 253)
    Inf->>WS: DetectionFrame {tracks: [forklift, person]}
    WS->>FE: broadcast (2 tracks)
    end

    rect rgb(255, 235, 238)
    Back->>WS: DetectionFrame {tracks: [forklift', person']}
    WS->>FE: broadcast (또 2 tracks)
    end

    Note over FE: 화면에 4 boxes + 위치 다르니 깜빡임 😵

    Note over Inf,FE: 해결
    Note over Back: USE_DUMMY_BROADCAST=false<br/>→ backend dummy 끔
    rect rgb(227, 242, 253)
    Inf->>WS: DetectionFrame {tracks: [forklift, person]}
    WS->>FE: broadcast (2 tracks 만)
    end
    Note over FE: 깨끗하게 2 boxes 🎉
```

### 시간 순으로 무슨 일이 있었나

**Phase 2 시절 (inference dummy 가 없던 때)**
- frontend 가 트랙 박스를 화면에 그리려면 DetectionFrame 데이터가 필요
- 하지만 inference 컨테이너가 아직 빈 껍데기 (dummy 도 없음)
- 임시 해결책: **backend 가 자체 dummy 트랙 생성해서 frontend 로 broadcast**
- `services/backend/dummy_data.py` 가 그 역할
- 환경변수 `USE_DUMMY_BROADCAST=true` 로 켬

이걸 dev 환경에선 항상 켜지게 하려고:
```yaml
# docker-compose.override.yml (Phase 2 결정)
backend:
  environment:
    - USE_DUMMY_BROADCAST=true
```

**Phase 3 통합 (지금)**
- inference 컨테이너가 자체 dummy 생성 + backend 로 push 시작 (`_build_dummy_detection_frame`)
- backend dummy 는 **유지된 채로**
- 결과: backend `/ws/detect` 로 **두 종류의 dummy 가 동시에 흐른다**
  - inference 에서 오는 dummy 2 tracks (forklift + person)
  - backend 자체 dummy 2 tracks
- frontend 에 트랙 **4개** + 위치 다르니까 깜빡임

### 발견 과정

처음엔 깜빡임 원인이 카메라 2대인 줄 알았음. RTSP_URLS 를 1개로 줄였더니 깜빡임은 사라졌지만 **4박스 + 긴 라인** 이 남았다. 그제서야 backend 도 dummy 를 쏘는 걸 확인.

진단 명령:
```bash
docker compose exec inference env | grep USE_REAL_INFERENCE   # 결과: 없음 (default false = dummy 모드)
docker compose exec backend env | grep USE_DUMMY              # 결과: USE_DUMMY_BROADCAST=true ← 원인
grep -n "USE_DUMMY_BROADCAST" docker-compose*.yml              # 어느 파일이 true 박았는지
```

세 번째 grep 결과:
```
docker-compose.override.yml:44:      - USE_DUMMY_BROADCAST=true   ← 범인
docker-compose.yml:36:      - USE_DUMMY_BROADCAST=${USE_DUMMY_BROADCAST:-false}
```

### 해결

`docker-compose.override.yml` 의 backend service 에서:
```yaml
- USE_DUMMY_BROADCAST=true
```
↓
```yaml
- USE_DUMMY_BROADCAST=false
```

이후 `docker compose down && docker compose up` → 트랙 2개만 (inference dummy 만) → 정상.

---

## 6. 사후 정리 — 완전 제거 (2026-05-18, 본 PR 후속 commit)

위 4박스 fix 직후 같은 PR 안에서 **`USE_DUMMY_BROADCAST` 변수와 backend dummy 생성기를 완전 제거** 했다.

### 제거 범위

- `services/backend/dummy_data.py` — 파일 자체 삭제 (DummyFrameGenerator 클래스 379줄)
- `services/backend/streaming.py` — `_broadcast_loop` / `start_broadcast_loop` / `stop_broadcast_loop` 함수 삭제
- `services/backend/main.py` — env var lookup + 조건부 task 시작 제거
- 5개 `docker-compose*.yml` — `USE_DUMMY_BROADCAST` 줄 모두 제거

### 왜 즉시 제거했나

처음엔 "deferred cleanup" 으로 분류했지만 본인(Jun)이 짚어주신 대로:
- env 변수가 두 개(`USE_DUMMY_BROADCAST` + `USE_REAL_INFERENCE`) 공존하면 dev 가 매번 두 곳 토글해야 함 → 혼란
- 신규 팀원 onboarding 시 "이 변수 뭐야?" 질문 양산
- dead code 379줄을 안 보이는 곳에 두면 미래 누군가 또 켜서 사고

→ 한 변수 (`USE_REAL_INFERENCE`) 로 통일. dummy/real 토글은 inference 한 곳에서.

### 그래서 이 학습문서 위쪽의 `USE_DUMMY_BROADCAST` 예시는?

이 변수는 이제 **존재하지 않지만** 사례 자체는 학습 가치 있음:
- compose 파일 layering 함정의 좋은 예
- "Phase 사이 잔재가 redundancy 로 남아 버그 유발" 시나리오
- 다음에 비슷한 상황(예: deprecated env 정리) 시 참고

문서의 예시는 historical case study 로 유지.

---

## 7. 디버깅 치트시트

### 최종 merge 된 yml 보기

```bash
docker compose config
```

`docker compose up` 할 때 실제로 적용되는 최종 결과를 stdout 으로 출력. environment 가 어떻게 합쳐졌는지 확인 가능.

특정 환경 시뮬:
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml config
```

### 컨테이너에 실제 들어간 env

```bash
docker compose exec <service> env | grep <KEY>
```

예: `docker compose exec backend env | grep DUMMY`

### 어느 파일에 박혀있는지 grep

```bash
grep -n "VAR_NAME" docker-compose*.yml
```

### docker compose 실행 옵션 메모

```bash
docker compose up          # base + override (dev)
docker compose up -d       # background 실행
docker compose down        # stop + remove containers
docker compose down -v     # ↑ + volumes (DB 초기화 주의!)
docker compose logs -f svc # 특정 서비스 실시간 로그
docker compose config      # 최종 merged yml
docker compose ps          # 컨테이너 상태
docker compose exec svc sh # 컨테이너 안 shell
```

---

## 8. 자기 점검

- [ ] 5개 compose 파일이 어떤 명령에 자동 적용되는지 안다
- [ ] `environment` list 가 key 단위로 덮어씌워진다는 걸 안다
- [ ] override 파일의 명시값이 host env 보다 우선이라는 함정을 안다
- [ ] `docker compose config` 로 final merged yml 을 본 적이 있다
- [ ] 우리 프로젝트의 USE_DUMMY_BROADCAST 가 왜 backend 와 inference 양쪽에 있는지 설명할 수 있다
- [ ] 4박스 문제가 왜 일어났는지 그림 그려 설명할 수 있다

---

## 9. 관련 파일

- [docker-compose.yml](../../docker-compose.yml) — base 정의
- [docker-compose.override.yml](../../docker-compose.override.yml) — dev (자동 적용)
- [docker-compose.prod.yml](../../docker-compose.prod.yml) — 운영
- [docker-compose.ci.yml](../../docker-compose.ci.yml) — Jenkins CI
- [docker-compose.integration.yml](../../docker-compose.integration.yml) — integration test
- [services/backend/dummy_data.py](../../services/backend/dummy_data.py) — Phase 2 dummy 생성기 (deferred cleanup 대상)
- [services/inference/server.py](../../services/inference/server.py) — Phase 3 inference dummy + 실추론 분기
