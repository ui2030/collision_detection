# 학습 로그 — 충돌 검출 시스템 단계별 실험

> 발표 슬라이드의 핵심 내용을 **직접 코드로 실험하면서** 이해 높이기.
> 각 단계마다: 목표 → 핵심 개념 → 코드 → 결과 → 알게 된 것.

---

## 전체 흐름 (6 단계)

| Step | 주제 | 실험 | 상태 |
|---|---|---|---|
| 1 | **검출** | YOLO11n + COCO 매핑 vs 자체 학습(`best.pt`) 결과 비교 | ⏳ 진행 중 |
| 2 | **추적** | DeepSORT / ByteTrack / BoT-SORT 같은 영상에 돌려서 비교 | — |
| 3 | **파라미터 튜닝** | `match_thresh` · `conf` · `track_buffer` 등 하나씩 바꾸며 결과 영상 저장 | — |
| 4 | **외삽** | CV(직선) → CTRV(곡선) | — |
| 5 | **위험 판정** | 단순 거리 / TTC / CPA / Zone 각각 구현 비교 | — |
| 6 | **간결화** | 중복 제거, 함수 분리, 더 짧은 코드 | — |

---

## Step 1 — 검출 결과 확인 (best.pt 픽스)

### 핵심 개념

- **자체 학습 `best.pt`** — Roboflow 데이터 + Unity 영상으로 학습한 우리 운영 모델 (forklift, person 등)
- 이번 Step 은 **이 모델 하나만 사용** — COCO 매핑 비교는 발표 슬라이드 6 에 이미 정리됨
- 목적: **best.pt 가 우리 영상에서 실제 어떻게 검출하는지** 본인 눈으로 확인

### 목표

- 영상 한 편을 best.pt 로 추론
- 결과 영상 저장해서 박스 그려진 거 직접 보기
- 클래스별 검출 카운트 + conf 분포 통계로 "얼마나 잘 잡는가" 파악
- → 다음 Step (추적) 의 입력이 어떻게 들어올지 감 잡기

### 실험 계획

`step01_detect.py` 작성:
- 입력: `data/raw/main3.mp4`
- 모델: `notebooks/seungbo/src/collision_detection/runs/detect/forklift_custom_v1/weights/best.pt`
- 추론 후 영상 저장 (`step01_output.mp4`) + 콘솔 통계
- conf 0.3 임계로 시작 (낮게 두고 다 보자)

### 결과
_채워 넣을 자리 — 코드 실행 후_

### 알게 된 것
_채워 넣을 자리 — 영상 본 뒤_

### 다음
_채워 넣을 자리 — Step 2 로 갈지, Step 1 더 실험할지_

---

## Step 2~6
_Step 1 완료 후 작성_
