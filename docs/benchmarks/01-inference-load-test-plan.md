# 01 — inference 부하 / 검출 latency 측정 계획

> 작성: 2026-05-24
> 대상 환경: 시연용 1대 (Windows + Docker Desktop) 와 Mac 4코어 비교
> 측정 우선순위: **CPU 절감보다 "real.mp4 의 지게차가 충돌 전에 빨리 잡히는지"**

---

## 1. 왜 측정하나

inference 의 부하 튜닝 노브 (`VID_STRIDE`, `PUSH_EVERY_N_FRAMES`, `STREAM_POLL_HZ`) 는 그동안 Mac 4코어 환경에서 "끊김 없이 돌릴 정도" 로 보수적으로 잡혀왔다. 다음 두 의문이 남아 있었다.

1. **더 무거운 조합 (정확도 우선) 이 어디까지 시연 환경에서 견디는가?**
   - Mac 에서는 `VID_STRIDE=1` + `PUSH_EVERY_N_FRAMES=2` 가 사실상 불가 (CPU 한계). 그러나 좀 더 성능 좋은 PC 에선 가능할 수 있다.
2. **가벼운 조합에서 검출 품질 (지게차 첫 디텍팅 시점) 이 얼마나 떨어지는가?**
   - real.mp4 시연 중 "지게차가 사람과 거의 겹친 시점에서야 잡혀 risk=100 이 즉시 뜨는" 현상이 보였다. 가벼운 조합이 이 문제를 악화시키는지, 무거운 조합이 해결하는지 정량 비교 필요.

이 문서는 한 환경에서 5 단계 시나리오를 단계적으로 돌리고 결과를 기록하는 절차다. 결과는 다음 결정에 쓰인다.

- 시연 기본값으로 어느 시나리오 조합을 채택할지
- GPU 인스턴스 도입 우선순위 (현재 환경에서 어떤 시나리오까지 가능한지의 한계 확인)
- `tracker.py` / `inference_cameras.yaml` 의 default 값 조정 여부

---

## 2. 측정 KPI

각 시나리오마다 다음 4 가지를 기록한다.

| 항목 | 기록 방법 |
|---|---|
| 첫 디텍팅 시점 | real.mp4 의 지게차가 화면에 들어와서 첫 박스가 뜨기까지의 시간 (체감 초 또는 frame). 시각적 추정 OK. |
| 충돌 전 알림 여부 | 지게차와 사람이 겹치기 *전에* 우상단 "충돌 위험 감지" 알림이 떴나? Y / N. 충돌 직후거나 동시면 N. |
| inference CPU% | `docker stats --no-stream` 의 inference 컨테이너 값. 30초 안정화 후 측정. |
| 화면 부드러움 | 부드러움 / 가끔 끊김 / 자주 끊김 / 멈춤. |

체크: 시나리오 진행 도중 영상이 안 흐르거나 박스가 안 뜨면 그 시점부터 측정 무의미. 형 환경 셋업 문제 의심.

---

## 3. 사전 조건

다음 셋이 모두 성립해야 시나리오가 의미 있다.

### 3.1 영상 파일 존재

```powershell
ls data/video/
```

`test.mp4`, `real.mp4` 두 파일이 있어야 함. `*.mp4` 가 `.gitignore` 라서 git clone 만으로는 안 들어옴. 별도로 받아둬야 한다.

### 3.2 `.env` 가 `.env.example` 과 동기화

```powershell
Copy-Item .env.example .env -Force
```

기존 `.env` 의 본인 환경 고유 값이 있으면 백업 후 머지.

### 3.3 `VID_STRIDE` env 화 코드가 main 에 존재

`services/inference/tracker.py` 의 `VID_STRIDE` 가 `os.getenv("VID_STRIDE", "1")` 형태여야 시나리오의 `$env:VID_STRIDE` 가 컨테이너 안에서 작동.

main 의 해당 줄을 확인:

```powershell
Select-String -Path services\inference\tracker.py -Pattern "VID_STRIDE\s*="
```

`VID_STRIDE = int(os.getenv(...))` 형태면 OK. 그냥 `VID_STRIDE = 1` 면 main 에 env 화 PR 이 아직 안 머지된 것이라 시나리오 2~5 의 `VID_STRIDE` 변동이 작동 안 한다 (기본값 1 로 떨어짐).

---

## 4. 사전 준비 (한 번만 실행)

