"""테스트 준비 파일 (pytest가 자동으로 먼저 읽는다)

테스트는 실제 PostgreSQL이 아니라 '메모리 안의 임시 DB(SQLite)'를 쓴다.
- 실제 DB 데이터를 건드리지 않고
- Docker가 꺼져 있어도 테스트를 돌릴 수 있다.
"""
import os

# app 을 불러오기 전에 가짜 접속 정보를 넣어둔다.
# (load_dotenv는 이미 있는 값을 덮어쓰지 않으므로, 실제 .env 의 DB에는 절대 접속하지 않는다)
os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_DB", "test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed_sample import seed  # noqa: E402


def _make_client(with_sample: bool) -> TestClient:
    # sqlite:// = 메모리 DB. StaticPool = 테스트 동안 같은 메모리 DB를 계속 사용
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False)
    if with_sample:
        with TestSession() as db:
            seed(db)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    # API가 get_db를 부르면, 진짜 DB 대신 테스트 DB를 주도록 바꿔치기
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


@pytest.fixture
def client():
    """[샘플] 데이터가 들어 있는 테스트 DB"""
    yield _make_client(with_sample=True)
    app.dependency_overrides.clear()


@pytest.fixture
def empty_client():
    """아무 데이터도 없는 테스트 DB"""
    yield _make_client(with_sample=False)
    app.dependency_overrides.clear()
