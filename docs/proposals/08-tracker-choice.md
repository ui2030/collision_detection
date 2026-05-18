# Proposal 08 — 추적기(Tracker) 선택: BoT-SORT

> 작성일: 2026-05-18
> 결정자: Seungbo (모델 학습 + 초기 추적 구현), Jun (서비스 통합)
> 상태: ✅ 적용 중 (`services/inference/tracker.py` + `botsort.yaml`)
> 향후 재평가 트리거: 가림(occlusion) 빈도 데이터 수집 후 / Phase 4 다중 카메라 단계

## 1. 결정

**BoT-SORT 를 추적기(MOT, Multi-Object Tracking)로 사용한다.**

- ultralytics 내장 — `model.track(tracker="botsort.yaml")` 한 줄로 작동
- 별도 라이브러리 / Re-ID 모델 의존성 없음
- 학습된 YOLO11n 가중치와 같은 인터페이스로 통합

> ⚠ 우리 학습문서 (`docs/learning/20-deepsort-deep-dive.md`) 는 **DeepSORT** 를
> 다룬다. 알고리즘은 다르지만 핵심 개념(Kalman / 매칭 / Re-ID 트레이드오프)은
> 공통이라 학습 자료로 유효. 향후 DeepSORT 전환 검토 시 그 문서가 직접 가이드.

## 2. 비교 대상

### SORT (2016, baseline)
- Kalman filter + IoU 매칭 + Hungarian
- 가장 단순, 빠름
- 단점: 가림 후 재등장 시 ID switch 자주 발생

### DeepSORT (2017, Re-ID 추가)
- SORT + Re-ID CNN 임베딩 (Cosine Distance)
- 가림에 강함 (외형 기억)
- 단점: 별도 라이브러리 (`deep-sort-realtime`), Re-ID 모델 가중치 필요
- 우리 학습문서 [docs/learning/20-deepsort-deep-dive.md](../learning/20-deepsort-deep-dive.md) 가 다루는 알고리즘

### ByteTrack (2022, 약한 검출 활용)
- 낮은 conf 검출까지 활용해 가림 구간 추적 유지
- IoU 만으로 매칭 (Re-ID 없음)
- 빠르고 정확도 우수

### BoT-SORT (2022, ByteTrack + CMC + Re-ID 옵션)
- ByteTrack 위에:
  - **CMC** (Camera Motion Compensation) — 움직이는 카메라 보정
  - **Re-ID 임베딩** (옵션) — 가림 처리
- ultralytics 내장 (`model.track`)

## 3. Seungbo 가 BoT-SORT 를 선택한 이유 (추정 + 본인 확인 필요)

1. **개발 속도** — ultralytics 한 줄로 동작. 학습-추적 인터페이스 통일.
2. **고정 카메라** — CCTV 이므로 CMC 보너스 불필요 (사용 안 됨)
3. **단순 모드 사용** — `botsort.yaml` 의 `with_reid: False` + `gmc_method: none`
4. 결과: **사실상 ByteTrack 비슷한 동작** (BoT-SORT 의 부가 기능 비활성)

## 4. 우리가 그대로 가는 이유

| 이유 | 설명 |
|---|---|
| 호환성 | Seungbo 의 학습 모델 + 검증된 튜닝값 그대로 재사용 |
| 의존성 단순 | ultralytics 만 사용. `deep-sort-realtime` / Re-ID 모델 가중치 추가 불필요 |
| 적절한 성능 | 고정 CCTV + 화이트리스트 패턴 결합 → 가림 어느 정도 대응 |
| 변경 비용 vs 이득 | DeepSORT 도입은 큰 작업. 현재 ID switch 빈도 데이터 없어 정당화 어려움 |

## 5. 화이트리스트 패턴 (Seungbo 의 추가 안전장치)

추적기 선택과 별개로, `tracker.py` 는 다음 패턴을 적용:

- 신규 검출은 conf ≥ STRICT_CONF (0.6) 통과해야 화이트리스트 등록
- 등록 후엔 같은 ID 의 약한 검출(P) / Lost 트랙(L) 도 신뢰
- 화이트리스트에 없는 저신뢰 신규 검출은 즉시 차단 (오탐 방지)

이 패턴이 BoT-SORT 의 약점(약한 검출 흡수 시 오탐 가능성)을 보완한다.

## 6. 언제 DeepSORT (또는 BoT-SORT with_reid=True) 로 바꿀까

다음 신호가 보이면 재평가:

- ID switch 빈도가 사용자 신뢰도에 영향 (예: 같은 forklift 가 다른 ID 로 자주 잡힘)
- 비슷한 forklift 여러 대 교차할 때 ID 헷갈림
- 가림 구간(다른 forklift / 기둥 뒤) 빈도가 영상의 5% 이상

평가 방법:
1. **가벼운 A/B**: `botsort.yaml` 의 `with_reid: True` 토글 → 동일 영상에 ID switch 횟수 비교
2. **본격 비교**: 동일 영상에 BoT-SORT vs DeepSORT 돌려 정량 비교
3. 데이터 보고 결정

변경 비용 추정:

| 변경 | 비용 |
|---|---|
| `botsort.yaml with_reid: True` 토글 | 거의 무비용 (Re-ID 모델 자동 다운로드) |
| BoT-SORT → DeepSORT 전환 | 1~2 주 (라이브러리 도입 + Re-ID 가중치 선정/학습 + 검증) |

## 7. 향후 작업 (이 결정과 별개)

- **YOLO 모델 버전 선택 (yolo11n 사용 중)** — 별도 proposal/ADR 작성 예정
- **클래스 라벨 확장** — 현재 forklift / person. 향후 안전모/안전조끼 등 추가 시 모델 재학습 필요
- **카메라 calibration** — px/frame → m/s 변환. TTC 정확도 향상

## 8. 관련 파일

- [services/inference/tracker.py](../../services/inference/tracker.py) — 추적기 구현 (Seungbo 코드 이식)
- [services/inference/botsort.yaml](../../services/inference/botsort.yaml) — BoT-SORT 튜닝값
- [docs/learning/20-deepsort-deep-dive.md](../learning/20-deepsort-deep-dive.md) — DeepSORT 학습 자료 (비교 참고)
- [docs/proposals/07-deepsort-ttc-design.md](07-deepsort-ttc-design.md) — Phase 3 전체 설계 (이 결정의 상위 맥락)
- [notebooks/seungbo/src/collision_detection/main_test.py](../../notebooks/seungbo/src/collision_detection/main_test.py) — 원본 추적 스크립트
