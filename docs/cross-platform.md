# 크로스플랫폼 가이드 (Mac / Windows / Linux)

> **코드 작성 전 기본 3 규칙** (경로 `pathlib.Path` / PyTorch device 자동 분기 / LF 줄바꿈) 은 [README §Cross-platform notes](../README.md#cross-platform-notes-코드-작성-전-필독) 가 단일 출처 — 팀원 필독. 본 문서는 *심화* — 팀 1회 셋업, OS별 설치 디테일, 대용량 학습, 트러블슈팅.

## 문서 목적

Mac / Windows / Linux 는 다음이 OS 마다 다릅니다:

- 줄바꿈 (LF vs CRLF) — `.gitattributes` 가 자동 처리
- 경로 구분자 — 항상 `pathlib.Path`, raw `/` 나 `\` 금지
- GPU 백엔드 — Mac=MPS, Windows/Linux=CUDA
- Python 설치 경로

## 팀 1회 셋업

```bash
# Mac/Linux
git config --global core.autocrlf input

# Windows (in Git Bash or PowerShell)
git config --global core.autocrlf true
```

## 경로 처리 (`pathlib.Path`)

기본 규칙 (❌ 슬래시 하드코딩 → ✅ `/` 연산자 / `PROJECT_ROOT` 기준 절대경로 / 외부 라이브러리 직전 `str()` 변환 / `mkdir`·`exists`·`read_text`) 은 [README §1. 경로는 항상 pathlib.Path](../README.md#1-경로는-항상-pathlibpath--슬래시-하드코딩-금지) 가 단일 출처 — 코드 작성 전 필독.

README 예시에 없는 추가 메서드만 발췌:

```python
from pathlib import Path

output.write_text("...", encoding="utf-8")           # 쓰기 (read_text 의 짝)
for f in Path("data/raw").glob("*.mp4"): ...         # 패턴 매칭
# os.path.join 도 동작하지만 구식 — / 연산자 권장
```

## Python 3.11

`.python-version` 으로 버전 고정. 설치 방법:
- macOS: `brew install python@3.11` 또는 `pyenv install 3.11`
- Windows: python.org 인스톨러, 또는 `pyenv-win`
- Linux: `pyenv install 3.11`

## PyTorch — device 분기 / 설치

`get_device()` 자동 분기 패턴 (cuda / mps / cpu) 과 OS별 설치 명령 (Mac MPS / CUDA 12.1 / CPU) 은 README 가 단일 출처:

- 디바이스 자동 분기 → [README §Cross-platform notes §2](../README.md#cross-platform-notes-코드-작성-전-필독)
- OS별 설치 명령 → [README §4. PyTorch 설치 (OS별)](../README.md#4-pytorch-설치-os별)

여기서 중복 정의하지 않습니다 — torch 휠은 `cu121` 같은 버전 정보가 바뀌므로 한 곳 (README) 에서만 관리해 divergence 를 막습니다.

## 대용량 학습 환경

Mac MPS 는 CUDA 보다 느립니다. 실제 학습 (training) 작업은:
- Windows 팀원의 NVIDIA GPU 사용, 또는
- Google Colab / Lambda Labs / RunPod

Mac 은 개발 / 디버깅 / 추론 (inference) 용도로는 충분합니다.

## 자주 발생하는 함정

| 증상 | 원인 | 해결 |
|---|---|---|
| diff 가 전체 줄 변경으로 표시 | CRLF vs LF | `.gitattributes` 커밋 확인 + `git add --renormalize .` 재실행 |
| 셸 스크립트에 `\r` 섞임 | CRLF 로 저장됨 | `dos2unix script.sh` 로 변환 |
| 설치 후 `ModuleNotFoundError` | editable install 누락 | `pip install -e .` |
| Mac 에서 YOLO/CUDA 에러 | 잘못된 torch 휠 | Mac 휠 설치 (`--index-url` 없이) |
