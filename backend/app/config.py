"""설정값을 .env 파일에서 읽어오는 곳.

비밀번호를 코드에 직접 쓰지 않기 위해, 모든 접속 정보는 .env 에서 가져온다.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

# backend/.env 를 읽어서 환경변수로 등록 (이미 환경변수가 있으면 그것을 우선)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def get_recommender_name() -> str:
    """사용할 추천기 이름 (없으면 mock)"""
    return os.getenv("RECOMMENDER", "mock")


DEFAULT_CORS_ORIGINS = "http://localhost:5173"


def get_cors_origins() -> list[str]:
    """브라우저에서 이 API를 불러도 되는 프론트엔드 주소 목록 (CORS 허용 주소)

    .env 의 CORS_ALLOW_ORIGINS 를 쉼표로 나눠 읽는다. 없으면 http://localhost:5173 하나.
      예) CORS_ALLOW_ORIGINS=https://readable.example.com,http://localhost:5173
    '*'(모든 주소 허용)는 실수를 막기 위해 받지 않는다.
    """
    raw = os.getenv("CORS_ALLOW_ORIGINS") or DEFAULT_CORS_ORIGINS
    # 앞뒤 공백과 끝의 / 를 정리 (브라우저가 보내는 Origin 에는 끝 / 가 없음)
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if not origins:
        origins = [DEFAULT_CORS_ORIGINS]
    if "*" in origins:
        raise ValueError("CORS_ALLOW_ORIGINS 에 '*' 는 쓸 수 없습니다. 허용할 주소를 정확히 적어 주세요.")
    return origins


def get_database_url() -> URL:
    # URL.create 를 쓰면 비밀번호에 특수문자가 있어도 안전하게 처리된다
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.environ["POSTGRES_DB"],
    )


def get_cookie_secure() -> bool:
    """세션 쿠키에 Secure(HTTPS에서만 보내기)를 붙일지 (로그인 L1)

    .env 의 COOKIE_SECURE 를 읽는다. 없으면 false.
      - 내 PC (http://localhost): false  ← true 로 하면 http 에서는 브라우저가 쿠키를 보내지 않아 로그인이 안 됨
      - 배포 (https://<도메인>):   true
    true / false 말고 다른 값(오타)이면 조용히 넘어가지 않고 오류를 낸다 (서버가 켜질 때 확인).
    """
    raw = (os.getenv("COOKIE_SECURE") or "false").strip().lower()
    if raw not in ("true", "false"):
        raise ValueError("COOKIE_SECURE 는 true 또는 false 여야 합니다.")
    return raw == "true"
