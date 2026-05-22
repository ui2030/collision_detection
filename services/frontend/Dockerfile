# ─────────────────────────────────────────────────────────────────────────────
# Frontend 컨테이너 Dockerfile (multi-stage)
# 역할: React (Vite + TS) 빌드 결과물을 Nginx 로 정적 서빙.
#
# Stage 1 (builder): Node 20 + npm install + npm run build → /app/dist
# Stage 2 (runtime): Nginx alpine + dist 복사 + 커스텀 nginx.conf
#
# 운영 시 이점:
#   - 빌드 시점에만 Node 사용 → 최종 이미지는 nginx:alpine (~30MB) 으로 가벼움.
#   - 동적 런타임 코드 없음 (정적 파일 서빙) → 보안 표면 작음.
#
# Dev 모드 (docker-compose.override.yml):
#   - target: builder 로 첫 단계까지만 빌드 → Node + node_modules 보존.
#   - command 를 `npm run dev` 로 override → Vite HMR.
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: 빌드 ────────────────────────────────────────────────────────────
# debian-slim 사용 (alpine 아님) — alpine 의 musl libc 환경에서 rollup 의 platform-specific
# optional deps (@rollup/rollup-linux-arm64-musl) 가 npm 버그로 빠지는 이슈 회피.
# 알려진 npm 버그: https://github.com/npm/cli/issues/4828
# 어차피 빌드 단계 (dist/ 만 다음 stage 로) 라 base 크기 영향은 최종 이미지에 없음.
FROM node:22-slim AS builder

WORKDIR /app

# package.json + lock 파일 먼저 복사 → npm install 레이어 캐시 활용.
# 소스 코드만 바뀌면 deps 설치 레이어 재사용 → 빠름.
# package-lock.json 은 아직 없을 수 있어 와일드카드 (* 글롭) 으로 옵셔널 처리.
COPY services/frontend/package*.json ./
# package-lock.json 은 호스트 (Mac/ARM64 macOS) 에서 생성됐을 수 있음 — 컨테이너 플랫폼과
# 불일치 시 platform-specific optional deps 가 빠질 수 있어 lock 삭제 후 새로 설치.
RUN rm -f package-lock.json && npm install

# 소스 복사 후 빌드.
# npm run build = tsc (타입 체크) → vite build (번들링) → dist/ 생성.
COPY services/frontend/ ./
RUN npm run build

# ── Stage 2: 서빙 ────────────────────────────────────────────────────────────
FROM nginx:alpine AS runtime

# 커스텀 Nginx 설정 — SPA 라우팅 fallback + /api /ws 프록시.
# 기본 default.conf 를 덮어씀.
COPY services/frontend/nginx.conf /etc/nginx/conf.d/default.conf

# Stage 1 에서 빌드한 정적 파일만 옮겨옴. node_modules 등은 안 따라옴.
COPY --from=builder /app/dist /usr/share/nginx/html

# Nginx 기본 포트 80. docker-compose 에서 host:80 으로 매핑.
EXPOSE 80

# Nginx 를 foreground 로 실행 (daemon off) — Docker 표준 패턴.
CMD ["nginx", "-g", "daemon off;"]
