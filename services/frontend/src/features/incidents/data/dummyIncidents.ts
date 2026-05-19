// 실제 사고 API가 생기기 전까지 실 사고 영역에서 사용할 더미데이터
import type { IncidentItem } from '../types/incident';

export const dummyIncidents: IncidentItem[] = [
  {
    id: 'incident-001',
    occurredAt: '2026-05-19T09:18:24+09:00',
    cameraId: 'cam-01',
    locationName: '1층 자재 창고 입구',
    forkliftLabel: '지게차 #7',
    description: '작업자 이동 중 지게차 측면 접촉 사고',
    severity: 'major',
  },
  {
    id: 'incident-002',
    occurredAt: '2026-05-19T10:42:11+09:00',
    cameraId: 'cam-02',
    locationName: '1층 자재 구역',
    forkliftLabel: '지게차 #3',
    description: '적재 구역 후진 중 근접 접촉 사고',
    severity: 'minor',
  },
  {
    id: 'incident-003',
    occurredAt: '2026-05-19T11:27:36+09:00',
    cameraId: 'cam-03',
    locationName: '2층 포장 구역',
    forkliftLabel: '지게차 #5',
    description: '교차 통로 진입 중 작업자 회피 실패 사고',
    severity: 'major',
  },
  {
    id: 'incident-004',
    occurredAt: '2026-05-19T13:05:49+09:00',
    cameraId: 'cam-05',
    locationName: '외부 하역장',
    forkliftLabel: '지게차 #2',
    description: '하역장 진입 구간에서 팔레트와 작업자 충돌',
    severity: 'critical',
  },
  {
    id: 'incident-005',
    occurredAt: '2026-05-19T14:21:03+09:00',
    cameraId: 'cam-01',
    locationName: '1층 자재 창고 입구',
    forkliftLabel: '지게차 #7',
    description: '시야 가림 상태에서 작업자 근접 접촉 사고',
    severity: 'major',
  },
];
