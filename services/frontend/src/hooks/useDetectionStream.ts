// /ws/detect WebSocket 구독 훅.
//
// 사용법:
//   const { latestFrame, connected, error } = useDetectionStream()
//   // latestFrame 이 null 아니면 매 프레임 새 값으로 갱신됨.
//
// 동작:
//   1. mount 시 WebSocket 연결 시도.
//   2. 매 메시지마다 JSON.parse → setLatestFrame.
//   3. unmount 시 연결 자동 종료.
//
// vite.config.ts 의 server.proxy 가 /ws → ws://localhost:8080 으로 forwarding.
// 운영(prod)에선 Nginx 가 같은 역할 (services/frontend/Dockerfile 참고).
//
// 확장 TODO (프론트 담당자):
//   - 자동 재연결 (exponential backoff). 현재는 onclose 시 그냥 끊긴 상태 유지.
//   - heartbeat / ping-pong 으로 dead connection 감지.
//   - 메시지 throttling — backend 가 30 fps 면 React re-render 부담 클 수 있음.
//     해결 옵션: requestAnimationFrame 으로 batch, 또는 latestFrameRef + state subset 만 update.

import { useEffect, useState } from 'react'
import type { DetectionFrame } from '../types/detection'

export interface UseDetectionStreamReturn {
  // 가장 최근에 받은 프레임. 아직 메시지 없으면 null.
  latestFrame: DetectionFrame | null
  // WebSocket 연결 상태. UI 에 🟢/🔴 표시용.
  connected: boolean
  // 에러 메시지 (연결 실패, 메시지 파싱 실패 등). 정상이면 null.
  error: string | null
}

export function useDetectionStream(url: string = '/ws/detect'): UseDetectionStreamReturn {
  const [latestFrame, setLatestFrame] = useState<DetectionFrame | null>(null)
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
        setLatestFrame(frame)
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

  return { latestFrame, connected, error }
}
