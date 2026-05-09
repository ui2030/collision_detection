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
//   - dev 테스트:  static mp4 ('/sample.mp4' 형태로 public/ 에 두기)
//   - 실시간:      MJPEG endpoint ('http://inference:8000/stream.mjpg') — <img> 로 교체 필요
//   - 업로드:      blob URL (URL.createObjectURL(file))
//   - WebRTC:      향후 도입 시 <video> srcObject 로 MediaStream 주입.
//
// MJPEG 로 전환 시 주의: <video> 는 MJPEG 직접 재생 안 됨 → <img src=...> 로 바꿔야 함.
// 분기 로직은 프론트 담당자가 추가 (props 에 type: 'mp4' | 'mjpeg' 추가).

import type { Track } from '../types/detection'
import { DetectionOverlay } from './DetectionOverlay'

interface VideoViewProps {
  src: string
  // 영상 원본 해상도. YOLO 입력과 동일해야 박스 위치 정확함.
  videoWidth: number
  videoHeight: number
  // 현재 프레임의 트랙 목록. WebSocket 메시지마다 갱신.
  tracks: Track[]
}

export function VideoView({ src, videoWidth, videoHeight, tracks }: VideoViewProps) {
  return (
    <div
      className="VideoView"
      style={{
        position: 'relative',
        width: '100%',
        maxWidth: videoWidth,
        // 영상 비율 유지 — 부모 컨테이너 너비에 맞춰 높이 자동 계산.
        aspectRatio: `${videoWidth} / ${videoHeight}`,
        backgroundColor: '#000',  // 영상 로딩 전 검은 배경.
      }}
    >
      <video
        src={src}
        controls
        autoPlay
        muted        // 자동재생 정책상 muted 필수 (Chrome / Safari).
        playsInline  // iOS 에서 전체화면 강제 진입 방지.
        style={{
          width: '100%',
          height: '100%',
          display: 'block',
        }}
      />
      <DetectionOverlay
        tracks={tracks}
        videoWidth={videoWidth}
        videoHeight={videoHeight}
      />
    </div>
  )
}
