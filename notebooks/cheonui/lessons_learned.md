# 모델/추적 파이프라인 리뷰 및 재발 방지 노트

코드를 수정하기 전에 이 문서를 먼저 읽는다. 새 이슈를 발견하면 이 문서에 추가한다.

---

## 1. 검출(Detection)층의 함정

### 1.1. CCTV 저조도/저대비 입력을 그대로 YOLO에 넣지 말 것
- **증상**: keremberke yolov8s-forklift-detection이 LiveLeak CCTV에서 forklift FP 다수, 사람 검출은 sparse.
- **원인**: 모델은 잘 조명된 RGB 학습 분포를 봄. 어두운 창고 CCTV는 contrast 낮음 → confidence 분포가 압축돼 FN/FP 모두 증가.
- **재발 방지**: `cv2.createCLAHE`로 LAB의 L 채널만 히스토그램 평탄화 → BGR 복원 후 모델에 전달. 어떤 영상이든 1줄 비용으로 +5~10% mAP 효과. `--no-clahe`로 끌 수 있게.

### 1.2. 단일 conf 임계값으로 두 모델 같이 다루지 말 것
- **증상**: `--conf 0.20` 하나로 person과 forklift 같이 적용 → forklift FP 폭증.
- **원인**: COCO YOLO11(person)은 precision이 높아 0.20에서도 깨끗. keremberke는 노이즈 많아 0.20에서 랙/팰릿 다수가 통과.
- **재발 방지**: `--person-conf` / `--forklift-conf` 분리. 기본값 0.25 / 0.35.

### 1.4. imgsz는 모델 학습 해상도에 맞춰라 — 무조건 키우면 망함
- **검증**: Forklift Accident_Blind Corner.mp4 frame 60에 대한 keremberke 검출 수
  - imgsz=**640** (학습 해상도): person=2, forklift=2 ✅
  - imgsz=1280: person=0, forklift=5 ❌ (person 다 놓침)
  - imgsz=1920: person=1-2, forklift=4-5 (개선 미미)
- **원인**: Roboflow Universe 모델 다수가 **640으로 학습**됨. 1280으로 inference하면 letterbox 비율이 학습 분포와 어긋나 작은 객체에서 confidence drop. 큰 객체엔 도움이지만, person 같은 *학습 시 작게 본 클래스*는 오히려 죽음.
- **재발 방지**: 새 모델 도입할 때 README에서 학습 imgsz 확인. 명시 없으면 **640으로 default**, 1280은 *영상 객체가 매우 작다*는 명확한 근거 있을 때만.

### 1.4.1. Privacy mask(검은 원) 가림은 forklift 검출까지 망가뜨린다
- **증상**: LiveLeak 류 영상은 작업자 얼굴에 검은 동그라미로 익명화 처리. 그 원이 forklift 운전석/머리 부분과 겹치면 keremberke의 forklift 신뢰도/박스 정확도가 함께 떨어짐.
- **원인**: 모델은 "운전자가 보이는 forklift" 분포로 학습됨. 검은 원은 학습 분포 밖 텍스처라 feature map 단절 → 부분 score 손실.
- **수정**: `--inpaint-privacy` 플래그를 켜면 BGR→gray로 매우 어두운 원형 connected component를 찾고 (area window + circularity ≥ 0.55), 살짝 dilate 후 `cv2.inpaint(... INPAINT_TELEA)`로 주변 텍스처 채움. 그 결과를 YOLO에 전달.
- **정량 효과** (Blind Corner mp4, default conf): track-frame 612→942 (+54%), confirmed alarm 45→64 (+42%), frame 150 forklift 검출 3대→4대.
- **재발 방지**: 새 영상 들어오면 첫 검출 결과를 검은 원 이미지와 함께 보고, 가림이 보이면 `--inpaint-privacy`를 권장. 기본값은 OFF (다른 영상에서 무관한 검은 영역까지 inpaint하면 손해).

### 1.5. COCO 일반 모델은 occluded person을 못 잡는다
- **증상**: yolo11x (COCO)이 LiveLeak 영상의 privacy-mask(검은 동그라미로 얼굴 가린) 작업자를 0건 검출.
- **원인**: COCO 학습 데이터는 *얼굴 보이는 정면 인물 위주*. 머리 가려진 사람은 distribution out.
- **재발 방지**: privacy/occlusion 영상이 들어오면 COCO 의존하지 말고 forklift+person 통합 모델(keremberke 류)이나 머리/얼굴 무관한 motion-based detector 활용.

