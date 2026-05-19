// 실제 사고 API 연결 전 더미 사고 이력을 제공하는 React 훅
import { useMemo } from 'react';
import { dummyIncidents } from '../data/dummyIncidents';
import type { IncidentSummary } from '../types/incident';

export function useDummyIncidents(): IncidentSummary {
  return useMemo(
    () => ({
      // 실 사고 건수는 최근 알림/오늘 알림 수와 분리해서 계산
      todayTotal: dummyIncidents.length,
      items: dummyIncidents,
    }),
    [],
  );
}
