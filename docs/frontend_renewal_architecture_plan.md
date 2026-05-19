# 지게차 충돌 방지 프론트 신규 구현 설계 정리

## 1. 문서 목적

이 문서는 현재 프로젝트의 기존 프론트 연결 데이터를 재사용하면서, 새 프론트를 Feature-based 구조로 다시 구현하기 위한 기준을 정리한 문서입니다.

목표는 다음과 같습니다.

```text
기존 프론트 디자인을 그대로 재사용하는 것이 아니라,
기존 프로젝트에 이미 연결되어 있는 데이터 소스와 통신 구조를 재사용해서
새로운 관제 대시보드 프론트를 구현한다.
```

참고 화면 기준 주요 영역은 다음입니다.

```text
상단 헤더.
좌측 카메라 목록.
중앙 실시간 CCTV 모니터링 화면.
하단 시간대별 위험 추세 그래프.
하단 최근 알림.
우측 오늘 알림 수.
우측 실 사고 건수.
우측 실시간 위험 점수.
우측 단계별 대응.
```

## 2. 작업 브랜치 기준

메인 브랜치 최신화 후 새 브랜치를 생성합니다.

```bash
git checkout main
git pull origin main
git checkout -b feat/frontend-renewal
```

브랜치명은 Git 컨벤션의 `feat/<짧은-설명>` 형식을 따릅니다.

## 3. 현재 프로젝트에서 재사용할 데이터 출처

현재 프로젝트의 프론트 데이터 연결은 대부분 `services/frontend/src/hooks`와 `services/frontend/src/types`에 있습니다.

```text
services/frontend/src/types/api.ts
services/frontend/src/types/detection.ts
services/frontend/src/hooks/useFetch.ts
services/frontend/src/hooks/useStats.ts
services/frontend/src/hooks/useEvents.ts
services/frontend/src/hooks/useSystem.ts
services/frontend/src/hooks/useDetectionStream.ts
services/frontend/src/App.tsx
services/frontend/src/components/VideoPanel.tsx
services/frontend/vite.config.ts
services/frontend/nginx.conf
```

현재 구조에서는 hook이 다음 역할을 같이 담당하고 있습니다.

```text
API URL 관리.
fetch 실행.
WebSocket 연결.
loading/error/data 상태 관리.
polling 관리.
화면에서 쓰기 위한 일부 가공.
```

새 프론트에서는 이 역할을 나눕니다.

```text
api = REST API 요청 담당.
streams = 영상 스트림 URL과 WebSocket 연결 담당.
hooks = React 상태 관리와 화면용 가공 담당.
components = 화면 표시 담당.
```

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> a80b033 (feat: 프론트 신규 작업공간 구성)
## 새 프론트 설정 기준

새 `services/frontend`는 기존 프론트 코드를 직접 수정하는 방식이 아니라, 기존 프론트를 `services/frontend_legacy`로 보존한 뒤 새 Vite 기반 프론트를 다시 구성한다.

```text
services/frontend_legacy = 기존 프론트 백업 및 데이터 연결 참고용.
services/frontend = 새 프론트 작업공간.
```

새 프론트는 다음 기준으로 구성한다.

```text
React 19.
Vite 8.
TypeScript 6.
Node 22 기반 Docker build.
Feature-based 구조.
```
개발 환경과 Docker 운영 환경의 프록시는 분리한다.

```text
개발 환경.
  vite.config.ts가 /api, /ws, /stream 프록시 담당.

Docker runtime 환경.
  nginx.conf가 /api, /ws, /stream 프록시 담당.
```

vite.config.ts는 Docker Compose 기준 기본값을 유지한다.

```text
/api    -> http://backend:8080
/ws     -> ws://backend:8080
/stream -> http://inference:8000
```

Windows 로컬에서 npm run dev로 실행할 경우에는 .env.local로 localhost 값을 주입한다.
```text
VITE_BACKEND_HTTP_URL=http://localhost:8080
VITE_BACKEND_WS_URL=ws://localhost:8080
VITE_INFERENCE_HTTP_URL=http://localhost:8000
```


<<<<<<< HEAD
=======
>>>>>>> 4624ba0 (feat: 프론트 신규 작업공간 구성)
=======
>>>>>>> a80b033 (feat: 프론트 신규 작업공간 구성)
## 4. 통신 방식 구분