### 1.6. COCO truck→forklift 대체는 forklift 클래스가 *어느 모델에도* 없을 때만
- **버그**: 기존 조건 `not combined`는 "model_p가 person/forklift 중 하나라도 있으면 disable" 이라 COCO 단독(`combined=True`) 일 때 truck 대체가 안 됨 → forklift 검출 0건.
- **수정**: 두 모델 중 어느 쪽도 "forklift" 클래스를 자체 보유하지 않을 때만 fallback ON. 각 모델의 `names`를 직접 확인하는 `p_has_forklift / f_has_forklift / use_truck_fallback` 플래그로 명시화.
- **재발 방지**: "combined" 같은 모호한 플래그로 분기하지 말 것 — 의도한 클래스가 *실제로 어디서 나오는지* 직접 확인.

### 1.5. 검출 후 모양 필터를 트래킹 단계에서도 한 번 더
- **증상**: 검출 시점에는 모양 OK였는데 Deep SORT가 Kalman 외삽으로 만든 가짜 bbox는 종횡비 검사를 건너뜀.
- **재발 방지**: `is_likely_forklift_box`를 트래킹 결과(`to_ltrb`)에도 다시 적용. 이미 `bad_fks` 루프에 들어있음.

---

## 2. 추적(Tracking)층의 함정

### 2.1. Deep SORT 기본 파라미터를 그대로 쓰지 말 것
| 파라미터 | 위험 | 권장 |
|---|---|---|
| `max_age=30` (3초@10fps) | 짧게 보이고 사라진 FP가 3초간 좀비처럼 따라옴 | **10** (1초) |
| `n_init=2` | 2프레임 깜빡임도 confirm → flicker FP 살아남음 | **3 (person) / 4 (forklift)** |
| `max_cosine_distance=0.4` | 외형 비슷한 다른 객체 묶일 위험 | **0.25** |

### 2.2. 클래스 분리 트래커 — 잘하고 있음 유지
- person 트래커, forklift 트래커 각각 두는 구조는 **반드시 유지**. ID 충돌 방지.
- 단, Deep SORT의 appearance embedder(MobileNet)는 forklift 차체에 그닥 분별력이 없음 → 미래에는 forklift만 OC-SORT/SORT(motion-only)로 갈아치우는 옵션도 고려할 것. *지금은 사용자가 Deep SORT 고정 요청이라 유지.*

### 2.3. `to_ltrb()`의 bbox는 더러움
- **증상**: 가끔 `x2 < x1` 같은 inverted bbox 나옴 → PIL `ValueError: x1 must be greater than or equal to x0`.
- **재발 방지**: `sanitize()` 함수로 swap+clamp+min-size 검사. 이미 적용됨. 새 시각화 추가할 때마다 sanitize 후 좌표만 사용할 것.

---

## 3. 속도/궤적 추정층의 함정

### 3.1. 속도를 deque의 [0] vs [-1]로 계산하면 stale or spiky해짐
- **증상**: 라벨에 `52.5 km/h` 같은 비현실적 값. 또는 라벨이 너무 느려 실제 회전을 못 따라감.
- **원인**: `track_pix_history` maxlen=40 → 가득 찼을 때 [0]은 4초 전 위치. 4초 평균 속도라 최근 변화 안 보임. ID switch 직후엔 [0]이 옛 위치라 spike.
- **재발 방지**: **고정 슬라이딩 윈도우**로 최근 N프레임만 사용. N=5 (0.5초). 너무 짧으면 노이즈, 너무 길면 stale.

### 3.2. EWMA가 더 견고
- 가능하면 EWMA(α=0.4) 적용 — 노이즈는 줄이면서 latency도 짧음.

### 3.3. Pseudo-BEV scale `(h - y) / h` 의 한계
- 미터 단위 의미 없음, 비례 관계만 유지. 실제 km/h는 호모그래피 캘리브레이션 없으면 추정치일 뿐.
- **재발 방지**: 화면에 km/h 표시할 때는 *추정* 명시. 또는 단위 떼고 *상대 스피드 인덱스*로 바꾸는 것도 방법. 진짜 단위 필요하면 호모그래피 추가 (별도 작업).

