// 실시간 DetectionFrame WebSocket 연결과 메시지 파싱을 담당하는 모듈
import type { DetectionFrame } from '../types/detection';

export interface DetectionSocketHandlers {
  onOpen?: () => void;
  onFrame?: (frame: DetectionFrame) => void;
  onError?: (message: string) => void;
  onClose?: () => void;
}

export function createDetectionSocket(
  url = '/ws/detect',
  handlers: DetectionSocketHandlers = {},
) {
  // Vite 또는 nginx proxy가 /ws/detect를 backend WebSocket으로 넘김
  const socket = new WebSocket(url);

  socket.onopen = () => {
    // 연결 성공 상태를 React hook에 알려줌
    handlers.onOpen?.();
  };

  socket.onmessage = (event) => {
    try {
      // backend에서 내려온 JSON 문자열을 DetectionFrame으로 변환
      const frame = JSON.parse(event.data) as DetectionFrame;

      // 최신 프레임을 React hook으로 전달
      handlers.onFrame?.(frame);
    } catch (error) {
      // 한 프레임 파싱 실패는 다음 프레임 수신으로 회복 가능
      handlers.onError?.(error instanceof Error ? error.message : 'DetectionFrame 파싱 실패');
    }
  };

  socket.onerror = () => {
    // 브라우저 WebSocket error는 상세 원인이 제한적이므로 공통 메시지 사용
    handlers.onError?.('WebSocket connection error');
  };

  socket.onclose = () => {
    // 연결 종료 상태를 React hook에 알려줌
    handlers.onClose?.();
  };

  return socket;
}