새 프론트에서도 기존과 동일하게 3가지 통신 방식을 사용합니다.

| 구분 | 프론트 경로 | 실제 서버 | 목적 |
|---|---|---|---|
| MJPEG 영상 스트림 | `/stream/{cam_id}.mjpg` | inference | CCTV 화면 표시 |
| WebSocket | `/ws/detect` | backend | 실시간 DetectionFrame 수신 |
| REST API | `/api/...` | backend | 통계, 이벤트, 카메라, 구역 데이터 조회 |

프록시 기준은 유지합니다.

```text
/api    -> backend:8080
/ws     -> backend:8080
/stream -> inference:8000
```

개발 환경은 `vite.config.ts`, 운영 환경은 `nginx.conf`에서 이 역할을 담당합니다.

## 5. 새 프론트 추천 구조

혼자 작업하더라도 이 프로젝트는 기능 단위가 명확한 관제 대시보드이므로 가벼운 Feature-based 구조를 사용합니다.

```text
src/
  app/
    main.tsx
    App.tsx

  pages/
    DashboardPage.tsx

  shared/
    api/
      httpClient.ts
    hooks/
      usePollingQuery.ts
    utils/
      date.ts
      risk.ts
      camera.ts
      format.ts
    components/
      Loading.tsx
      ErrorMessage.tsx
      Modal.tsx
      Panel.tsx

  features/
    monitoring/
      components/
        VideoMonitor.tsx
        DetectionOverlay.tsx
        DetectionBox.tsx
        CollisionWarningMarker.tsx
        RiskAreaOverlay.tsx
      hooks/
        useDetectionStream.ts
      streams/
        detectionSocket.ts
        videoStream.ts
      types/
        detection.ts

    cameras/
      api/
        camerasApi.ts
      hooks/
        useCameras.ts
      components/
        CameraListPanel.tsx
        CameraListItem.tsx
      types/
        camera.ts

    stats/
      api/
        statsApi.ts
      hooks/
        useStatsSummary.ts
        useRiskHistory.ts
        useStatsHourly.ts
      components/
        TodayAlertCard.tsx
        RiskScoreCard.tsx
        RiskGauge.tsx
        RiskTrendChart.tsx
      types/
        stats.ts

    alerts/
      api/
        eventsApi.ts
      hooks/
        useRecentAlerts.ts
      components/
        RecentAlertList.tsx
        RecentAlertItem.tsx
      types/
        event.ts

    incidents/
      data/
        dummyIncidents.ts
      hooks/
        useDummyIncidents.ts
      components/
        AccidentCountCard.tsx
        IncidentDetailModal.tsx
      types/
        incident.ts

    actions/
      components/
        QuickActions.tsx
        ActionCard.tsx
      types/
        action.ts
```

초기에는 `zones` feature는 만들지 않아도 됩니다. 참고 화면에는 구역별 현황 표가 직접 보이지 않기 때문입니다. 나중에 히트맵이나 구역 위험 패널을 추가하면 `features/zones`를 추가합니다.

## 6. 기존 파일과 새 구조 매핑

| 새 파일 | 현재 프로젝트 출처 | 가져올 내용 |
|---|---|---|
| `shared/api/httpClient.ts` | `hooks/useFetch.ts` | fetch, 응답 JSON 변환, HTTP 에러 처리 |
| `shared/hooks/usePollingQuery.ts` | `hooks/useFetch.ts` | loading/error/data, interval polling 처리 |
| `features/stats/api/statsApi.ts` | `hooks/useStats.ts` | stats API URL |
| `features/stats/hooks/useStatsSummary.ts` | `hooks/useStats.ts` | 오늘 알림 수, 단계별 건수 상태 관리 |
| `features/stats/hooks/useRiskHistory.ts` | `hooks/useStats.ts` | 위험도 추세 상태 관리 |
| `features/stats/hooks/useStatsHourly.ts` | `hooks/useStats.ts` | 시간대별 감지 건수 상태 관리 |
| `features/alerts/api/eventsApi.ts` | `hooks/useEvents.ts` | 이벤트 목록 API URL |
| `features/alerts/hooks/useRecentAlerts.ts` | `hooks/useEvents.ts` | 최근 알림 목록 상태 관리 |
| `features/cameras/api/camerasApi.ts` | `hooks/useSystem.ts` | 카메라 목록 API URL |
| `features/cameras/hooks/useCameras.ts` | `hooks/useSystem.ts` | 카메라 목록 상태 관리 |
| `features/monitoring/hooks/useDetectionStream.ts` | `hooks/useDetectionStream.ts` | latestFrame, connected, error 상태 관리 |
| `features/monitoring/streams/detectionSocket.ts` | `hooks/useDetectionStream.ts` | WebSocket 연결과 메시지 파싱 |
| `features/monitoring/streams/videoStream.ts` | `App.tsx` | `cam-01 -> /stream/1.mjpg` 변환 로직 |
| `features/monitoring/types/detection.ts` | `types/detection.ts` | DetectionFrame, Track, BBox, CollisionAlert 타입 |
| `features/stats/types/stats.ts` | `types/api.ts` | StatsSummary, RiskHistory, Hourly 타입 |
| `features/alerts/types/event.ts` | `types/api.ts` | EventItem, EventsResponse 타입 |
| `features/cameras/types/camera.ts` | `types/api.ts` | CameraInfo, CamerasResponse 타입 |

