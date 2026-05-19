// DetectionFrame WebSocket 구독 상태를 관리하는 React 훅
import { useEffect, useState } from 'react';
import { createDetectionSocket } from '../streams/detectionSocket';
import type { DetectionFrame } from '../types/detection';

export interface UseDetectionStreamReturn {
  latestFrame: DetectionFrame | null;
  connected: boolean;
  error: string | null;
}

export function useDetectionStream(url = '/ws/detect'): UseDetectionStreamReturn {
  const [latestFrame, setLatestFrame] = useState<DetectionFrame | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let socket: WebSocket;

    try {
      socket = createDetectionSocket(url, {
        onOpen: () => {
          // 연결 성공 시 상단 LIVE 상태나 연결 배지에서 사용
          setConnected(true);
          setError(null);
        },
        // 새 프레임이 올 때마다 최신 프레임만 교체
        onFrame: setLatestFrame,
        // 파싱 실패나 연결 오류 메시지 저장
        onError: setError,
        // 연결 종료 시 화면에서 끊김 상태를 표시할 수 있게 처리
        onClose: () => setConnected(false),
      });
    } catch (error) {
      // WebSocket 생성 자체가 실패한 경우 화면에 에러 표시
      setError(error instanceof Error ? error.message : 'WebSocket 생성 실패');
      return undefined;
    }

    // url이 바뀌거나 컴포넌트가 사라지면 기존 WebSocket 연결 종료
    return () => socket.close();
  }, [url]);

  return { latestFrame, connected, error };
}
