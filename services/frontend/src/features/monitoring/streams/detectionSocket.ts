// 실시간 DetectionFrame WebSocket 연결과 메시지 파싱을 담당하는 모듈
import type { DetectionFrame } from '../types/detection';
import { normalizeDetectionFrame } from '../utils/detectionFrame';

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
      // backend JSON 또는 추론팀 JSON을 우선 unknown으로 받고 정규화 단계에서 형태를 맞춤
      const message = JSON.parse(event.data) as unknown;

      // tracks/alerts와 objects/collisions 차이를 여기서 흡수
      handlers.onFrame?.(normalizeDetectionFrame(message));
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