## 7. 화면 영역별 데이터 설계

### 7.1 상단 헤더

화면 요소입니다.

```text
시스템명.
현재 날짜와 시간.
알림 아이콘.
야간 모드 버튼.
운영자 메뉴.
```

기존 데이터 사용 여부입니다.

| 항목 | 기존 데이터 | 처리 방식 |
|---|---|---|
| 시스템명 | 없음 | 상수 문자열 사용 |
| 현재 날짜와 시간 | 브라우저 시간 | `useClock` 또는 Header 내부 상태 사용 |
| 알림 아이콘 | 없음 | UI만 구현 |
| 야간 모드 | 없음 | UI 상태만 구현 |
| 운영자 | 없음 | 더미 텍스트 사용 |

초기 구현에서는 backend API가 필요하지 않습니다.

### 7.2 좌측 카메라 목록

화면 요소입니다.

```text
전체 카메라 수.
카메라 ID.
카메라 위치명.
실시간/오프라인 상태.
선택된 카메라 강조.
```

기존 데이터 출처입니다.

```text
GET /api/cameras
```

기존 타입입니다.

```text
CameraInfo.id
CameraInfo.name
CameraInfo.stream_url
CameraInfo.status
```

부족한 데이터입니다.

```text
전체 12대 같은 실제 전체 카메라 수.
CAM 01 같은 별도 표시명.
1층 자재 창고 입구 같은 상세 위치명.
실시간이라는 상태 라벨.
카메라 관리 버튼 기능.
```

현재 backend는 카메라 2개 고정값을 반환합니다. 참고 화면처럼 12개 카메라를 표시하려면 프론트 더미 카메라 데이터를 쓰거나, 백엔드 카메라 목록을 확장해야 합니다.

초기 구현 방향입니다.

```text
/api/cameras 응답을 우선 사용.
화면 디자인상 5개 이상이 필요하면 프론트 mock camera list를 임시로 사용.
실제 연동 단계에서 /api/cameras를 확장.
```

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 카메라 관리 정책

카메라 관리 팝업은 카메라 추가, 수정, 삭제 UI를 제공한다.

관리자가 직접 입력하는 값은 다음으로 제한한다.

- 카메라 표시명
- 카메라 위치
- 원본 카메라 주소
- 사용 여부
- 설명

관리자가 직접 입력하지 않는 값은 다음과 같다.

- 내부 camera_id
- 프론트 표시용 stream_url
- WebSocket 연결 경로
- inference 서버 내부 매핑 경로

`camera_id`와 `stream_url`은 시스템이 자동 생성한다.

예시.

- camera_id: `cam-01`
- stream_url: `/stream/cam-01.mjpg`

초기 구현에서는 프론트 mock 또는 기존 `GET /api/cameras` 응답을 사용한다. 이후 실제 저장이 필요하면 백엔드에 `POST /api/cameras`, `PUT /api/cameras/{camera_id}`, `DELETE /api/cameras/{camera_id}`를 추가한다.

<<<<<<< HEAD
=======
>>>>>>> 4624ba0 (feat: 프론트 신규 작업공간 구성)
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 7.3 중앙 실시간 CCTV 화면

화면 요소입니다.

```text
선택 카메라 위치 제목.
LIVE 상태.
영상 해상도 표시.
CCTV 영상.
사람 bbox.
지게차 bbox.
객체 라벨.
충돌 위험 감지 배너.
위험 영역 시각화.
```

