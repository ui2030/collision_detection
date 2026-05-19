// 카메라 목록 조회 상태를 관리하는 React 훅
import { useCallback } from 'react';
import { usePollingQuery } from '../../../shared/hooks/usePollingQuery';
import { getCameras } from '../api/camerasApi';

export function useCameras(intervalMs = 30_000) {
  // usePollingQuery가 queryFn 변경을 감지하므로 useCallback으로 함수 참조 고정
  const queryFn = useCallback(() => getCameras(), []);

  // 카메라 상태는 자주 바뀌지 않으므로 기본 30초 주기로 갱신
  return usePollingQuery(queryFn, { intervalMs });
}
