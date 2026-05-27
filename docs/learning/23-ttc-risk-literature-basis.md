# 23. 가중 위험점수 설계의 문헌 근거 (TTC 단독 한계와 보완 지표)

> **목적**: 본 프로젝트의 위험점수 공식 (TTC 60% + 거리 25% + 방향 15%) 이 왜 "TTC 단독" 이 아닌지에 대한 학술 근거 정리.
> **사용처**: 발표 Q&A 대응, [docs/proposals/12-risk-score-weighted-formula.md](../proposals/12-risk-score-weighted-formula.md) 의 근거 문헌 부록.
> **분야 약어**: SSM = Surrogate Safety Measures (대리안전지표) / ADAS = Advanced Driver Assistance Systems / TTC = Time-to-Collision / PET = Post-Encroachment Time / DRAC = Deceleration Rate to Avoid Crash / PSD = Proportion of Stopping Distance.

---

## 1. 한 줄 요약

TTC 는 교통안전·ADAS 분야에서 가장 널리 쓰이는 SSM 이지만, 단독 사용 시 **(1) 균일 운동·1D 가정, (2) 상대속도 → 0 발산, (3) 회피 각도·최소 거리 미반영, (4) 추정 노이즈 진동** 등의 한계가 문헌적으로 반복 지적된다. 본 프로젝트의 가중합 공식은 이 한계를 거리·방향 보조 지표로 보완하는, 선행 연구와 동형의 접근이다.

---

## 2. TTC 단독 사용의 한계 — 5가지 주장과 문헌 매핑

### 2.1 "방향 정보를 충분히 반영하지 못한다" (1D vs 2D)

- **Westhofen, Neumann, Butz, Heß, Bock, Eilers (2023)** — *"Beyond 1D and oversimplified kinematics: A generic analytical framework for surrogate safety measures"*, arXiv:2312.07019.
  - 핵심 주장: TTC 는 1차원 추돌 시나리오용으로 설계됐지만 실제 충돌은 2차원에서 발생. 같은 TTC 값이라도 접근 각도에 따라 충돌 가능성이 크게 달라짐.
  - 인용 가능 문구: *"TTC is designed to detect one-dimensional conflicts, while real-world collisions occur in two-dimensional space."*

- **Mahmud, Ferreira, Hoque, Tavassoli (2017)** — *"Application of proximal surrogate indicators for safety evaluation: A review of recent developments and research needs"*, IATSS Research, vol. 41, no. 4, pp. 153–163.
  - 핵심 주장: SSM 리뷰의 표준 문헌. TTC 가 "균일 운동 가정" 과 "동일 방향 선행/추종 차량" 가정에 의존한다고 명시.

### 2.2 "최소 거리 정보를 따로 봐야 한다"

- **Mahmud et al. (2017)** §3 — Proximity-based indicators 절. TTC 가 시간 차원만 다루므로, 공간 차원의 근접도 (예: PSD, gap distance) 가 별도 지표로 필요하다고 정리.
- **Hayward, J. C. (1972)** — *"Near-miss determination through use of a scale of danger"*, Highway Research Record. PET (Post-Encroachment Time) 개념의 원형. TTC 가 못 잡는 교차 경로 시나리오를 거리·시간 결합으로 잡는다.

### 2.3 "노이즈에 민감하다"

- **Westhofen et al. (2023)** §4 — Trajectory-based TTC (TTTC) 계열. Instantaneous TTC 가 검출·추적 노이즈로 진동 (oscillation) 한다는 점을 지적하고, 예측 궤적 기반 평활화를 제안.
- **Tak, Kim, Yeo (2018)** — *"A Comparison Analysis of Surrogate Safety Measures with Car-Following Perspectives for Advanced Driver Assistance System"*, J. Advanced Transportation, vol. 2018, Article 8040815.
  - SSM 비교에서 TTC 의 frame-to-frame 변동성과 ADAS 운영상의 안정성 요구를 대비.

### 2.4 "정지/저속 객체에서 TTC 가 무의미해진다"

- **Mahmud et al. (2017)** — 상대속도 → 0 일 때 TTC → ∞ 가 되어 정지 객체 근접 위험을 놓친다는 문제 명시.
- **Westhofen et al. (2023)** — 같은 한계를 분석적 프레임에서 다시 확인.
- 보완 지표:
  - **PSD (Proportion of Stopping Distance)** — Allen, Shin, Cooper (1978).
  - **Proximity-based indicators** — 거리만으로 정의되므로 상대속도가 0이어도 동작.
  - 본 프로젝트의 `S_dist` 항은 이 PSD/proximity 계열과 동일한 역할.

### 2.5 "현장 대응 기준으로 쓰기 어렵다" (운영·UI 친화성)

- **Hruschka, Tóth, Wirtensohn, Reuss (2014?)** — *"Predictive Risk Estimation for Intelligent ADAS Functions"*.
  - 단일 SSM 이 아닌 multi-parameter risk estimation 의 필요성을 ADAS 일반론으로 제시. 경보·HMI 레벨에서는 통합된 위험 추정값이 요구됨.
- **Continuous Risk Measures for Driving Support (2023)** — arXiv:2303.08007.
  - 이산 임계값 (예: "TTC < 2초") 보다 연속 위험점수가 운영·UI 측면에서 우월하다는 논증.

---

## 3. 산업현장 (지게차·항만) 시나리오의 직접 근거

가장 본 프로젝트와 가까운 선행 연구.