기존 데이터 출처입니다.

```text
영상: /stream/{cam_id}.mjpg
탐지 결과: /ws/detect
```

기존 타입입니다.

```text
DetectionFrame
Track
BBox
Direction
CollisionAlert
PredictedPoint
```

사용 가능한 데이터입니다.

```text
track.class_name
track.track_id
track.bbox
track.direction
track.risk
alert.risk
alert.reason
alert.ttc_seconds
alert.predicted_point
```

부족한 데이터입니다.

```text
실제 영상 해상도 메타데이터.
카메라별 DetectionFrame 필터링 정보.
위험 삼각형 또는 위험 폴리곤 좌표.
객체별 한국어 라벨.
지게차 번호, 예: 지게차 #7.
현재 선택 카메라의 정확한 층/구역명.
```

초기 구현 방향입니다.

```text
영상은 /stream/{cam_id}.mjpg로 표시.
bbox와 라벨은 DetectionFrame.tracks로 표시.
경고 아이콘은 DetectionFrame.alerts.predicted_point로 표시.
위험 영역 삼각형은 현재 데이터에 없으므로 프론트에서 bbox 중심점과 predicted_point를 이용해 시각적으로만 계산.
해상도 1920x1080 표시는 우선 UI 고정값 또는 상수로 처리.
```

주의할 점입니다.

현재 코드에는 `VIDEO_WIDTH = 1280`, `VIDEO_HEIGHT = 720` 고정값이 있습니다. 참고 화면은 1920x1080을 표시합니다. 실제 추론 좌표계와 화면 표시 좌표계가 다르면 bbox 위치가 어긋날 수 있습니다. 새 프론트에서는 `VIDEO_WIDTH`, `VIDEO_HEIGHT`를 상수로 한 곳에서 관리하고, 나중에 DetectionFrame에 width/height가 추가되면 그 값을 우선 사용하도록 설계합니다.

### 7.4 시간대별 위험 추세

화면 요소입니다.

```text
24시간 X축.
위험 점수 라인.
위험 감지 건수 라인 또는 포인트.
툴팁.
```

기존 데이터 출처입니다.

```text
GET /api/stats/risk-history?minutes=1440
GET /api/stats/hourly?hours=24
```

사용 가능한 데이터입니다.

```text
RiskHistoryResponse.points[].timestamp
RiskHistoryResponse.points[].risk
StatsHourlyResponse.buckets[].hour
StatsHourlyResponse.buckets[].count
```

부족한 데이터입니다.

```text
빈 시간대 0값 채움은 backend가 해주지 않음.
그래프 툴팁용 대표 라벨은 프론트에서 만들어야 함.
위험 점수와 감지 건수의 동일 시간축 정렬은 프론트에서 처리해야 함.
```

초기 구현 방향입니다.

```text
stats feature에서 risk-history와 hourly를 각각 받아옴.
chart component에서 24시간 배열을 만들고 빈 시간대는 0으로 채움.
위험 점수는 0~1을 0~100으로 변환해 표시.
```

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 시간대별 위험 추세 집계 기준

시간대별 위험 추세는 30분 단위 bucket을 기준으로 집계한다.

그래프 X축의 큰 라벨은 기존처럼 간단하게 유지한다.

예시.

- 00:00
- 06:00
- 12:00
- 18:00
- 24:00

하지만 실제 데이터 포인트와 툴팁은 30분 단위로 표시한다.

예상 데이터 형태.

```ts
type RiskTrendPoint = {
  time: string;
  riskScoreAvg: number;
  detectionCount: number;
};
```


향후 API 확장 후보

```text
GET /api/stats/risk-history?minutes=1440&interval=30
GET /api/stats/detection-counts?hours=24&interval=30
```

<<<<<<< HEAD
=======
>>>>>>> 4624ba0 (feat: 프론트 신규 작업공간 구성)
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 7.5 최근 알림

화면 요소입니다.

```text
위험 단계.
카메라 또는 위치.
알림 설명.
발생 시간.
전체 알림 보기 버튼.
```

기존 데이터 출처입니다.

```text
GET /api/events?limit=30&offset=0
```

사용 가능한 데이터입니다.

```text
EventItem.id
EventItem.created_at
EventItem.track_ids
EventItem.risk
EventItem.level
EventItem.reason
EventItem.ttc_seconds
EventItem.episode_id
```

