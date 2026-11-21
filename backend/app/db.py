"""DB 연결을 준비하는 곳.

- engine: DB와의 연결을 관리하는 객체 (앱 전체에서 하나)
- SessionLocal: 작업(요청)마다 하나씩 여는 'DB 대화 창구'
- Base: 표(모델) 클래스들이 상속하는 부모 클래스
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_database_url

# pool_pre_ping: 끊어진 연결을 미리 확인해서 에러를 줄여준다
engine = create_engine(get_database_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI에서 요청마다 세션을 열고, 끝나면 닫아준다 (3단계에서 사용)"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
