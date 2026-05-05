# HANDOFF — 세션 재개용 문서

> `/clear` 후 새 세션에서 아래 프롬프트를 붙여넣으면 즉시 이어서 작업 가능.

---

## 복붙용 프롬프트

```
이전 세션에서 하던 작업을 이어서 해줘.

### 프로젝트
- 위치: /Users/jun/GitStudy/collision_detection
- 내용: YOLO + DeepSORT 기반 충돌 위험 감지 시스템
- 스택: Python 3.11+, FastAPI(backend/inference), Streamlit(frontend), Docker

### 이전 세션에서 완료한 것
1. pyproject.toml — optional-dependency 그룹으로 재구성
   - [inference]: torch, ultralytics, opencv, deep-sort-realtime
   - [app]: fastapi, uvicorn, streamlit, redis, pandas 등
   - [dev]: pytest, ruff, black, mypy, pre-commit
   - 각 컨테이너가 필요한 그룹만 pip install -e ".[그룹]" 으로 설치
   - 기존 services/*/requirements.txt 파일 삭제

2. src/ 비어있던 폴더 정리
   - src/backend/, src/inference/, src/front/ 삭제 (비어있었음)
   - src/collision_detection/ 이 공유 라이브러리 (현재 __init__.py 만 있음)

3. README.md 업데이트
   - §3 설치: pyproject.toml 그룹별 설명 추가
   - §5 빠른 시작: 역할별 install 명령어 표로 정리
   - "Project Structure" 섹션 추가 (src/ vs services/ 분리 설명)

4. docs/learning/ — 13개 파일 넘버링 + 중복 제거
   - 01~13 번호 붙여 읽기 순서 명확화
   - 중복 내용 3곳 제거 후 cross-reference 링크로 대체
   - README.md 에 읽기 순서 테이블 추가

5. 모든 Dockerfile 상세 한국어 주석 완료
   - services/backend/Dockerfile ✅
   - services/inference/Dockerfile ✅
   - services/frontend/Dockerfile ✅

6. 모든 서비스 코드 상세 한국어 주석 완료
   - services/backend/main.py ✅
   - services/backend/schemas.py ✅
   - services/inference/server.py ✅
   - services/frontend/app.py ✅

### 다음으로 할 작업
아직 결정 안 된 상태 — Jun 이 판단해서 아래 중 선택:

**A. docker compose up 실제 동작 확인**
   - docker-compose.yml 과 docker-compose.override.yml 검토
   - `docker compose up --build` 실행 후 각 컨테이너 헬스체크 통과 확인
   - http://localhost:8501 (frontend), http://localhost:8080/docs (backend), http://localhost:8000/docs (inference)

**B. inference 실제 구현 시작**
   - services/inference/server.py 의 POST /infer stub 구현
   - ultralytics YOLOv8 + deep-sort-realtime 연동
   - 구현 전 docs/learning/01-concepts-glossary.md, 06-inference-performance.md 읽어볼 것

**C. GitHub Actions CI 확인**
   - .github/workflows/ 현황 파악
   - pre-commit + pytest 가 CI 에서 도는지 확인

**D. 팀원 온보딩**
   - README.md 가 팀원 입장에서 충분한지 검토
   - Windows 환경에서 docker compose up 되는지 확인

현재 git 브랜치: Jun-team-conventions
main 브랜치 보호 (PR 필수, CI 통과 필수)
```

---

## 현재 파일 구조 (요약)

```
collision_detection/
├── pyproject.toml              ← optional-deps [inference][app][dev] 그룹
├── src/
│   └── collision_detection/   ← 공유 라이브러리 (현재 __init__.py만)
├── services/
│   ├── backend/
│   │   ├── Dockerfile          ← [app] 설치, 포트 8080
│   │   ├── main.py             ← FastAPI: /health, POST /videos, GET /videos/{id}
│   │   └── schemas.py          ← Pydantic: CollisionEvent, VideoUploadResponse, VideoResultResponse
│   ├── inference/
│   │   ├── Dockerfile          ← [inference] 설치, 포트 8000
│   │   └── server.py           ← FastAPI stub: /health, POST /infer (TODO: YOLO+DeepSORT)
│   └── frontend/
│       ├── Dockerfile          ← [app] 설치, 포트 8501
│       └── app.py              ← Streamlit: 헬스체크 버튼, 영상 업로드 stub
├── docker-compose.yml          ← 3개 컨테이너 정의
├── docker-compose.override.yml ← dev 환경: bind mount + --reload
└── docs/
    └── learning/               ← 01~13 번호 붙은 학습 노트 (README.md 에 읽기 순서)
```

## 각 컨테이너가 src/ 를 참조하는 원리

```
컨테이너 내부 /app/
├── pyproject.toml
├── src/
│   └── collision_detection/   ← pip install -e . 가 이걸 패키지로 등록
└── svc/
    └── main.py (또는 server.py, app.py)

pip install -e ".[그룹]" 실행 시:
  → /app/src/collision_detection.egg-link 파일 생성 (포인터)
  → Python 이 import collision_detection 할 때 /app/src/ 에서 찾음
  → dev bind mount 와 결합: 호스트 src/ 수정 → 컨테이너 즉시 반영
```

## 주요 결정 사항 (변경하면 팀에 공유 필요)

| 결정 | 내용 |
|---|---|
| ML deps 주석 처리 | pyproject.toml의 torch 등은 주석. OS/GPU별 wheel이 달라 자동 설치 불가 |
| src layout | PyPA 표준. `src/collision_detection/` 이 공유 패키지 |
| 서비스별 격리 | inference만 [inference] 설치. backend/frontend는 [app] |
| 포트 | frontend:8501, backend:8080, inference:8000 |
| DB | MVP는 메모리 딕셔너리. Phase 3+ PostgreSQL 전환 예정 |