부족한 데이터입니다.

```text
이벤트가 발생한 카메라 ID.
층/구역명.
한국어 알림 문장.
실제 사고와 단순 위험 알림 구분값.
```

초기 구현 방향입니다.

```text
최근 알림은 /api/events를 사용.
카메라와 위치는 초기에는 더미 매핑 또는 기본 문구 사용.
reason은 프론트에서 한국어 문구로 변환.
실 사고 이력과는 분리해서 보여줌.
```

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 최근 알림과 실 사고 분리 규칙

최근 알림과 오늘 알림 수는 threshold 기반 위험 알림만 표시한다.

최근 알림에는 실제 충돌 사고 또는 실 사고 기록을 표시하지 않는다.

실제 사고는 `incidents` feature에서 별도로 관리한다.

- 최근 알림: 주의, 경고, 위험 threshold alert
- 오늘 알림 수: threshold alert 총합
- 실 사고 건수: 실제 사고 incident 총합
- 사고 이력 모달: 실제 사고 incident 목록

따라서 실제 사고가 발생해도 오늘 알림 수에 자동 포함하지 않는다.

### Threshold 알림 생성 규칙

위험 점수가 여러 threshold를 동시에 만족하더라도 알림은 최종 등급 하나만 생성한다.

예시.

```ts
if (risk >= dangerThreshold) {
  level = '위험';
} else if (risk >= warningThreshold) {
  level = '경고';
} else if (risk >= cautionThreshold) {
  level = '주의';
} else {
  level = '정상';
}
```

<<<<<<< HEAD
=======
>>>>>>> 4624ba0 (feat: 프론트 신규 작업공간 구성)
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 7.6 오늘 알림 수

화면 요소입니다.

```text
오늘 알림 총합.
위험/경고/주의 건수.
```

기존 데이터 출처입니다.

```text
GET /api/stats/summary
```

사용 가능한 데이터입니다.

```text
StatsSummaryResponse.today_total
StatsSummaryResponse.by_level.위험
StatsSummaryResponse.by_level.경고
StatsSummaryResponse.by_level.주의
```

부족한 데이터는 없습니다. 참고 화면 구현에 바로 사용할 수 있습니다.

### 7.7 실 사고 건수

사용자 결정입니다.

```text
실 사고 건수는 더미데이터 사용.
```

따라서 초기 구현에서는 backend API를 사용하지 않습니다.

추천 위치입니다.

```text
features/incidents/data/dummyIncidents.ts
features/incidents/hooks/useDummyIncidents.ts
features/incidents/components/AccidentCountCard.tsx
features/incidents/components/IncidentDetailModal.tsx
```

나중에 실제 API로 전환할 경우 추천 API입니다.

```text
GET /api/incidents
GET /api/incidents/{incident_id}
```

### 7.8 실시간 위험 점수

화면 요소입니다.

```text
실시간 위험 점수 게이지.
높음/보통/낮음 상태.
최고 위험 객체.
위험 객체 점수.
카메라/구역/시간.
```

기존 데이터 출처입니다.

```text
/ws/detect
GET /api/stats/summary
```

초기 기준은 WebSocket의 최신 DetectionFrame을 우선 사용합니다.

```text
latestFrame.alerts 중 risk 최대값을 실시간 위험 점수로 사용.
```

사용 가능한 데이터입니다.

```text
CollisionAlert.risk
CollisionAlert.track_ids
Track.track_id
Track.class_name
Track.risk
```

부족한 데이터입니다.

```text
최고 위험 객체의 운영상 ID, 예: 지게차 #7.
카메라 위치명.
정확한 이벤트 발생 시각 문자열.
위험 점수 92 같은 객체별 위험도와 전체 위험도 구분.
```

초기 구현 방향입니다.

```text
전체 위험 점수는 latestFrame.alerts의 max risk를 0~100으로 변환.
최고 위험 객체는 max alert의 track_ids 중 forklift track을 찾아 표시.
지게차 번호는 track_id 기반으로 임시 표시.
위치명은 selected camera의 name을 사용.
```

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 객체 라벨과 지게차 번호 정책

사람 라벨은 `사람`으로 표시한다.

지게차 라벨은 초기에는 `track_id`를 사용해 `지게차 #7`처럼 표시한다.