```powershell
# 1) 저장소 진입
cd C:\Users\dhdbs\Desktop\AI_project\collision_detection

# 2) main 최신화 (위 3.3 확인 후)
git checkout main
git pull origin main

# 3) yaml 백업
Copy-Item services\inference\inference_cameras.yaml services\inference\inference_cameras.original.yaml -Force

# 4) cam source 를 mp4 로 + cam-02 conf 0.72 -> 0.3 (검출 임계값 낮춤)
#    RTSP 패킷 손실 변수 제거 + cam-02 의 보수적 conf 완화
(Get-Content services\inference\inference_cameras.yaml) `
  -replace 'rtsp://mock-camera:8554/test-cam$', '/video/test.mp4' `
  -replace 'rtsp://mock-camera:8554/test-cam2$', '/video/real.mp4' `
  -replace 'conf: 0.72', 'conf: 0.3' `
  | Set-Content services\inference\inference_cameras.yaml

# 5) 변경 확인
Get-Content services\inference\inference_cameras.yaml | Select-String -Pattern "source|conf"
```

확인 출력 예시 (이렇게 나와야 정상):

```
source: /video/test.mp4
conf: 0.3
source: /video/real.mp4
conf: 0.3
```

---

## 5. 시나리오 매트릭스

| # | VID_STRIDE | PUSH_EVERY_N_FRAMES | STREAM_POLL_HZ | YOLO 호출 | WS 메시지 | MJPEG | 부담 |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 2 | 30 | 30 Hz | 15 Hz | 30 Hz | 최대 |
| 2 | 2 | 2 | 30 | 15 Hz | 15 Hz | 30 Hz | -25% |
| 3 | 2 | 4 | 30 | 15 Hz | 7.5 Hz | 30 Hz | -40% |
| 4 | 2 | 4 | 15 | 15 Hz | 7.5 Hz | 15 Hz | -50% |
| 5 | 4 | 6 | 15 | 7.5 Hz | 5 Hz | 15 Hz | 극단 |

위에서 아래로 점점 가벼움. 1 이 형 PC 에서 견디면 시연 default 후보. 못 견디면 (CPU 400% 막힘 또는 화면 멈춤) 다음 시나리오로 내려간다.

---

## 6. 시나리오별 명령

각 시나리오는 같은 패턴이다.

### 6.1 시나리오 1 — 최대 정확도

```powershell
docker compose down
$env:VID_STRIDE=1; $env:PUSH_EVERY_N_FRAMES=2; $env:STREAM_POLL_HZ=30
docker compose up -d
Start-Sleep 30
docker compose exec inference env | Select-String -Pattern "VID_STRIDE|PUSH_EVERY|STREAM_POLL"
docker stats --no-stream
```

브라우저 http://localhost:5173 → cam-02 클릭 → 2분 정도 영상 관찰 → KPI 4개 기록.

### 6.2 시나리오 2 — VID_STRIDE=2 (YOLO -50%)

```powershell
docker compose down
$env:VID_STRIDE=2; $env:PUSH_EVERY_N_FRAMES=2; $env:STREAM_POLL_HZ=30
docker compose up -d
Start-Sleep 30
docker compose exec inference env | Select-String -Pattern "VID_STRIDE|PUSH_EVERY|STREAM_POLL"
docker stats --no-stream
```

### 6.3 시나리오 3 — VID_STRIDE=2 + PUSH_EVERY=4

```powershell
docker compose down
$env:VID_STRIDE=2; $env:PUSH_EVERY_N_FRAMES=4; $env:STREAM_POLL_HZ=30
docker compose up -d
Start-Sleep 30
docker compose exec inference env | Select-String -Pattern "VID_STRIDE|PUSH_EVERY|STREAM_POLL"
docker stats --no-stream
```

### 6.4 시나리오 4 — + STREAM_POLL_HZ=15

```powershell
docker compose down
$env:VID_STRIDE=2; $env:PUSH_EVERY_N_FRAMES=4; $env:STREAM_POLL_HZ=15
docker compose up -d
Start-Sleep 30
docker compose exec inference env | Select-String -Pattern "VID_STRIDE|PUSH_EVERY|STREAM_POLL"
docker stats --no-stream
```

### 6.5 시나리오 5 — 극단 절감

```powershell
docker compose down
$env:VID_STRIDE=4; $env:PUSH_EVERY_N_FRAMES=6; $env:STREAM_POLL_HZ=15
docker compose up -d
Start-Sleep 30
docker compose exec inference env | Select-String -Pattern "VID_STRIDE|PUSH_EVERY|STREAM_POLL"
docker stats --no-stream
```

---

## 7. 결과 기록 양식

각 시나리오 끝마다 아래 블록 채워서 따로 모은다 (markdown 또는 메모장 OK).

