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
