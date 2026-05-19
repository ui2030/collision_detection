# 프론트 데이터 연결 상태 이중 체크

## 목적

프론트 기능 구현 전에 어떤 데이터가 이미 연결 가능하고, 어떤 데이터는 프론트에서 변환해야 하며, 어떤 데이터는 백엔드 또는 추론 데이터 계약이 필요한지 정리한다.

## 바로 연결 가능한 데이터

| 화면 영역 | 프론트 파일 | 데이터 출처 | 상태 |
|---|---|---|---|
| 좌측 카메라 목록 | `features/cameras` | `GET /api/cameras` | 연결 가능 |
| 오늘 알림 수 | `features/stats` | `GET /api/stats/summary` | 연결 가능 |
| 최근 알림 | `features/alerts` | `GET /api/events` | 연결 가능 |
| 위험 점수 추세 | `features/stats` | `GET /api/stats/risk-history` | 연결 가능 |
| 30분 감지 건수 | `features/stats` | `GET /api/stats/detection-counts` | 연결 가능 |
| 실시간 탐지 프레임 | `features/monitoring` | `WS /ws/detect` | 연결 가능 |
| CCTV 영상 표시 주소 | `features/monitoring/streams/videoStream.ts` | `/stream/{cameraNumber}.mjpg` | 연결 가능 |
| 실 사고 건수 | `features/incidents` | 더미데이터 | 초기 구현 가능 |

## 프론트에서 변환해서 쓰는 데이터

| 원본 | 변환 결과 | 파일 |
|---|---|---|
| `cam-01` | `CAM 01` | `cameraViewModel.ts` |
| `online` | `실시간` | `cameraViewModel.ts` |
| `risk: 0.82` | `82점` | `shared/utils/risk.ts` |
| `reason` 원문 | 한국어 알림 문구 | `alertViewModel.ts` |
| `risk-history + detection-counts` | 30분 차트 포인트 | `riskTrend.ts` |
| 추론팀 `objects/collisions` | 프론트 `tracks/alerts` | `detectionFrame.ts` |

## 현재 코드에서 수정한 항목

- `statsApi.ts`에 남아 있던 1시간 단위 `getStatsHourly`를 제거했다.
- 현재 대시보드는 30분 단위 추세를 쓰므로 `useRiskTrendData`와 `useDetectionCounts`를 기준으로 한다.
- `detectionFrame.ts`가 추론팀 JSON의 `objects`, `collisions`, `bbox [x1,y1,x2,y2]`, `ttc_sec`를 프론트 표준 구조로 변환하도록 보강했다.
- 실 사고 영역은 실제 API가 없으므로 `dummyIncidents.ts`, `useDummyIncidents.ts`, `incident.ts`를 채웠다.

## 아직 백엔드 또는 추론 계약이 필요한 데이터

| 데이터 | 필요한 이유 | 담당 |
|---|---|---|
| `DetectionFrame.camera_id` | 선택 카메라 기준 프레임 필터링 | 추론 또는 backend streaming |
| `DetectionFrame.frame_size` | bbox 스케일링 정확도 | 추론 또는 backend streaming |
| `Track.state` | active/predict/lost 점선 표시 | 추론 트래커 |
| `Track.asset_id` | 지게차 운영 번호 고정 표시 | 추론 또는 장비 관리 API |
| `CollisionAlert.distance_px` | 상세 위험 설명 | 추론 충돌 판정 |
| `CollisionAlert.detected_by` | CPA/Zone 구분 표시 | 추론 충돌 판정 |
| 카메라 CRUD API | 카메라 관리 팝업 실제 저장 | backend |
| 실 사고 API | 더미데이터를 실제 사고 이력으로 전환 | backend |

## 비판적 리뷰

`getStatsHourly`는 현재 화면에서 쓰지 않는데 남아 있어 1시간 단위 데이터를 쓰는 것처럼 혼동을 만들었다. 새 대시보드는 30분 단위로 확정되었으므로 프론트 데이터 계층에서는 `getDetectionCounts`와 `useRiskTrendData`만 사용한다.

추론팀 문서의 JSON과 현재 backend WebSocket JSON은 이름이 다르다. 프론트는 당장 두 구조를 모두 받을 수 있게 정규화했지만, 장기적으로는 `tracks/alerts`로 갈지 `objects/collisions`로 갈지 데이터 계약을 확정해야 한다.