- ⭐ **Son, Kim, Park (2021)** — *"An Algorithm for Detecting Collision Risk between Trucks and Pedestrians in the Connected Environment"*, J. Advanced Transportation, vol. 2021, Article 9907698.
  - 항만 환경에서 트럭-보행자 충돌 위험을 위해 **TTCP (TTC for Port workers)** 를 제안.
  - 구성: 선형 회귀 기반 좌표 예측 + **수직 거리 + 각도 판정** 결합.
  - 시사점: 산업현장의 충돌 위험 평가에서는 TTC 단독이 아닌 **거리 + 각도 결합** 이 사실상 표준 접근.
  - 본 프로젝트의 (TTC + 거리 + 방향) 구조와 동형.

- **Trio Mobil 산업 보고서 (참고용, 학술 X)** — 지게차-보행자 충돌 방지 시스템에서 AI 비전이 "방향, 속도, 상호작용 경로" 를 함께 판정한다고 기술. 산업 표준화된 운영 관점의 보조 자료.

---

## 4. 발표용 인용문 (그대로 붙여 쓰기)

청중이 논문을 읽지 않았다는 가정의 일반 청중용 버전입니다.

> "TTC 는 두 객체가 현재 속도로 이동할 때 충돌까지 남은 시간입니다. 충돌 위험을 가장 직관적으로 보여주는 값이라 많은 차량 안전 시스템에서 기본 지표로 씁니다.
>
> 그런데 TTC 하나만으로 위험을 판단하면 놓치는 상황이 생깁니다.
>
> 첫째, TTC 는 두 객체가 직선으로 마주 오는 상황을 가정합니다. 실제로는 비스듬히 접근하거나 옆으로 스쳐 가는 경우가 많은데, 같은 TTC 값이라도 접근 각도에 따라 실제 위험은 크게 달라집니다.
>
> 둘째, TTC 는 두 객체가 거의 정지해 있으면 무한대에 가까운 값이 됩니다. 작업자 바로 옆에 지게차가 멈춰 있어도 TTC 기준으로는 '안전' 으로 보입니다. 실제로는 위험에 가까운 상태인데도요.
>
> 셋째, TTC 는 매 프레임 흔들립니다. 카메라 검출과 추적은 프레임마다 위치가 조금씩 떨리는데, 이 떨림이 속도 추정으로 전파되면서 TTC 가 갑자기 2초였다가 8초가 되는 식으로 튑니다. 이대로 알림을 만들면 경고가 깜빡이게 됩니다.
>
> 그래서 본 프로젝트는 TTC 를 메인 지표 (60%) 로 두되, 두 객체 사이의 최소 거리 (25%) 와 서로 접근 중인지 여부 (15%) 를 보조 지표로 함께 반영해서 0–100 점의 통합 위험점수를 만듭니다. 거리 항은 정지 객체 근접을 잡아주고, 방향 항은 접근 각도를 구분해 주며, 가중합 구조 자체가 한 지표의 노이즈를 다른 지표가 완화하는 효과를 줍니다.
>
> 이런 접근은 본 프로젝트가 새로 만든 게 아니라 차량 안전·산업현장 안전 분야에서 이미 표준적으로 쓰는 방식입니다. 관련 연구 목록은 §6 참고."

---

## 5. 우리 공식과 선행 연구의 대응

| 우리 공식 항 | 가중치 | 대응되는 SSM/문헌 | 보완하는 TTC 한계 |
|---|---:|---|---|
| `S_TTC` | 60% | TTC (Hayward 1972; Mahmud 2017) | — (메인 지표) |
| `S_dist` | 25% | PSD, proximity indicator (Allen 1978; Mahmud 2017 §3) | 정지·저속 객체 (2.4), 최소 거리 (2.2) |
| `S_dir`  | 15% | 2D conflict / 접근 각도 (Westhofen 2023; Son 2021) | 방향 미반영 (2.1) |

가중치 자체의 수치 (60/25/15) 는 본 프로젝트의 내부 결정이며 [docs/proposals/12-risk-score-weighted-formula.md](../proposals/12-risk-score-weighted-formula.md) 에서 정당화한다. 본 문서는 **세 항을 결합하는 구조 자체의 학술 근거** 만 제공한다.

---

## 6. 참고 문헌 (URL)

| 저자 (연도) | 제목 | 링크 |
|---|---|---|
| Mahmud et al. (2017) | Application of proximal surrogate indicators for safety evaluation | https://www.sciencedirect.com/science/article/pii/S0386111217300286 |
| Westhofen et al. (2023) | Beyond 1D and oversimplified kinematics (arXiv) | https://arxiv.org/pdf/2312.07019 |
| Tak et al. (2018) | Comparison of SSM for ADAS (J. Adv. Transport.) | https://onlinelibrary.wiley.com/doi/10.1155/2018/8040815 |
| Son et al. (2021) | Truck-pedestrian collision risk algorithm — TTCP | https://onlinelibrary.wiley.com/doi/10.1155/2021/9907698 |
| Hruschka et al. | Predictive Risk Estimation for Intelligent ADAS Functions | https://www.researchgate.net/publication/269103149 |
| (2023) | Continuous Risk Measures for Driving Support (arXiv) | https://arxiv.org/pdf/2303.08007 |
| SSM review (2021) | Review of SSM for CAV safety modeling | https://www.researchgate.net/publication/351431415 |

---

## 7. 관련 내부 문서

- [docs/proposals/12-risk-score-weighted-formula.md](../proposals/12-risk-score-weighted-formula.md) — 가중치 공식의 정의와 계산 예시.
- [docs/proposals/07-deepsort-ttc-design.md](../proposals/07-deepsort-ttc-design.md) — TTC 계산 설계와 거리 기반 risk 보조 (§거리 기반 risk).
- [docs/learning/22-ttc-risk-scoring.md](22-ttc-risk-scoring.md) — TTC 계산 원리와 면접 대비 노트.
