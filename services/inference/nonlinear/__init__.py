"""
Package: services/inference/nonlinear

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
무엇인가 (What)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
trajectory 예측기(Predictor) 들의 모음. 같은 인터페이스(`Predictor` Protocol)
를 따르므로 server.py 가 환경변수 하나로 직선/곡선 외삽을 즉시 갈아낄 수 있다.

왜 있는가 (Why)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
기존 extrapolation.compute_predicted_path 는 함수 1개라 직선만 가능했다.
IMM (CV+CA+CTRV) 비선형 예측을 도입하면서 동일 인터페이스로 추상화해야
server.py 가 분기 코드 없이 두 방식을 모두 사용할 수 있다 (Strategy pattern).

기본값은 `linear` 라 환경변수 미설정 시 기존 동작 100% 보존 — 운영 중 사고
발생 시 PREDICTOR=linear 로 즉시 롤백 가능.

선택 방법
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    from nonlinear import make_predictor
    predictor = make_predictor(os.getenv("PREDICTOR", "linear"))

지원 이름:
    "linear" — 기존 (vx, vy) 직선 외삽 (LinearPredictor).
    "imm"    — IMM (CV+CA+CTRV) 비선형 예측 (IMMPredictor).

관련 파일 (Related)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- services/inference/nonlinear/base.py             ← Predictor Protocol 정의
- services/inference/nonlinear/linear_predictor.py ← 기존 compute_predicted_path wrap
- services/inference/nonlinear/imm_predictor.py    ← IMM (CV+CA+CTRV) 비선형 예측
- services/inference/extrapolation.py              ← LinearPredictor 가 호출하는 원 함수
- services/inference/server.py                     ← make_predictor 사용처
- handoff_nonlinear.md                             ← 설계 배경 / 결정 근거
"""

from .base import Predictor
from .linear_predictor import LinearPredictor


def make_predictor(name: str) -> Predictor:
    """이름으로 Predictor 인스턴스 생성 (factory).

    인자:
        name: "linear" | "imm".

    반환:
        Predictor Protocol 을 만족하는 객체. 동일 인터페이스로 호출 가능.

    예외:
        ValueError — 미지원 이름. 환경변수 오타 즉시 발견 위해 silent fallback 안 함.

    구현 메모: 'imm' 분기는 filterpy 의존성을 가진 imm_predictor 모듈을 *지연 import*
    하므로, 'linear' 만 쓰는 환경에서는 filterpy 가 없어도 동작한다 (inference
    컨테이너 빌드 직전 같은 부분 환경).
    """
    normalized = name.strip().lower()
    if normalized == "linear":
        return LinearPredictor()
    if normalized == "imm":
        # 지연 import — filterpy 미설치 환경에서 'linear' 만 쓰면 import 비용 / 오류 회피.
        from .imm_predictor import IMMPredictor

        return IMMPredictor()
    raise ValueError(f"Unknown predictor: {name!r}. Supported: 'linear', 'imm'.")


__all__ = ["LinearPredictor", "Predictor", "make_predictor"]
