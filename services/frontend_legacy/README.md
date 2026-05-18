# Frontend (React + Vite + TypeScript)

`collision_detection` 의 프론트엔드 — 충돌 감지 결과를 실시간 시각화하는 React SPA.

## 빠른 시작 (로컬 개발)

```bash
cd services/frontend
npm install        # 첫 실행만 (node_modules/ 생성, 1-2분)
npm run dev        # http://localhost:5173
```

dev 서버가 `/api/*`, `/ws/*` 요청을 backend (`localhost:8080`) 로 자동 프록시 (`vite.config.ts` 참고).

## 빌드

```bash
npm run build      # 타입 체크 + vite build → dist/ 생성
npm run preview    # 빌드 결과물 미리보기 (http://localhost:4173)
```

## 디렉토리 구조

```
services/frontend/
├── package.json              npm 의존성 + 스크립트
├── vite.config.ts            Vite 빌드 + dev proxy 설정
├── tsconfig.json             앱 코드용 TS 설정
├── tsconfig.node.json        vite.config.ts 같은 Node 환경용 TS 설정
├── index.html                Vite 진입점 (entry HTML)
├── Dockerfile                multi-stage (Node 빌드 → Nginx serve)
├── nginx.conf                prod Nginx 설정 (SPA fallback + /api /ws 프록시)
└── src/
    ├── main.tsx              React 진입점 (createRoot)
    ├── App.tsx               최상위 컴포넌트
    ├── App.css               App 전용 스타일
    ├── index.css             전역 스타일
    ├── types/
    │   └── detection.ts      백엔드 응답 매핑 인터페이스
    ├── hooks/
    │   └── useDetectionStream.ts   /ws/detect WebSocket 구독 훅
    └── components/
        ├── VideoView.tsx     <video> + DetectionOverlay 합성
        └── DetectionOverlay.tsx   SVG bbox + track ID + 진행방향 화살표
```

## 데이터 흐름 / 책임 분담

```
inference (YOLO + DeepSORT + 위험도 계산)
    ↓ DetectionFrame (tracks + alerts 모두 포함)
backend (broadcast + 영구 저장 + 인증 + 업로드 처리)
    ↓ /ws/detect (WebSocket)
useDetectionStream 훅
    ↓ Track[]
App.tsx → VideoView → DetectionOverlay (SVG)
```

| 책임 | 컨테이너 | 비고 |
|---|---|---|
| YOLO 검출 | inference | |
| DeepSORT 트래킹 | inference | |
| 위험도 계산 (TTC, 거리/속도) | **inference** | 데이터 locality + latency 1-2ms 만 추가. ML 기반 충돌 예측 도입 시 별도 분리 검토. |
| 다중 클라이언트 broadcast | backend | WebSocket fan-out, 연결 관리 |
| 충돌 이벤트 영구 저장 (DB) | backend | inference 가 DB 책임지지 않음 |
| 영상 업로드 / 인증 / 라우팅 | backend | |

> **위험도 계산 위치 — 향후 변경 가능성 명시**
>
> 현재는 inference 가 위험도까지 계산해서 `DetectionFrame.alerts` 까지 채워서 내보냄.
> 이유: latency (frame당 30ms 안에 처리해야 함) + 데이터 locality.
>
> 단, 위험도 알고리즘이 ML 기반 충돌 예측 (trajectory prediction LSTM/Transformer)
> 으로 발전하면 별도 inference 모델로 분리 또는 backend 이관 가능. 그 때 인터페이스
> (`DetectionFrame` 스키마) 가 그대로면 frontend 영향 없음 — 단지 계산 주체만 바뀜.

## 백엔드 API 엔드포인트 (호출 예정)

| 메서드 | 경로 | 용도 |
|---|---|---|
| GET | `/api/health` | 백엔드 상태 확인 |
| POST | `/api/videos` | 영상 업로드 (multipart) |
| GET | `/api/videos/{id}` | 처리 결과 조회 (폴링) |
| WS | `/ws/detect` | 실시간 검출 결과 broadcast (inference → backend → frontend 패스스루) |

dev 시 Vite proxy (`vite.config.ts`) 가 `/api`, `/ws` 를 backend (8080) 로 forwarding.
prod 시 Nginx (`nginx.conf`) 가 같은 역할.
→ React 코드는 dev/prod 모두 `/api/...`, `/ws/...` 상대 경로로 호출. 절대 URL 하드코딩 금지.

## Docker 운영

```bash
# 전체 띄우기 (dev — override.yml 자동 적용 → Vite dev server, HMR)
docker compose up

# 프론트엔드만 (prod 모드 — Nginx 서빙)
docker compose -f docker-compose.yml up frontend
```

multi-stage Dockerfile:
1. **builder** — `node:20-alpine`, `npm install` + `npm run build` → `dist/`
2. **runtime** — `nginx:alpine`, `dist/` 복사 + `nginx.conf` 적용. 최종 이미지 ~30MB.

dev 모드에선 `target: builder` 로 첫 단계까지만 빌드 후 `npm run dev` 실행 (override 참고).

## 의존성 추가 시

```bash
npm install <패키지명>
```

`package-lock.json` 도 함께 변경됨 — **반드시 같이 커밋**. 안 그러면 다른 환경에서 버전 불일치로 재현 안 됨.

## 미구현 / TODO

`App.tsx` + 각 컴포넌트의 TODO 주석 참고. 주요 항목:

- WebSocket 자동 재연결 (exponential backoff) — `useDetectionStream` 의 `onclose` 처리
- 영상 업로드 (POST `/api/videos`) + 폴링 — App.tsx 섹션 C
- 충돌 알림 배너 (빨간색 fixed banner + 사운드) — `feat/realtime-alerts` PR 에서 진행
- 박스 < 100개 가정의 SVG 렌더 — 스케일업 시 Canvas/WebGL 검토
- riskColor 임계값 (0.5 / 0.8) 운영 데이터 기반 튜닝
- React Router 도입 검토 (현재는 단일 페이지 — `/admin`, `/history` 등 추가 시)
- npm install 시 `package-lock.json` 자동 생성 → 첫 commit 에 함께 push 권장

## 기술 스택 결정 배경

자세한 비교/선택 근거는 [`docs/learning/11-tradeoff-decisions.md`](../../docs/learning/11-tradeoff-decisions.md) §6 참고. 요약:

- **Vite vs webpack**: Vite — dev 시작 속도, ESM 네이티브, 설정 단순.
- **React vs Streamlit/Next.js**: React — 디자인 자유도, WebSocket 친화적, SSR 불필요.
- **TypeScript**: 백엔드 (FastAPI Pydantic) 와 타입 정합성, 팀 IntelliSense 도움.
- **SVG vs Canvas (overlay)**: SVG — 박스 < 100 개 수준에서 React state 변경에 자연스럽게 반응, 텍스트 렌더 깔끔.
