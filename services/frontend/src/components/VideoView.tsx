// 영상 + 검출 오버레이 합성 컨테이너.
//
// 구조:
//   <div style={position:relative, aspectRatio: WxH}>
//     <video ... />                 ← 영상 (z=0)
//     <DetectionOverlay ... />       ← SVG 박스 (z=1, pointer-events:none)
//   </div>
//
// 좌표계 처리 — 가장 까다로운 부분:
//   - YOLO 가 주는 bbox 는 영상 원본 해상도 기준 (예: 1920x1080 px).
//   - DOM 의 <video> 는 CSS 로 스케일링 (예: 960x540 으로 축소 표시).
//   - 직접 좌표 변환하지 않고 SVG viewBox 트릭 사용:
//       SVG viewBox = "0 0 originalW originalH"
//       SVG 크기 = video 와 동일 (CSS 100%)
//       → 브라우저가 자동으로 좌표 매핑 → 박스 위치 정확.
//
// 영상 소스 (props.src) 옵션:
//   - 실시간 스트림:  '/stream.mjpg' — Vite proxy 경유 → inference MJPEG endpoint
//                     isStream=true 로 전달 → <img> 태그로 렌더링 (MJPEG 는 <video> 재생 불가)
//   - 정적 테스트:    '/sample.mp4' — public/ 에 파일 두면 자동 서빙, isStream=false
//   - 업로드:         blob URL (URL.createObjectURL(file))
//   - WebRTC:         향후 도입 시 <video> srcObject 로 MediaStream 주입.

import type { Track } from "../types/detection";
import { DetectionOverlay } from "./DetectionOverlay";

interface VideoViewProps {
    src: string;
    // 영상 원본 해상도. YOLO 입력과 동일해야 박스 위치 정확함.
    videoWidth: number;
    videoHeight: number;
    // 현재 프레임의 트랙 목록. WebSocket 메시지마다 갱신.
    tracks: Track[];
    // true 면 <img> 태그로 MJPEG 스트림 수신, false(기본값) 면 <video> 태그로 파일 재생.
    isStream?: boolean;
}

export function VideoView({
    src,
    videoWidth,
    videoHeight,
    tracks,
    isStream = false,
}: VideoViewProps) {
    // src 주소에 .mjpg 가 포함되어 있으면 자동으로 스트림 모드로 작동하게 할 수도 있습니다.
    const useStreamMode = isStream || src.includes(".mjpg");

    return (
        <div
            className="VideoView"
            style={{
                position: "relative",
                width: "100%",
                maxWidth: videoWidth,
                // 영상 비율 유지 — 부모 컨테이너 너비에 맞춰 높이 자동 계산.
                aspectRatio: `${videoWidth} / ${videoHeight}`,
                backgroundColor: "#000", // 영상 로딩 전 검은 배경.
                overflow: "hidden", // 영상이 컨테이너 밖으로 나가는 것 방지
            }}
        >
            {useStreamMode ? (
                /* 1. 실시간 MJPEG 스트림 모드: <img> 태그 사용 */
                <img
                    src={src}
                    alt="Realtime AI Stream"
                    style={{
                        width: "100%",
                        height: "100%",
                        objectFit: "contain", // 영상 비율 깨지지 않게 채움
                        display: "block",
                    }}
                />
            ) : (
                /* 2. 일반 비디오 파일 모드: <video> 태그 사용 */
                <video
                    src={src}
                    controls
                    autoPlay
                    muted
                    playsInline
                    style={{
                        width: "100%",
                        height: "100%",
                        display: "block",
                    }}
                />
            )}

            {/* DetectionOverlay: position:absolute 로 영상 위에 겹침. pointer-events:none 으로 클릭 투과. */}
            <DetectionOverlay
                tracks={tracks}
                videoWidth={videoWidth}
                videoHeight={videoHeight}
            />
        </div>
    );
}
