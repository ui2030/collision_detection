// Vite 빌드 / dev 서버 설정.
// Vite 는 webpack 과 달리 ESM(import 구문) 기반으로 dev 시 번들링 없이 즉시 서빙 → 빠름.
// 빌드(npm run build) 시에만 Rollup 으로 번들링해서 dist/ 에 정적 파일 생성.

import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // Vite 실행 모드별 환경 변수 로드.
  // .env.local 값이 있으면 Windows 로컬 개발 주소로 덮어씀.
  const env = loadEnv(mode, process.cwd(), "");

  // Docker Compose 기준 기본 backend 주소.
  // Windows 로컬 npm run dev 에서는 .env.local 의 localhost 값 사용.
  const backendHttpUrl =
    env.VITE_BACKEND_HTTP_URL || "http://backend:8080";

  // Docker Compose 기준 WebSocket 주소.
  // /ws/detect 실시간 충돌 감지 프레임 구독에 사용.
  const backendWsUrl =
    env.VITE_BACKEND_WS_URL || "ws://backend:8080";

  // Docker Compose 기준 inference 주소.
  // /stream.mjpg, /stream/1.mjpg 같은 MJPEG 영상 스트림에 사용.
  const inferenceHttpUrl =
    env.VITE_INFERENCE_HTTP_URL || "http://inference:8000";

  return {
    plugins: [react()],

    server: {
      // dev 서버 포트.
      port: 5173,

      // host: true 로 0.0.0.0 바인딩 → Docker / WSL 등 외부 접근 허용.
      // 기본값은 127.0.0.1 이라 컨테이너 안에서 띄우면 호스트에서 접속 안 됨.
      host: true,

      // 백엔드(FastAPI)와 인퍼런스 서버로 개발 요청 프록시.
      // 운영(prod)에서는 Nginx 가 같은 역할을 함.
      proxy: {
        // /api/active-cam → inference (반드시 /api 보다 먼저 정의 — vite proxy 는 정의 순서대로 매치).
        // path 그대로 전달 (rewrite 없음) — inference 의 endpoint 가 /api/active-cam{...} 형태라 그대로 받음.
        // nginx.conf 의 같은 location 과 일치 동작 (prod / dev 양쪽 동일 흐름).
        "/api/active-cam": {
          target: inferenceHttpUrl,
          changeOrigin: true,
          // rewrite 없음 — /api/active-cam/cam-02 가 inference 까지 그대로
        },

        // /api/* → backend.
        // backend 라우터는 /api prefix 없이 구성되어 있으므로 /api 제거.
        "/api": {
          target: backendHttpUrl,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ""),
        },

        // /ws/* → backend WebSocket.
        // /ws/detect 실시간 DetectionFrame 수신에 사용.
        "/ws": {
          target: backendWsUrl,
          ws: true,
        },

        // /stream.mjpg → inference 서버 MJPEG 스트림.
        // 기존 단일 카메라 스트림 하위 호환용.
        "/stream.mjpg": {
          target: inferenceHttpUrl,
          changeOrigin: true,
        },

        // /stream/*.mjpg → 카메라별 MJPEG 스트림.
        // 예: /stream/1.mjpg, /stream/2.mjpg.
        "/stream": {
          target: inferenceHttpUrl,
          changeOrigin: true,
        },
      },
    },

    build: {
      // 빌드 결과물 출력 디렉토리.
      // Dockerfile multi-stage 에서 이 디렉토리를 Nginx 이미지로 복사.
      outDir: "dist",

      // 운영 번들 크기 감소.
      // 운영 디버깅 정책이 필요하면 true 로 전환.
      sourcemap: false,
    },
  };
});
