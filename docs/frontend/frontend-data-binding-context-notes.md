# 프론트 대시보드 데이터 연결 작업 메모

## 결정 사항

- DashboardPage.css의 배치, 크기, 색상은 수정하지 않는다.
- DashboardPage.tsx의 기존 className은 최대한 유지한다.
- 카메라 관리, 전체 알림 보기, 사고 이력은 새 페이지가 아니라 모달로 구현한다.
- 실 사고 건수는 실제 API가 없으므로 incidents feature의 더미 데이터를 사용한다.
- 최근 알림과 실 사고 이력은 분리한다.