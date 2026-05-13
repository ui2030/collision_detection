"""
File: services/backend/governance.py

데이터 거버넌스 정책 설정 — 환경변수로 조정 가능한 값 모음.

왜 별도 파일인가:
    보존 기간, 인증 키 같은 정책 값이 db.py / main.py 에 흩어지면
    "지금 보존 기간이 얼마지?" 를 파악하려고 여러 파일을 열어야 한다.
    한 곳에 모아두면 정책 변경 시 이 파일만 보면 된다.

사용법:
    from governance import EVENT_RETENTION_DAYS, ADMIN_API_KEY

환경변수 설정 예시 (docker-compose.yml):
    environment:
      EVENT_RETENTION_DAYS: 90     # 기본값. 30 / 180 / 365 등으로 변경 가능.
      ADMIN_API_KEY: "secret-key"  # 미설정 시 /admin/* 인증 생략 (개발 환경).

자세한 정책 설명: docs/data-governance.md
"""

import os

# ── 이벤트 보존 기간 ──────────────────────────────────────────────────────
# collision_events 테이블에서 이 일수보다 오래된 레코드를 자동 삭제.
# 법적 요구사항 또는 사고 조사 기간에 맞게 조정.
EVENT_RETENTION_DAYS: int = int(os.getenv("EVENT_RETENTION_DAYS", "90"))

# ── 관리자 API 인증 키 ────────────────────────────────────────────────────
# POST /admin/cleanup 등 관리 엔드포인트 접근 시 X-API-Key 헤더에 이 값을 요구.
# 빈 문자열("")이면 인증 검사를 생략 — 개발/로컬 환경 전용.
# 운영 환경에서는 반드시 설정할 것.
ADMIN_API_KEY: str = os.getenv("ADMIN_API_KEY", "")
