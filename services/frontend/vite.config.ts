// Vite 빌드 / dev 서버 설정.
// Vite 는 webpack 과 달리 ESM(import 구문) 기반으로 dev 시 번들링 없이 즉시 서빙 → 빠름.
// 빌드(npm run build) 시에만 rollup 으로 번들링해서 dist/ 에 정적 파일 생성.

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],

  server: {
    // dev 서버 포트 (기본값 = 5173)
    port: 5173,
    // host: true 로 0.0.0.0 바인딩 → Docker / WSL 등 외부 접근 허용.
    // 기본값은 127.0.0.1 라 컨테이너 안에서 띄우면 호스트에서 접속 안 됨.
    host: true,

    // 백엔드 (FastAPI) 로 API/WebSocket 요청 프록시.
    // 이유: 브라우저에서 직접 http://backend:8080 호출 시 CORS preflight 와 hostname 해석 문제 발생.
    //       Vite dev server 가 같은 origin (localhost:5173) 으로 받아서 백엔드로 forwarding → CORS 우회.
    // 운영(prod)에서는 Nginx 가 같은 역할을 함 (services/frontend/Dockerfile multi-stage 참고).
    proxy: {
      // /api/* → backend
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
      // /ws/* → backend WebSocket (실시간 충돌 알림용 — feat/realtime-alerts 에서 활용 예정)
      '/ws': {
        target: 'ws://localhost:8080',
        ws: true,
      },
    },
  },

  build: {
    // 빌드 결과물 출력 디렉토리. Dockerfile multi-stage 에서 이 디렉토리를 Nginx 이미지로 복사.
    outDir: 'dist',
    // 소스맵: prod 빌드에 포함하면 디버깅 쉬워지나 번들 크기 증가. 운영 정책에 따라 조정.
    sourcemap: false,
  },
})
