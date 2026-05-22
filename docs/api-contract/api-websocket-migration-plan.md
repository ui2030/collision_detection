# 프론트 API와 WebSocket 데이터 연결 이전 계획

## 작업 목표

기존 임시 프론트의 API, polling, WebSocket 연결 코드를 새 feature-based 구조로 옮긴다.

이번 단계는 화면 레이아웃 구현이 아니라 데이터 연결 기반 구조를 만드는 작업이다.

## 작업 범위

- 기존 `useFetch.ts`의 polling fetch 구조를 `shared/api/httpClient.ts`, `shared/hooks/usePollingQuery.ts`로 분리한다.
- 기존 `useStats.ts`의 통계 API 경로를 `features/stats` 하위 api, hook, type으로 분리한다.
- 기존 `useEvents.ts`의 이벤트 API 경로를 `features/alerts` 하위 api, hook, type으로 분리한다.
- 기존 `useSystem.ts`의 카메라 API 경로를 `features/cameras` 하위 api, hook, type으로 분리한다.
- 기존 `useDetectionStream.ts`의 WebSocket 연결을 `features/monitoring/streams`와 hook으로 분리한다.
- 기존 `types/api.ts`, `types/detection.ts`를 feature별 타입 파일로 분리한다.

## 검증 기준

- `npx tsc -b`가 통과해야 한다.
- `npm run build`는 Vite 실행 환경까지 포함하므로 실행 결과를 별도로 기록한다.

## 제외 범위

- 메인 대시보드 레이아웃 구현.
- 카메라 관리 팝업 UI 구현.
- 실 사고 이력 모달 구현.
- 실제 카메라 CRUD API 구현.
- 실제 30분 단위 감지 건수 API 구현.

## 주의 사항

- 최근 알림은 실 사고 데이터와 섞지 않는다.
- 현재 backend의 `/api/cameras`는 원본 RTSP URL을 `stream_url`로 내려주므로, 프론트 화면 표시용 경로는 `videoStream.ts`에서 `/stream/{cameraNumber}.mjpg`로 변환한다.
- 현재 backend에는 30분 단위 감지 건수 API가 없으므로 프론트에서 임의로 감지 건수를 30분 단위로 조작하지 않는다.
