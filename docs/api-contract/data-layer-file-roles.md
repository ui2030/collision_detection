# 프론트 데이터 계층 파일 역할 정리

## 공통 계층

| 파일 | 역할 |
|---|---|
| `shared/api/httpClient.ts` | REST API 요청과 JSON 응답 처리 |
| `shared/hooks/usePollingQuery.ts` | loading, error, data, polling 상태 관리 |
| `shared/utils/date.ts` | 날짜와 시간 표시 변환 |
| `shared/utils/risk.ts` | risk 0~1 값을 0~100 점수와 위험 단계로 변환 |
| `shared/utils/camera.ts` | 기본 선택 카메라와 표시명 보조 처리 |

## alerts

| 파일 | 역할 |
|---|---|
| `api/eventsApi.ts` | `GET /api/events` 호출 |
| `hooks/useRecentAlerts.ts` | 원본 이벤트와 화면용 alertItems를 함께 제공하는 주 hook |
| `hooks/useRecentAlertItems.ts` | alertItems만 data 형태로 쓰고 싶을 때 사용하는 얇은 wrapper |
| `utils/alertViewModel.ts` | EventItem을 RecentAlertItemData로 변환 |
| `types/event.ts` | 이벤트 API 원본 타입과 최근 알림 표시 타입 |

`useRecentAlertItems.ts`는 API를 직접 호출하지 않는다. 사용처가 없으면 나중에 삭제 검토할 수 있다.

## cameras

| 파일 | 역할 |
|---|---|
| `api/camerasApi.ts` | `GET /api/cameras` 호출 |
| `hooks/useCameras.ts` | 카메라 목록 polling 조회 |
| `utils/cameraViewModel.ts` | CameraInfo를 좌측 목록 표시 데이터로 변환 |
| `types/camera.ts` | 카메라 API 타입과 카메라 관리 폼 타입 |

## stats

| 파일 | 역할 |
|---|---|
| `api/statsApi.ts` | summary, risk-history, detection-counts API 호출 |
| `hooks/useStatsSummary.ts` | 오늘 알림 수와 단계별 건수 조회 |
| `hooks/useRiskHistory.ts` | 위험 점수 이력 원본 조회 |
| `hooks/useDetectionCounts.ts` | 30분 등 지정 간격 감지 건수 조회 |
| `hooks/useRiskTrendData.ts` | 위험 점수와 감지 건수를 병합한 차트 데이터 제공 |
| `utils/riskTrend.ts` | 30분 bucket 기준 데이터 병합 |
| `types/stats.ts` | 통계 응답과 위험 추세 차트 타입 |

`useStatsHourly.ts`는 현재 코드에 없으며, 새 대시보드에서는 1시간 단위 훅을 사용하지 않는다.

## monitoring

| 파일 | 역할 |
|---|---|
| `streams/detectionSocket.ts` | WebSocket 연결과 메시지 수신 |
| `hooks/useDetectionStream.ts` | 최신 DetectionFrame, 연결 상태, 에러 상태 관리 |
| `streams/videoStream.ts` | cameraId를 `/stream/{number}.mjpg`로 변환 |
| `utils/detectionFrame.ts` | backend JSON과 추론팀 JSON을 프론트 표준 DetectionFrame으로 정규화 |
| `types/detection.ts` | 실시간 탐지, 추적, 충돌 알림 타입 |

## incidents

| 파일 | 역할 |
|---|---|
| `data/dummyIncidents.ts` | 실제 사고 API 전까지 사용할 더미 사고 이력 |
| `hooks/useDummyIncidents.ts` | 실 사고 건수와 사고 목록 제공 |
| `types/incident.ts` | 실 사고 카드와 사고 이력 모달 타입 |

실 사고는 최근 알림과 분리한다. 실제 API가 생기면 `dummyIncidents`를 API hook으로 교체한다.
