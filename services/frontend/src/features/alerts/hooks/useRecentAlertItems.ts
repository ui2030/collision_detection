// 최근 알림 화면에서 변환된 알림 배열만 간단히 사용할 때 쓰는 보조 React 훅
import { useRecentAlerts } from './useRecentAlerts';

export function useRecentAlertItems(limit = 8, intervalMs = 10_000) {
  const { alertItems, loading, error } = useRecentAlerts(limit, intervalMs);

  return {
    // 기존 usePollingQuery 반환 형태와 맞춰 화면용 배열을 data로 제공
    data: alertItems,
    loading,
    error,
  };
}