---

## 4. 알람 로직의 함정

### 4.1. 정적 트랙 필터의 cold-start 0.4초
- 새 트랙은 0.4초간 정적 판정 보류 → 짧은 false positive flicker가 그 사이 알람 트리거할 수 있음.
- **재발 방지**: 알람 컨펌도 *N-of-M 룰*: 최근 10프레임 중 5프레임 이상 alarm일 때만 confirm. (TODO)

### 4.2. risk_score가 distance만 보고 있음
- TTC가 매우 작은데 distance도 작은 경우만 잘 잡음. TTC 기여를 합쳐야 함.
- 권장식: `score = max(distance_term, ttc_term)` 
  - `distance_term = (1 - d_min/r) * 100`
  - `ttc_term = (1 - ttc/3) * 100`
- **재발 방지**: 다음 라운드에 적용.

---

## 5. 출력/I/O층의 함정

### 5.1. cv2.VideoWriter `mp4v` fourcc 출력은 Windows 미디어 플레이어에서 안 열림
- **증상**: `0x80004005 — 지원되지 않는 인코딩 설정`.
- **재발 방지**: 출력 후 `ffmpeg -c:v libx264 -profile:v high -pix_fmt yuv420p -movflags +faststart`로 재인코딩하거나, 처음부터 `cv2.VideoWriter_fourcc(*"avc1")`를 쓸 것 (시스템에 H.264 인코더 설치돼 있으면).

### 5.2. PIL은 한글 지원 OK, cv2.putText는 NO
- cv2.putText에 한글 넣으면 깨짐. Korean text는 PIL + `malgun.ttf`만 사용.

---

## 6. 튜닝 실험 결과 (forklift_youtube.mp4 360p 기준)

같은 영상에서 파라미터 바꿔가며 측정한 **알람-frame 수**.
| 라벨 | CLAHE | n_init (P/F) | max_age | cos_dist | conf (P/F) | area_frac | alarms | 비고 |
|---|---|---|---|---|---|---|---|---|
| test7 | OFF | 2/2 | 30 | 0.40 | 0.20/0.20 | 0.45 | **62** | 분리 모델 첫 시도, 기준선 |
| test8 | ON | 3/4 | 10 | 0.25 | 0.25/0.35 | 0.45 | 0 | 너무 보수적 → 검출 자체가 안 됨 |
| test9 | ON | 3/4 | 10 | 0.25 | 0.20/0.20 | 0.45 | 10 | conf 낮춰도 부족 |
| test10 | ON | 2/2 | 30 | 0.40 | 0.20/0.20 | 0.45 | 35 | **CLAHE 단독 영향 → 알람↓** |
| test11 | OFF | 2/2 | 30 | 0.40 | 0.20/0.20 | 0.45 | 51 | 윈도우 속도만 추가 (test7-과 -11 차이) |
| test12 | OFF | 2/3 | 20 | 0.30 | 0.20/0.20 | 0.45 | 13 | 모더레이트도 너무 빡빡 |
| test13 | OFF | 2/2 | 30 | 0.40 | 0.20/0.20 | 0.45 | 51 | windowed_velocity 적용한 test7 |

### 6.1. 결론적으로 이 영상에서 best는 test7급 + windowed velocity
- **CLAHE는 keremberke에 해롭다** (test7 62 → test10 35). 학습 분포 밖 변환 → 검출↓.
- **Deep SORT 강화는 false negative 폭증**. 이 영상에선 max_age=30 / n_init=2 / cos=0.4 가 최선.
- **windowed_velocity**는 분명히 좋음 (속도 라벨이 더 정확, 알람 수 영향 미미).
- 이 모든 튜닝으로도 keremberke의 본질적 FP는 잡히지 않음 → fine-tune이 정공법.

### 6.2. 같은 실험을 또 하지 말 것
- conf > 0.25 / n_init > 2 / max_age < 20 / cos < 0.3 조합은 이 영상에서 검출이 사실상 죽음. 재시도 금지.
- 다른 *고품질 영상*에서는 다를 수 있으니 영상 바뀔 때만 재튜닝.