```
시나리오 N: VID_STRIDE=__, PUSH_EVERY=__, POLL_HZ=__
  - 첫 디텍팅: 지게차 등장 후 약 __ 초. 충돌 전 잡힘? Y / N
  - 충돌 전 알림: risk 60+ 가 충돌 전에 떴나? Y / N
  - CPU%: __ % (docker stats 의 inference)
  - 화면: 부드러움 / 가끔 끊김 / 자주 끊김 / 멈춤
  - 메모: (특이사항)
```

---

## 8. 결과 해석 가이드

### 8.1 시나리오 간 비교가 무엇을 말하는가

| 비교 | 결론 |
|---|---|
| 1 vs 2 | YOLO 호출을 절반으로 줄여도 첫 디텍팅이 비슷하면 `VID_STRIDE=2` 도 안전한 default. 정확도가 크게 떨어지면 1 유지 + 다른 노브로 절감. |
| 2 vs 3 | WS 메시지 빈도 절감이 충돌 전 알림 latency 에 영향을 주는지 확인. 영향 없으면 `PUSH_EVERY=4` 가 자유롭게 채택 가능. |
| 3 vs 4 | MJPEG 송출 절반이 화면 부드러움에 큰 영향이면 4 는 불채택. 화면 영향 작으면 4 가 CPU 친화 default. |
| 4 vs 5 | 극단 절감 시 검출 품질 무너지는지. 무너지면 5 는 시연 불가 — 시연 default 는 4 까지. |
| 1 이 못 돌아가면 | 형 PC 한계. GPU 인스턴스 도입 정당화. |

### 8.2 후속 결정

- 시나리오 1~2 중 어느 것까지 가능했는지 → 시연 default 권장값을 `.env.example` 에 반영 (별도 PR).
- 시나리오 5 까지 동작하면 → Mac 4코어 시연도 안정 가능 → GPU 도입 우선순위 ↓.
- cam-02 conf 0.3 vs 0.72 차이 (사전 준비에서 0.3 으로 낮춤) → 후속 시나리오에서 conf 비교만 별도로 측정 가능.

---

## 9. 사후 정리 (5개 끝나면)

```powershell
Copy-Item services\inference\inference_cameras.original.yaml services\inference\inference_cameras.yaml -Force
Remove-Item Env:VID_STRIDE -ErrorAction SilentlyContinue
Remove-Item Env:PUSH_EVERY_N_FRAMES -ErrorAction SilentlyContinue
Remove-Item Env:STREAM_POLL_HZ -ErrorAction SilentlyContinue
docker compose down
```

원본 yaml 복구 + env 변수 정리. `inference_cameras.original.yaml` 은 그대로 두면 다음 측정 때 다시 참조 가능.

---

## 10. 알려진 한계 / 측정 외 변수

이 측정에서 의도적으로 제외한 변수들. 결과 해석 시 염두에 둘 것.

- **카메라 source mode (RTSP vs mp4)**: 사전 준비에서 mp4 로 고정. RTSP 의 패킷 손실 변수를 제거해 검출 정확도에 영향 주는 노브에만 집중. RTSP 모드 측정은 별도 회차로.
- **cam-02 conf threshold**: 사전 준비에서 0.3 으로 고정. 0.72 (기본) 일 때의 검출 latency 영향은 별도 회차로.
- **카메라 동시 추론 (active_cam 없이 둘 다 추론)**: 본 측정은 cam-02 단일. 양쪽 동시는 별도 회차로.
- **YOLO 모델 변경 (cam-02 의 yolo11n.pt → forklift_v1.pt)**: 모델 자체 변경은 검출 품질의 더 큰 변수. 별도 작업으로.
- **GPU 환경**: 본 측정은 CPU 환경 한정. GPU 측정은 인스턴스 확보 후 본 매트릭스 + 추가 노브 (모델 크기, 배치) 로 확장.

---

## 11. 관련 파일

- `services/inference/tracker.py` — VID_STRIDE 적용 지점
- `services/inference/server.py` — PUSH_EVERY_N_FRAMES / STREAM_POLL_HZ 적용 지점
- `services/inference/inference_cameras.yaml` — 카메라별 source / 모델 / conf
- `docker-compose.yml` — env passthrough 정의
- `.env.example` — env 카탈로그
- `docs/learning/31-inference-performance-tuning.md` — 기존 Mac CPU 측정 노트 (이번 측정의 출발점)
- `docs/proposals/10-blind-spot-warning-roadmap.md` — 미션 정렬 (검출 품질이 능력 1 의 직접 지표)