단, `track_id`는 추적 알고리즘이 부여하는 임시 추적 번호이므로 화면 밖으로 오래 사라지거나 탐지가 끊기면 바뀔 수 있다.

운영 수준에서 지게차 번호를 안정적으로 유지하려면 `forklift_asset_id` 또는 `forklift_code`가 별도로 필요하다.

프론트 라벨 표시 우선순위는 다음과 같다.

```text
1. `asset_id`가 있으면 `지게차 F-07`로 표시한다.
2. `asset_id`가 없으면 `지게차 #track_id`로 표시한다.
3. 사람은 항상 `사람`으로 표시한다.
```

### 실시간 위험 점수와 최고 위험 객체 기준

실시간 위험 점수는 현재 선택된 카메라의 최신 DetectionFrame을 기준으로 계산한다.

카메라가 바뀌면 실시간 위험 점수도 선택된 카메라 기준으로 다시 계산한다.

최고 위험 객체는 현재 프레임 기준이 아니라 오늘 발생한 상황 중 가장 위험했던 객체와 상황 정보를 보여준다.

초기 구현에서는 events 목록에서 risk가 가장 높은 항목을 골라 표시한다.

향후 API 확장 후보.

```text
GET /api/stats/top-risk-object?date=today
```

<<<<<<< HEAD
=======
>>>>>>> 4624ba0 (feat: 프론트 신규 작업공간 구성)
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
### 7.9 단계별 대응

사용자 결정입니다.

```text
실제 기능이 필요할 것 같아서 UI 기능만 구현.
```

초기 구현에서는 API를 호출하지 않습니다.

```text
1단계 긴급 방송.
2단계 지게차 속도 제한.
3단계 관리자 호출.
```

추천 구현 방식입니다.

```text
버튼/카드 UI만 구현.
클릭 시 '현재는 데모 기능입니다' 또는 modal 안내.
나중에 실제 연동 시 actions API 추가.
```

나중에 실제 API로 전환할 경우 추천 API입니다.

```text
POST /api/actions/broadcast-warning
POST /api/actions/limit-forklift-speed
POST /api/actions/call-manager
```

## 8. 부족한 데이터 전체 목록

현재 프로젝트 데이터만으로 참고 화면을 100% 실제 데이터 기반으로 구현하기에는 부족한 항목이 있습니다.

| 화면 요소 | 부족한 데이터 | 초기 처리 |
|---|---|---|
| 카메라 전체 12개 | backend는 현재 2개 고정 카메라 | 더미 카메라 목록 또는 backend 확장 |
| 카메라 상세 위치 | `1층 자재 창고 입구` 같은 상세명 부족 | 프론트 매핑 사용 |
| 영상 해상도 | DetectionFrame에 width/height 없음 | 상수 관리 |
| H.264 표시 | 스트림 코덱 정보 없음 | UI 고정 텍스트 |
| 위험 삼각형 영역 | polygon 좌표 없음 | 프론트 시각 효과로 계산 |
| 객체 한국어 라벨 | `person`, `forklift` 원문 | 프론트 라벨 매핑 |
| 지게차 운영 번호 | `지게차 #7` 같은 자산 ID 없음 | track_id 기반 임시 표시 |
| 이벤트 카메라 ID | EventItem에 camera_id 없음 | selectedCam 또는 더미 매핑 |
| 이벤트 위치명 | EventItem에 zone/location 없음 | 프론트 매핑 |
| 실 사고 건수 | 실제 사고 API 없음 | 사용자 결정대로 더미데이터 사용 |
| 단계별 대응 | 실제 제어 API 없음 | UI만 구현 |
| 로그인 운영자 | 인증/사용자 API 없음 | 더미 텍스트 사용 |

## 9. 구현 순서

필요 없는 기존 프론트 파일을 먼저 삭제하지 말고, 새 구조가 동작하는 것을 확인한 뒤 정리합니다.