## 7. 작업 범위 (잊지 말 것)

- **AI 모델링만** 담당. UI는 다른 사람 몫. 영상 안에 그리는 오버레이는 **검증·디버그용 최소한**만 (사용자가 명시적으로 요청 시에만 시각 다듬기).
- 산출물 우선순위는 **CSV/JSON** (track_id, world_xy, velocity, ttc, risk_score) — UI 측이 받아쓸 데이터.

---

## 8. 2026-04-30 코드 리뷰 후 재발 방지 규칙

### 8.1. `realvideo_pipeline.py`를 고칠 때 먼저 확인할 것
- 이 문서를 먼저 읽고, `python -m py_compile realvideo_pipeline.py`를 수정 전후로 실행한다.
- 기본 테스트 영상은 `data/realvideo/Forklift Accident_ The Blind Corner.mp4`, `data/realvideo/forklift_youtube.mp4` 두 개다.
- 빠른 회귀 검사는 각 영상 `--max-seconds 3` 이상으로 돌려서 비디오/CSV가 실제 생성되는지 확인한다.

### 8.2. 기본 `imgsz`를 1280으로 되돌리지 말 것
- 실험상 Roboflow/YOLO 계열 forklift-person 테스트에서 1280은 person 검출을 죽였다.
- `realvideo_pipeline.py` 기본값은 **640**이어야 한다. 큰 객체 위주 새 영상에서만 명시적으로 `--imgsz 1280`을 준다.
- 이 프로젝트 기본 모델은 `weights/best.pt` 통합 모델이다. `yolo11n.pt` 단독 기본값으로 되돌리면 forklift를 COCO `truck` fallback으로만 보게 된다.

### 8.3. 알람은 원시 후보와 확정 알람을 분리한다
- 한 프레임만 위험해 보이는 후보는 `raw_alarm`이다.
- 사용자에게 표시하고 CSV에 남기는 값은 기본 **5-of-10 프레임** 확인을 통과한 `confirmed_alarm`이다.
- 이 확인 규칙을 제거하면 Deep SORT 재획득/박스 튐 때문에 같은 false alarm이 반복된다.

### 8.3.1. 통합 모델에서도 클래스별 confidence를 유지한다
- `weights/best.pt`처럼 forklift/person이 한 모델에 같이 있을 때도 `person_conf`와 `forklift_conf`를 따로 적용해야 한다.
- YOLO 호출은 `min(person_conf, forklift_conf)`로 낮게 열고, 박스별 class를 확인한 뒤 클래스별 threshold로 다시 거른다.
- combined 경로에서 `person_conf` 하나만 쓰면 person을 살리려다가 forklift FP가 늘거나, forklift를 맞추려다가 person이 사라진다.

### 8.4. `risk_score`는 거리와 TTC를 같이 본다
- 거리만 보면 3초 이내 충돌 위험인데 아직 멀리 있는 경우 점수가 낮게 나온다.
- 현재 규칙은 `max(distance_term, ttc_term)`이다. TTC 기여를 제거하지 말 것.

### 8.4.1. 정지 forklift 제거를 너무 빨리 하지 말 것
- 코드 주석은 1.5초 이상 정지한 forklift FP 제거인데, 과거 기본값 0.4초는 진짜 지게차까지 초반에 제거했다.
- `is_static_track(..., min_seconds=1.5)`보다 짧게 낮추면 blind-corner 영상에서 forklift 트랙이 거의 남지 않는다.

### 8.5. CSV 파일 의미를 섞지 말 것
- `--tracks-out`: 프레임별 트랙 상태(`track_id`, role, proxy world xy, velocity, bbox).
- `--alarms-out`: 확정 알람 이벤트(`a_id`, `b_id`, TTC, risk_score, confirm_hits).
- 예전처럼 `tracks-out`에 알람만 쓰면 후속 UI/평가 코드가 트랙 파일로 착각한다.

### 8.6. Windows 재생성
- OpenCV `mp4v` 출력은 Windows 기본 플레이어에서 안 열릴 수 있다.
- 기본 동작은 ffmpeg가 있으면 H.264/yuv420p로 재인코딩한다. 문제 분석 중 원본 `mp4v`가 필요할 때만 `--no-h264-reencode`를 쓴다.
