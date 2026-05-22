// data 상태를 관리합니다.
// loading 상태를 관리합니다.
// error 상태를 관리합니다.
// 일정 시간마다 API를 다시 호출합니다.

// 일정 주기로 비동기 데이터를 다시 가져오는 공통 React 훅
import { useCallback, useEffect, useState } from 'react';

export interface QueryState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

export interface UsePollingQueryOptions {
  intervalMs?: number;
  enabled?: boolean;
}

export function usePollingQuery<T>(
  queryFn: () => Promise<T>,
  options: UsePollingQueryOptions = {},
): QueryState<T> {
  // intervalMs는 화면별 갱신 주기를 다르게 주기 위한 값
  const { intervalMs = 10_000, enabled = true } = options;

  const [state, setState] = useState<QueryState<T>>({
    data: null,
    // 비활성 상태에서는 처음부터 로딩 표시를 하지 않음
    loading: enabled,
    error: null,
  });

  const load = useCallback(async () => {
    try {
      const data = await queryFn();

      // 요청 성공 시 이전 에러는 제거하고 최신 데이터로 교체
      setState({ data, loading: false, error: null });
    } catch (error) {
      // 일시적 실패 시 기존 data 유지
      setState((prev) => ({
        ...prev,
        loading: false,
        error: error instanceof Error ? error.message : '요청 실패',
      }));
    }
  }, [queryFn]);

  useEffect(() => {
    if (!enabled) {
      // 조건부 조회가 꺼진 경우 화면이 계속 loading으로 남지 않게 처리
      setState((prev) => ({ ...prev, loading: false }));
      return undefined;
    }

    // 화면 진입 직후 1회 즉시 조회
    load();

    // 이후 지정된 주기마다 최신 데이터 조회
    const intervalId = window.setInterval(load, intervalMs);

    // 컴포넌트가 사라질 때 polling 중지
    return () => window.clearInterval(intervalId);
  }, [enabled, intervalMs, load]);

  return state;
}