```text
1. main 최신화 후 feat/frontend-renewal 브랜치 생성.
2. 새 src 구조 생성.
3. 기존 types/detection.ts를 monitoring feature로 이동.
4. 기존 types/api.ts를 stats, alerts, cameras 타입으로 분리.
5. shared/api/httpClient.ts 생성.
6. shared/hooks/usePollingQuery.ts 생성.
7. statsApi, eventsApi, camerasApi 생성.
8. detectionSocket, videoStream 생성.
9. DashboardPage 레이아웃 골격 생성.
10. CCTV 영상 표시 먼저 연결.
11. DetectionOverlay로 bbox와 라벨 표시.
12. 카메라 목록 연결.
13. 오늘 알림 수와 위험 점수 연결.
14. 최근 알림 연결.
15. 위험 추세 그래프 연결.
16. 실 사고 건수 더미데이터 연결.
17. 단계별 대응 UI 연결.
18. 기존 불필요 컴포넌트와 훅 정리.
19. `npm run build` 또는 `npm run typecheck` 실행.
20. 변경 내용과 검증 결과 정리.
```

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
## 구현 순서 수정안

```text
1. 작업 전 브랜치와 워크트리 상태를 확인한다.
2. 작업 계획, checklist, context-notes를 먼저 작성한다.
3. 기존 임시 프론트의 `useFetch`, `useStats`, `useEvents`, `useSystem`, `useDetectionStream`, `types/api.ts`, `types/detection.ts`를 확인한다.
4. 기존 API와 WebSocket 연결 흐름을 새 feature-based 구조에 맞게 매핑한다.
5. `shared/api/httpClient.ts`를 생성한다.
6. `shared/hooks/usePollingQuery.ts`를 생성한다.
7. `features/cameras`의 type, api, hook을 생성한다.
8. `features/stats`의 type, api, hook을 생성한다.
9. `features/alerts`의 type, api, hook을 생성한다.
10. `features/monitoring`의 type, stream, hook을 생성한다.
11. `npm run build` 또는 `npm run typecheck`로 데이터 레이어만 먼저 검증한다.
12. 이후 `DashboardPage` 메인 레이아웃을 구현한다.
13. 카메라 관리 팝업은 mock 기반 UI로 먼저 구현하고, 이후 카메라 CRUD API와 연결한다.
14. 실 사고 건수와 사고 이력 모달은 `incidents` feature에서 더미데이터로 먼저 구현한다.
15. 변경 내용과 검증 결과를 문서화한다.
```

<<<<<<< HEAD
=======
>>>>>>> 4624ba0 (feat: 프론트 신규 작업공간 구성)
=======
>>>>>>> 0372ae3 (docs: 프론트 데이터 계약과 설계 문서 정리)
## 10. 삭제 전략

기존 파일은 새 구조가 동작하기 전까지 삭제하지 않습니다.

우선 새 구조를 만들고 `DashboardPage`가 정상 표시되면 다음 파일들을 검토 후 삭제합니다.

```text
기존 App.tsx 내부 레이아웃.
기존 components 중 새 feature로 대체된 파일.
기존 hooks 중 api/streams/hooks로 분리 완료된 파일.
기존 types/api.ts가 기능별 타입으로 분리된 후 중복 타입.
```

단, `vite.config.ts`, `nginx.conf`, `package.json`, `Dockerfile`은 프론트 실행과 배포에 필요하므로 함부로 삭제하지 않습니다.

## 11. 비판적 리뷰 결과

초기 설계에서 주의해야 할 허점은 다음입니다.

```text
1. 참고 화면의 모든 숫자가 현재 API에서 바로 나오지는 않는다.
2. 실 사고 건수는 사용자 결정대로 더미데이터를 사용해야 한다.
3. 단계별 대응은 실제 제어 기능이 아니므로 API 없이 UI 데모로 구현해야 한다.
4. 현재 /api/cameras는 2개 고정값이라 참고 화면의 12개 카메라와 맞지 않는다.
5. DetectionFrame에는 video width/height, camera_id가 없어 다중 카메라와 bbox 정합성에 제한이 있다.
6. EventItem에는 camera_id, zone_name, location이 없어 최근 알림 문구를 완전히 실제 데이터로 만들기 어렵다.
7. 위험 삼각형 영역은 현재 backend/inference에서 polygon으로 제공하지 않으므로 프론트 시각 효과로 구현해야 한다.
8. 기존 파일 삭제는 새 구조 빌드 확인 후 진행해야 한다.
```

수정된 설계 방향은 다음입니다.

```text
새 프론트는 Feature-based 구조로 시작한다.
기존 hooks의 역할을 api, streams, hooks로 분리한다.
실제 API가 있는 영역과 더미데이터 영역을 명확히 구분한다.
부족한 backend 데이터는 프론트 더미 또는 매핑으로 임시 처리하고, 나중에 API 확장 후보로 기록한다.
```
