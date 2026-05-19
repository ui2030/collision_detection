// /ws/detect WebSocket 구독 훅.
//
// 사용법:
//   const { frames, connected, error } = useDetectionStream()
//   const camFrame = frames['cam-01']   // 카메라별 최신 frame (없으면 undefined)
//
// 동작:
//   1. mount 시 WebSocket 연결 시도.
//   2. 매 메시지마다 JSON.parse → frame.cam_id 키로 Record 에 upsert.
//      즉 카메라마다 최신 1 프레임씩 유지 (다른 카메라 frame 이 덮어쓰지 않음).
//   3. unmount 시 연결 자동 종료.
//
// 다중 카메라 라우팅:
//   inference 가 카메라별로 DetectionFrame.cam_id 채워 보냄 (예: "cam-01", "cam-02").
//   같은 WS 채널을 카메라 N 개가 공유하지만 cam_id 가 라우팅 키 역할.
//   App.tsx 가 selectedCam 으로 frames[selectedCam] 만 골라 VideoPanel 에 전달.
//
// vite.config.ts 의 server.proxy 가 /ws → ws://localhost:8080 으로 forwarding.
// 운영(prod)에선 Nginx 가 같은 역할 (services/frontend/Dockerfile 참고).
//
// 확장 TODO (프론트 담당자):
//   - 자동 재연결 (exponential backoff). 현재는 onclose 시 그냥 끊긴 상태 유지.
//   - heartbeat / ping-pong 으로 dead connection 감지.
//   - 메시지 throttling — backend 가 30 fps 면 React re-render 부담 클 수 있음.
//     해결 옵션: requestAnimationFrame 으로 batch, 또는 frames ref + state subset 만 update.

import { useEffect, useState } from 'react'
import type { DetectionFrame } from '../types/detection'

export interface UseDetectionStreamReturn {
  // 카메라 cam_id 를 키로 한 최신 프레임 dict. 아직 메시지 없거나 그 카메라에서 안 왔으면 키 없음.
  frames: Record<string, DetectionFrame>
  // WebSocket 연결 상태. UI 에 🟢/🔴 표시용.
  connected: boolean
  // 에러 메시지 (연결 실패, 메시지 파싱 실패 등). 정상이면 null.
  error: string | null
}

export function useDetectionStream(url: string = '/ws/detect'): UseDetectionStreamReturn {
  const [frames, setFrames] = useState<Record<string, DetectionFrame>>({})
  const [connected, setConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // WebSocket 생성. URL 이 잘못되면 throw 가능 → try/catch 필요.
    let ws: WebSocket | null = null
    try {
      ws = new WebSocket(url)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'WebSocket 생성 실패')
      return
    }

    ws.onopen = () => {
      setConnected(true)
      setError(null)
    }

    ws.onmessage = (event) => {
      try {
        const frame: DetectionFrame = JSON.parse(event.data)
        // cam_id 별로 분리 저장 — 다른 카메라 frame 이 덮어쓰지 않음.
        // 예전엔 단일 latestFrame 이라 카메라 N 개면 마지막 도착한 cam 의 박스만 보였음.
        setFrames(prev => ({ ...prev, [frame.cam_id]: frame }))
      } catch (e) {
        // 잘못된 JSON 은 console 에만 남기고 진행. 한 프레임 무시해도 다음 프레임 도착함.
        // eslint-disable-next-line no-console
        console.error('WebSocket message parse error:', e, event.data)
      }
    }

    ws.onerror = () => {
      setError('WebSocket connection error')
    }

    ws.onclose = () => {
      setConnected(false)
      // TODO: 자동 재연결 — setTimeout 으로 backoff 후 재연결 시도.
      //       단순히 useEffect deps 에 retryKey 추가하고 setRetryKey(k => k+1) 패턴.
    }

    // unmount 시 연결 정리.
    return () => {
      ws?.close()
    }
  }, [url])

  return { frames, connected, error }
}
