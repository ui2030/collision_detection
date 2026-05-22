# 프론트 대시보드 데이터 연결 계획

## 목적

완성된 DashboardPage 디자인과 위치는 유지하면서 하드코딩 데이터를 실제 API, WebSocket, 더미 데이터 hook으로 교체한다.

## 작업 범위

- 카메라 목록 API 연결.
- CCTV 영상 스트림 연결.
- DetectionOverlay WebSocket 연결.
- 오늘 알림 수 API 연결.
- 최근 알림 API 연결.
- 위험 추세 차트 API 연결.
- 실시간 위험 점수 WebSocket 연결.
- 실 사고 건수 더미 데이터 연결.
- 카메라 관리 모달 생성.
- 전체 알림 보기 모달 생성.
- 사고 이력 모달 생성.

## 제외 범위

- DashboardPage.css 레이아웃 변경.
- 백엔드 API 수정.
- 카메라 CRUD 실제 저장 API 연결.
- 실제 사고 API 연결.
- 단계별 대응 실제 제어 API 연결.