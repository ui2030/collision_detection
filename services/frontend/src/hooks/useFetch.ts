// 반복 폴링 범용 fetch 훅.
//
// 사용법:
//   const { data, loading, error } = usePollingFetch<MyType>('/api/some', 10_000)
//
// 동작:
//   - mount 직후 즉시 1회 fetch.
//   - 이후 intervalMs 마다 자동 재호출.
//   - unmount 시 인터벌 해제.
//   - url 변경 시 이전 인터벌 정리 후 즉시 재시작.

import { useCallback, useEffect, useState } from 'react'

export interface FetchState<T> {
  data: T | null
  loading: boolean
  error: string | null
}

export function usePollingFetch<T>(url: string, intervalMs = 10_000): FetchState<T> {
  const [state, setState] = useState<FetchState<T>>({ data: null, loading: true, error: null })

  const load = useCallback(async () => {
    try {
      const res = await fetch(url)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: T = await res.json()
      setState({ data, loading: false, error: null })
    } catch (e) {
      // 이전 data 는 유지하고 error 만 갱신 — 일시적 네트워크 오류로 화면이 비는 것 방지.
      setState(prev => ({
        ...prev,
        loading: false,
        error: e instanceof Error ? e.message : '요청 실패',
      }))
    }
  }, [url])

  useEffect(() => {
    load()
    const id = setInterval(load, intervalMs)
    return () => clearInterval(id)
  }, [load, intervalMs])

  return state
}
