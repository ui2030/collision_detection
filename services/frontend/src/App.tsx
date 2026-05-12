// 최상위 React 컴포넌트 — 충돌 감지 대시보드 skeleton.
//
// 데이터 흐름 (책임 분담):
//   inference (YOLO + DeepSORT + 위험도 계산 — TTC/거리/속도)
//     → DetectionFrame (tracks + alerts 모두 포함)
//   backend (broadcast / DB 영구 저장 / 인증 / 영상 업로드)
//     ↓ /ws/detect (WebSocket fan-out)
//   useDetectionStream 훅  (자동 구독 / 매 프레임 state update)
//     ↓ Track[]
//   VideoView  ← 영상
//     └─ DetectionOverlay  ← SVG bbox + track ID + 진행방향 화살표
//
// (위험도가 ML 기반 충돌 예측으로 발전하면 별도 분리 검토 — 자세한 배경은 README 참고.)
//
// 이전 Streamlit app.py 와의 매핑 (학습 참고):
//   Streamlit                      → React
//   ───────────────────────────────────────────────────
//   st.title(...)                  → <h1>...</h1>
//   st.button + if 분기            → <button onClick={...}>
//   st.success / st.error          → 조건부 렌더링 + className
//   requests.get(...)              → fetch(...) (async/await)
//   st.session_state               → useState 훅
//   매 이벤트마다 스크립트 재실행   → 컴포넌트 자동 re-render (state 변경 트리거)

import { useState } from "react";
import "./App.css";
import { useDetectionStream } from "./hooks/useDetectionStream";
import { VideoView } from "./components/VideoView";

interface HealthResponse {
    status: string;
}

// 영상 소스: Vite proxy 를 통해 inference 서버의 MJPEG 스트림으로 연결.
// inference 가 없는 상황에서 정적 파일로 테스트하려면 아래 주석을 해제하고 위 줄을 주석 처리.
//   public/sample.mp4 에 테스트용 mp4 파일을 두면 자동 서빙됨.
const SAMPLE_VIDEO_SRC = "/stream.mjpg";
// const SAMPLE_VIDEO_SRC = "/sample.mp4";

// 영상 원본 해상도 — YOLO 입력 해상도와 일치해야 박스 위치 정확.
// 실제로는 backend 가 frame_meta 메시지로 보내주는 값을 사용해야 하지만, skeleton 단계에선 상수.
const VIDEO_WIDTH = 1280;
const VIDEO_HEIGHT = 720;

function App() {
    const [health, setHealth] = useState<string>("");
    const [error, setError] = useState<string>("");
    const [loading, setLoading] = useState<boolean>(false);

    // /ws/detect 구독. backend 안 떠 있으면 connected = false, latestFrame = null.
    const { latestFrame, connected } = useDetectionStream();

    const checkBackend = async () => {
        setError("");
        setHealth("");
        setLoading(true);
        try {
            const res = await fetch("/api/health");
            if (!res.ok) {
                throw new Error(`HTTP ${res.status}`);
            }
            const data: HealthResponse = await res.json();
            setHealth(data.status);
        } catch (e) {
            setError(e instanceof Error ? e.message : "알 수 없는 에러");
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="App">
            <h1>Collision Detection</h1>
            <p className="subtitle">
                YOLO + DeepSORT 기반 충돌 위험 감지 (skeleton)
            </p>

            {/* ── 섹션 A: 백엔드 연결 확인 ──────────────────────────── */}
            <section>
                <h2>백엔드 연결 확인</h2>
                <button onClick={checkBackend} disabled={loading}>
                    {loading ? "확인 중..." : "Health check"}
                </button>
                {health && <p className="ok">Backend OK: {health}</p>}
                {error && <p className="err">Backend unreachable: {error}</p>}
            </section>

            {/* ── 섹션 B: 실시간 검출 화면 ───────────────────────────
        VideoView 가 영상 + DetectionOverlay (SVG bbox + track ID + 화살표) 합성.
        useDetectionStream 이 매 프레임 새 tracks 를 props 로 흘려줌. */}
            <section>
                <h2>실시간 검출 화면</h2>
                <p className="status">
                    WebSocket: {connected ? "🟢 연결됨" : "🔴 끊김"}
                    {latestFrame &&
                        ` · ${latestFrame.tracks.length}개 객체 추적 중`}
                    {latestFrame && latestFrame.alerts.length > 0 && (
                        <span className="err">
                            {" "}
                            · ⚠ 충돌 위험 {latestFrame.alerts.length}건
                        </span>
                    )}
                </p>
                <VideoView
                    src={SAMPLE_VIDEO_SRC}
                    isStream={true} // MJPEG 스트림이므로 <img> 태그 모드로 렌더링
                    videoWidth={VIDEO_WIDTH}
                    videoHeight={VIDEO_HEIGHT}
                    tracks={latestFrame?.tracks ?? []}
                />
            </section>

            {/* ── 섹션 C: 영상 업로드 (TODO) ─────────────────────────
        구현 순서:
          1. <input type="file" accept="video/*" onChange={handleUpload} />
          2. FormData 만들어서 fetch('/api/videos', { method: 'POST', body: formData })
          3. 응답에서 video_id 받아서 useState 에 저장
          4. SAMPLE_VIDEO_SRC 자리를 업로드된 video URL 로 교체
      */}

            {/* ── 섹션 D: 충돌 알림 배너 (TODO — feat/realtime-alerts) ──
        구현 순서:
          1. latestFrame.alerts 가 비어있지 않으면 화면 상단에 빨간 배너 fixed 표시
          2. 사운드 재생 (new Audio('/alert.mp3').play())
          3. 알림 리스트 누적 — useState<CollisionAlert[]>([]) + setAlerts(prev => [...prev, ...new])
          4. 사용자 "확인" 클릭 → 배너 dismiss + backend 에 ack POST
      */}
        </div>
    );
}

export default App;
