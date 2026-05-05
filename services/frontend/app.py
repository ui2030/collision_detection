"""
Streamlit 프론트엔드 — 충돌 감지 대시보드 (skeleton).

React 전환 시 이 파일 전체를 대체:
  - 이 파일(app.py) 은 필요 없어짐
  - services/frontend/ 를 React 빌드 결과물 + Nginx 로 교체
  - React 는 아래 백엔드 API 를 직접 fetch() 로 호출
  - main.py 에 CORSMiddleware 추가 필요 (프론트 origin 허용)

백엔드 API 목록 (React 개발자 참고):
  POST http://backend:8080/videos          → 영상 업로드 접수, video_id 반환
  GET  http://backend:8080/videos/{id}     → 처리 결과 조회 (폴링)
  GET  http://backend:8080/health          → 헬스체크
  GET  http://backend:8080/docs            → Swagger UI (자동 생성 API 명세)

각 섹션에 # ── [섹션명] ── 으로 표시. 기능 추가 시 해당 섹션 아래에 작성.
"""

import os

import requests
import streamlit as st

# ── [설정] ────────────────────────────────────────────────────────────────────
# 환경변수로 주입. docker-compose.yml → environment: BACKEND_URL=http://backend:8080
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8080")

# ── [페이지 공통] ─────────────────────────────────────────────────────────────
# 수정 포인트: 페이지 제목, 레이아웃(wide/centered), 사이드바 기본 상태 등
st.set_page_config(page_title="Collision Detection", layout="wide")
st.title("Collision Detection")
st.caption("YOLO + DeepSORT 기반 충돌 위험 감지 (skeleton)")

# ── [섹션 A] 백엔드 연결 확인 ─────────────────────────────────────────────────
# 수정 포인트: 다른 서비스(inference 등) 헬스체크 추가 시 이 블록 복사해서 확장.
# 주의: Streamlit 은 버튼 클릭 등 이벤트마다 스크립트 전체를 처음부터 재실행함.
#       최상단에 requests.get() 을 두면 매 갱신마다 호출되므로 버튼 안에 넣어야 함.
st.subheader("백엔드 연결 확인")
if st.button("Health check"):
    try:
        r = requests.get(f"{BACKEND_URL}/health", timeout=5)
        r.raise_for_status()
        st.success(f"Backend OK: {r.json()}")
    except Exception as e:
        st.error(f"Backend unreachable: {e}")

# ── [섹션 B] 영상 업로드 ──────────────────────────────────────────────────────
# 수정 포인트: uploaded 파일을 POST /videos 로 전송하는 로직 구현.
#   구현 순서:
#     1. requests.post(BACKEND_URL + "/videos", files={"file": uploaded}) 호출
#     2. 응답에서 video_id 추출
#     3. st.session_state["video_id"] = video_id 저장 (섹션 C 에서 사용)
#     4. 처리 중 스피너 표시
st.subheader("영상 업로드")
uploaded = st.file_uploader("MP4 파일 선택", type=["mp4", "avi", "mov"])
if uploaded:
    st.video(uploaded)
    st.info("추론 통합은 아직 stub 상태 — backend/inference 담당자가 작업 중")

# ── [섹션 C] 처리 결과 표시 (TODO) ───────────────────────────────────────────
# 수정 포인트: GET /videos/{video_id} 폴링 후 결과 표시.
#   구현 순서:
#     1. video_id = st.session_state.get("video_id") 로 섹션 B 결과 가져오기
#     2. status 가 "done" 이 될 때까지 st.spinner + time.sleep(1) 루프
#     3. status == "done" 이면 섹션 D 로 이벤트 목록 전달
#
# st.subheader("처리 결과")
# if video_id := st.session_state.get("video_id"):
#     r = requests.get(f"{BACKEND_URL}/videos/{video_id}")
#     result = r.json()
#     st.write(f"상태: {result['status']}")

# ── [섹션 D] 충돌 이벤트 목록 (TODO) ─────────────────────────────────────────
# 수정 포인트: 이벤트 목록을 표나 타임라인으로 표시.
#   구현 순서:
#     1. 섹션 C 에서 result["events"] 받기
#     2. st.dataframe(pd.DataFrame(events)) 로 표 표시
#     3. 이벤트 클릭 시 해당 timestamp 로 영상 탐색 (st.video 의 start_time 파라미터)
#
# st.subheader("충돌 이벤트 목록")
# if events:
#     import pandas as pd
#     st.dataframe(pd.DataFrame(events))
