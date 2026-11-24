"""구글 로그인(L2) 2단계: 설정 읽기 + oauth_accounts 표

- 설정: 셋 다 없음 = 꺼짐 / 일부만 = 오류(서버 시작 멈춤) / 돌아올 주소 형식
- 표: 칸 5개뿐(토큰·이메일 없음), (provider, subject) 중복 금지, 회원을 지우면 같이 삭제
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError

from app.config import GoogleSettings, get_google_settings
from app.main import app
from app.models import OAuthAccount, User
from scripts.create_tables import create_missing_tables
from tests.conftest import (
    FAKE_GOOGLE_CLIENT_ID,
    FAKE_GOOGLE_CLIENT_SECRET,
    FAKE_GOOGLE_REDIRECT_URI,
)

NAMES = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI")


# ---------- 설정 ----------


def test_no_settings_means_google_off():
    """셋 다 없으면 None (구글 로그인 꺼짐) — conftest 가 자동으로 비워 둔 상태"""
    assert get_google_settings() is None


def test_blank_settings_mean_google_off(monkeypatch):
    """.env 에 이름만 있고 값이 비어 있어도(공백 포함) 꺼짐"""
    for name in NAMES:
        monkeypatch.setenv(name, "  ")
    assert get_google_settings() is None


def test_all_settings_read(google_settings):
    settings = get_google_settings()
    assert settings == GoogleSettings(
        client_id=FAKE_GOOGLE_CLIENT_ID,
        client_secret=FAKE_GOOGLE_CLIENT_SECRET,
        redirect_uri=FAKE_GOOGLE_REDIRECT_URI,
    )


def test_settings_are_trimmed(monkeypatch):
    """메모장으로 넣다가 생긴 앞뒤 공백은 지운다"""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", f"  {FAKE_GOOGLE_CLIENT_ID} ")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", f"{FAKE_GOOGLE_CLIENT_SECRET}\t")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", f" {FAKE_GOOGLE_REDIRECT_URI}")
    settings = get_google_settings()
    assert settings.client_id == FAKE_GOOGLE_CLIENT_ID
    assert settings.client_secret == FAKE_GOOGLE_CLIENT_SECRET
    assert settings.redirect_uri == FAKE_GOOGLE_REDIRECT_URI


@pytest.mark.parametrize("empty", NAMES)
def test_partial_settings_are_error(google_settings, monkeypatch, empty):
    """셋 중 하나라도 비면 오류. 메시지에는 비어 있는 칸 "이름"만 있고, 다른 칸의 값(secret)은 없다"""
    monkeypatch.setenv(empty, "")
    with pytest.raises(ValueError) as error:
        get_google_settings()
    message = str(error.value)
    assert empty in message
    assert FAKE_GOOGLE_CLIENT_SECRET not in message
    assert FAKE_GOOGLE_CLIENT_ID not in message


def test_only_one_setting_is_error(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", FAKE_GOOGLE_CLIENT_ID)
    with pytest.raises(ValueError):
        get_google_settings()


@pytest.mark.parametrize(
    "uri",
    [
        "http://localhost:5173/api/auth/google/callback",
        "http://localhost/api/auth/google/callback",
        "https://readable.example.com/api/auth/google/callback",
        "https://20.0.0.1/api/auth/google/callback",
    ],
)
def test_allowed_redirect_uri(google_settings, monkeypatch, uri):
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", uri)
    assert get_google_settings().redirect_uri == uri


@pytest.mark.parametrize(
    "uri",
    [
        "http://example.com/api/auth/google/callback",  # 배포 주소인데 https 가 아님
        "http://127.0.0.1:5173/api/auth/google/callback",  # localhost 만 허용 (구글 콘솔 등록 값과 맞추기)
        "http://localhost.evil.com/api/auth/google/callback",  # 앞글자만 같은 다른 사이트
        "https:///api/auth/google/callback",  # 주소(호스트)가 없음
        "ftp://localhost/callback",
        "localhost:5173/api/auth/google/callback",  # http:// 를 빼먹음
        "http://localhost:5173/api/auth/google/callback extra",  # 중간 공백
    ],
)
def test_wrong_redirect_uri_is_error(google_settings, monkeypatch, uri):
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", uri)
    with pytest.raises(ValueError) as error:
        get_google_settings()
    assert FAKE_GOOGLE_CLIENT_SECRET not in str(error.value)


def test_secret_not_in_repr(google_settings):
    """설정을 실수로 print 하거나 로그에 남겨도 client secret 은 보이지 않는다"""
    settings = get_google_settings()
    assert FAKE_GOOGLE_CLIENT_SECRET not in repr(settings)
    assert FAKE_GOOGLE_CLIENT_SECRET not in str(settings)
    assert FAKE_GOOGLE_CLIENT_ID in repr(settings)  # 다른 칸은 보여서 확인할 수 있음


def test_partial_settings_stop_server_start(monkeypatch):
    """일부만 있으면 첫 구글 로그인 때가 아니라 서버가 켜질 때 바로 멈춘다"""
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", FAKE_GOOGLE_CLIENT_SECRET)
    with pytest.raises(ValueError):
        with TestClient(app):  # 서버 시작(lifespan) 실행
            pass


def test_server_starts_without_google(client):
    """구글 설정이 없어도 서버는 켜지고 기존 기능(아이디 로그인 상태 확인·검색)은 그대로"""
    assert client.get("/api/auth/me").json() == {"user": None}
    assert client.post("/api/recommend", json={"query": "고양이"}).status_code == 200


def test_server_starts_with_google(google_settings, client):
    assert client.get("/api/auth/me").status_code == 200


# ---------- oauth_accounts 표 ----------


def test_oauth_accounts_columns_match_design():
    """작업지시서 3-3: 칸 5개뿐. 토큰·이메일·사진 칸은 없다"""
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    columns = {c["name"]: c["nullable"] for c in insp.get_columns("oauth_accounts")}
    assert set(columns) == {"id", "user_id", "provider", "subject", "created_at"}
    assert not any(columns[name] for name in ("user_id", "provider", "subject", "created_at"))
    for forbidden in ("token", "email", "picture", "photo"):
        assert not any(forbidden in name for name in columns), forbidden

    lengths = {c["name"]: getattr(c["type"], "length", None) for c in insp.get_columns("oauth_accounts")}
    assert lengths["subject"] == 255

    # (provider, subject) 두 칸이 합쳐서 중복 금지
    uniques = [u["column_names"] for u in insp.get_unique_constraints("oauth_accounts")]
    assert ["provider", "subject"] in uniques

    # user_id → users.id, 회원 삭제 시 같이 삭제
    fk = insp.get_foreign_keys("oauth_accounts")[0]
    assert fk["referred_table"] == "users"
    assert fk["constrained_columns"] == ["user_id"]
    assert fk["options"].get("ondelete") == "CASCADE"


def _google_user(db, sub: str, nickname: str = "구글사람") -> User:
    """아이디·비밀번호 없는 회원 + 구글 연결 한 줄"""
    user = User(nickname=nickname)
    db.add(user)
    db.flush()
    db.add(OAuthAccount(user_id=user.id, provider="google", subject=sub))
    db.commit()
    return user


def test_google_user_has_no_login_id_or_password(db):
    user = _google_user(db, "1001")
    account = db.scalar(select(OAuthAccount))
    assert user.login_id is None
    assert user.password_hash is None
    assert account.user_id == user.id
    assert account.created_at is not None  # 자동으로 넣어짐


def test_same_google_account_cannot_be_linked_twice(db):
    first = _google_user(db, "1001", "첫번째")
    second = User(nickname="두번째")
    db.add(second)
    db.flush()
    db.add(OAuthAccount(user_id=second.id, provider="google", subject="1001"))  # 같은 sub
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.scalars(select(OAuthAccount.user_id)).all() == [first.id]


def test_same_subject_different_provider_is_allowed(db):
    """중복 금지는 (provider, subject) "쌍"으로 판단한다 (나중에 다른 회사가 생겨도 번호가 겹칠 수 있음)"""
    _google_user(db, "1001")
    other = User(nickname="다른회사")
    db.add(other)
    db.flush()
    db.add(OAuthAccount(user_id=other.id, provider="other", subject="1001"))
    db.commit()
    assert len(db.scalars(select(OAuthAccount)).all()) == 2


def test_oauth_account_needs_real_user(fk_db):
    fk_db.add(OAuthAccount(user_id=99999, provider="google", subject="1001"))  # 없는 회원
    with pytest.raises(IntegrityError):
        fk_db.commit()


def test_deleting_user_deletes_oauth_account(fk_db):
    keep = _google_user(fk_db, "1001", "남는사람")
    gone = _google_user(fk_db, "2002", "지울사람")

    fk_db.delete(gone)
    fk_db.commit()
    fk_db.expire_all()

    # 지운 사람의 구글 연결만 없어지고, 다른 사람 것은 그대로
    assert fk_db.scalars(select(OAuthAccount.user_id)).all() == [keep.id]
