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
# .env 에 다른 추천기가 설정돼 있어도 테스트는 항상 mock 으로
os.environ["RECOMMENDER"] = "mock"
# .env 에 다른 CORS 주소가 있어도 테스트는 항상 기본 주소로
os.environ["CORS_ALLOW_ORIGINS"] = "http://localhost:5173"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed_sample import seed  # noqa: E402


def _make_session_factory(with_sample: bool):
    # sqlite:// = 메모리 DB. StaticPool = 테스트 동안 같은 메모리 DB를 계속 사용
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False)
    if with_sample:
        with TestSession() as db:
            seed(db)
    return TestSession


def _client_with(TestSession):
    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    # API가 get_db를 부르면, 진짜 DB 대신 테스트 DB를 주도록 바꿔치기
    app.dependency_overrides[get_db] = override_get_db
    # with 로 열어야 서버 시작(lifespan: 추천기 만들기)이 실행된다
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    """[샘플] 데이터가 들어 있는 테스트 DB에 연결된 API"""
    yield from _client_with(_make_session_factory(with_sample=True))


@pytest.fixture
def empty_client():
    """아무 데이터도 없는 테스트 DB에 연결된 API"""
    yield from _client_with(_make_session_factory(with_sample=False))


@pytest.fixture
def db():
    """[샘플] 데이터가 들어 있는 테스트 DB 세션 (함수를 직접 테스트할 때)"""
    TestSession = _make_session_factory(with_sample=True)
    with TestSession() as session:
        yield session


# ---------- 로그인 L1에서 추가 (위의 기존 픽스처는 그대로) ----------


def _make_fk_session_factory():
    """외래키 검사를 켠 메모리 DB + [샘플] 데이터

    SQLite는 기본으로 외래키를 검사하지 않는다 (PostgreSQL은 항상 검사).
    그래서 "사용자를 지우면 세션·책장도 같이 지워진다(ON DELETE CASCADE)"를 시험하려면
    연결할 때마다 PRAGMA foreign_keys=ON 을 켜 줘야 한다.
    """
    from sqlalchemy import event

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _foreign_keys_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False)
    with TestSession() as db:
        seed(db)
    return TestSession


@pytest.fixture
def fk_db():
    """외래키 검사가 켜진 [샘플] 테스트 DB 세션 (PostgreSQL처럼 외래키를 지키는지 볼 때)"""
    TestSession = _make_fk_session_factory()
    with TestSession() as session:
        yield session


@pytest.fixture
def auth_db_factory():
    """로그인 테스트용 DB (외래키 검사 켬 + [샘플] 데이터). 테스트에서 DB를 직접 들여다볼 때 사용"""
    return _make_fk_session_factory()


@pytest.fixture
def auth_client(auth_db_factory):
    """auth_db_factory 와 같은 DB에 연결된 API (요청 후 DB 내용을 확인할 수 있음)"""
    yield from _client_with(auth_db_factory)


@pytest.fixture(autouse=True)
def _cookie_secure_default(monkeypatch):
    """모든 테스트에서 COOKIE_SECURE=false (내 .env 에 true 가 있어도 테스트 결과가 같게)

    autouse=True: 테스트가 이 이름을 적지 않아도 자동으로 적용된다.
    Secure 를 켠 경우는 각 테스트에서 monkeypatch.setenv 로 따로 시험한다.
    """
    monkeypatch.setenv("COOKIE_SECURE", "false")


# ---------- 구글 로그인 L2에서 추가 (위의 기존 픽스처는 그대로) ----------


@pytest.fixture(autouse=True)
def _google_settings_off(monkeypatch):
    """모든 테스트에서 구글 설정을 비운다 (= 구글 로그인 꺼짐)

    내 backend/.env 에 진짜 GOOGLE_… 값을 넣어도 테스트 결과가 같게 하려고.
    (load_dotenv 가 .env 값을 환경변수로 넣어 두므로, 테스트마다 지우고 끝나면 원래대로 돌려 놓는다)
    구글 로그인이 켜진 경우는 아래 google_settings 픽스처로 가짜 값을 넣어 시험한다.
    """
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"):
        monkeypatch.delenv(name, raising=False)


# 테스트용 가짜 구글 설정 (진짜 구글 값이 아님. 테스트는 진짜 구글에 접속하지 않는다)
FAKE_GOOGLE_CLIENT_ID = "test-client-id.apps.googleusercontent.com"
FAKE_GOOGLE_CLIENT_SECRET = "test-client-secret-not-real"
FAKE_GOOGLE_REDIRECT_URI = "http://localhost:5173/api/auth/google/callback"


@pytest.fixture
def google_settings(monkeypatch):
    """구글 로그인이 켜진 상태 (가짜 설정 3개를 넣음)"""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", FAKE_GOOGLE_CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", FAKE_GOOGLE_CLIENT_SECRET)
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", FAKE_GOOGLE_REDIRECT_URI)
