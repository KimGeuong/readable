"""구글 로그인(L2) 4단계: 돌아오기(callback) API

⚠️ 진짜 구글에 접속하지 않는다.
   - start 는 follow_redirects=False 로 구글 주소를 따라가지 않고, 쿠키만 받아 둔다
   - 토큰 교환(google_oauth.exchange_code)은 가짜 함수로 바꿔치기해서 "구글이 준 것 같은" id_token 을 돌려준다
   - 가짜 id_token 의 서명 부분은 아무 글자 (우리 코드는 서명 대신 내용 7가지를 검사. 결정기록 11/25)
"""
import base64
import io
import json
import urllib.error
from datetime import timedelta
from urllib.parse import parse_qs

import pytest
from sqlalchemy import func, select

from app import auth_crud, clock, google_oauth
from app.config import GoogleSettings
from app.db import Base
from app.google_oauth import (
    GoogleOAuthError,
    OAuthStart,
    clean_google_nickname,
    parse_id_token,
    verify_id_token_claims,
)
from app.models import OAuthAccount, User, UserSession
from app.routers.auth import LOGIN_FAILED_DETAIL
from tests.conftest import (
    FAKE_GOOGLE_CLIENT_ID,
    FAKE_GOOGLE_CLIENT_SECRET,
    FAKE_GOOGLE_REDIRECT_URI,
)

START = "/api/auth/google/start"
CALLBACK = "/api/auth/google/callback"
OK = "/?google=ok"
FAILED = "/?google=failed"

FAKE_CODE = "4/fake-authorization-code-from-google"
FAKE_SUB = "109876543210987654321"
FAKE_EMAIL = "someone@example.com"  # 구글이 보내더라도 저장하면 안 되는 값 (우리는 요청도 안 함)
FAKE_ACCESS_TOKEN = "ya29.fake-access-token"


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def make_id_token(claims: dict) -> str:
    """가짜 id_token (JWT 모양: 머리.내용.서명)"""
    return f"{_b64({'alg': 'RS256', 'typ': 'JWT'})}.{_b64(claims)}.fake-signature"


def good_claims(nonce: str, **changes) -> dict:
    """검사를 모두 통과하는 내용. changes 로 한 칸씩 바꿔 실패를 만든다 (값이 None 이면 그 칸을 뺌)"""
    now = int(clock.utc_now().timestamp())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": FAKE_GOOGLE_CLIENT_ID,
        "azp": FAKE_GOOGLE_CLIENT_ID,
        "sub": FAKE_SUB,
        "iat": now,
        "exp": now + 3600,
        "nonce": nonce,
        "name": "홍길동",
        "email": FAKE_EMAIL,  # 들어 있어도 무시해야 함
    }
    for key, value in changes.items():
        if value is None:
            claims.pop(key, None)
        else:
            claims[key] = value
    return claims


class FakeGoogle:
    """exchange_code 대신 쓰는 가짜 구글. 받은 값을 기록하고, 정해 둔 내용으로 id_token 을 만들어 준다"""

    def __init__(self):
        self.calls = []
        self.claims_changes = {}
        self.fail = False

    def __call__(self, settings: GoogleSettings, code: str, code_verifier: str) -> str:
        self.calls.append({"settings": settings, "code": code, "code_verifier": code_verifier})
        if self.fail:
            raise GoogleOAuthError("토큰 교환 실패")
        return make_id_token(good_claims(self.nonce, **self.claims_changes))


@pytest.fixture
def google(google_settings, monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(google_oauth, "exchange_code", fake)
    return fake


def _begin(client, google: FakeGoogle | None = None, remember: str = "0") -> OAuthStart:
    """start 를 불러 임시 쿠키를 받아 두고(테스트 브라우저가 기억), 그 값을 돌려준다"""
    r = client.get(START, params={"remember": remember}, follow_redirects=False)
    assert r.status_code == 302
    saved = OAuthStart.from_cookie(client.cookies.get(google_oauth.OAUTH_COOKIE_NAME))
    assert saved is not None
    if google is not None:
        google.nonce = saved.nonce
    return saved


def _callback(client, **params):
    return client.get(CALLBACK, params=params, follow_redirects=False)


def _login_with_google(client, google, remember="0", **claims_changes):
    saved = _begin(client, google, remember)
    google.claims_changes = claims_changes
    return _callback(client, code=FAKE_CODE, state=saved.state), saved


def _set_cookie(response, name: str) -> str | None:
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{name}="):
            return header
    return None


def _oauth_cookie_cleared(response) -> bool:
    """응답이 임시 쿠키를 지우라고 했는지 (같은 경로, Max-Age=0)"""
    header = _set_cookie(response, google_oauth.OAUTH_COOKIE_NAME)
    if header is None:
        return False
    attrs = [a.strip().lower() for a in header.split(";")]
    return "max-age=0" in attrs and "path=/api/auth/google" in attrs


def _count(factory, model) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(model))


# ---------- 꺼져 있을 때 ----------


def test_callback_404_without_settings(client):
    r = _callback(client, code=FAKE_CODE, state="x")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}


# ---------- 성공 ----------


def test_first_google_login_creates_user(google, auth_client, auth_db_factory):
    r, _ = _login_with_google(auth_client, google)

    assert r.status_code == 302
    assert r.headers["location"] == OK
    assert r.headers["cache-control"] == "no-store"
    assert _set_cookie(r, "readable_session") is not None
    assert _oauth_cookie_cleared(r)

    with auth_db_factory() as db:
        user = db.scalar(select(User))
        account = db.scalar(select(OAuthAccount))
        assert user.login_id is None
        assert user.password_hash is None
        assert user.nickname == "홍길동"
        assert (account.user_id, account.provider, account.subject) == (user.id, "google", FAKE_SUB)


def test_after_google_login_me_shows_null_login_id(google, auth_client):
    _login_with_google(auth_client, google)
    assert auth_client.get("/api/auth/me").json() == {"user": {"login_id": None, "nickname": "홍길동"}}


def test_google_user_can_use_bookshelf(google, auth_client):
    """구글로 로그인해도 L1 세션 쿠키 그대로 → 책장 API 사용 가능"""
    _login_with_google(auth_client, google)
    r = auth_client.post("/api/bookshelf", json={"isbn13": "9790000000001"})
    assert r.status_code == 201
    assert [b["isbn13"] for b in auth_client.get("/api/bookshelf").json()["books"]] == ["9790000000001"]


def test_exchange_receives_code_verifier_and_settings(google, auth_client):
    """토큰 교환에는 주소로 받은 code 와, 임시 쿠키의 원래 code_verifier 를 쓴다"""
    _, saved = _login_with_google(auth_client, google)
    assert len(google.calls) == 1
    call = google.calls[0]
    assert call["code"] == FAKE_CODE
    assert call["code_verifier"] == saved.code_verifier
    assert call["settings"].client_secret == FAKE_GOOGLE_CLIENT_SECRET
    assert call["settings"].redirect_uri == FAKE_GOOGLE_REDIRECT_URI


def test_same_google_account_twice_is_one_user(google, auth_client, auth_db_factory):
    """같은 구글 계정 두 번 → 회원 1명. 이름이 바뀌어 와도 닉네임은 덮어쓰지 않음"""
    _login_with_google(auth_client, google)
    auth_client.post("/api/auth/logout")
    r, _ = _login_with_google(auth_client, google, name="바뀐이름")

    assert r.headers["location"] == OK
    assert _count(auth_db_factory, User) == 1
    assert _count(auth_db_factory, OAuthAccount) == 1
    assert auth_client.get("/api/auth/me").json()["user"]["nickname"] == "홍길동"


def test_different_google_accounts_are_different_users(google, auth_client, auth_db_factory):
    _login_with_google(auth_client, google)
    _login_with_google(auth_client, google, sub="2222", name="다른사람")
    assert _count(auth_db_factory, User) == 2
    assert auth_client.get("/api/auth/me").json()["user"]["nickname"] == "다른사람"


def test_google_account_is_not_linked_to_id_account(google, auth_client, auth_db_factory):
    """아이디 회원이 있어도 구글로 처음 들어오면 새 회원 (자동 연결 안 함)"""
    auth_client.post("/api/auth/signup", json={"login_id": "reader01", "password": "password123", "nickname": "홍길동"})
    auth_client.post("/api/auth/logout")
    _login_with_google(auth_client, google)
    assert _count(auth_db_factory, User) == 2
    assert auth_client.get("/api/auth/me").json()["user"]["login_id"] is None


@pytest.mark.parametrize(("remember", "days", "has_max_age"), [("1", 14, True), ("0", 1, False)])
def test_remember_from_start_is_used(google, auth_client, auth_db_factory, remember, days, has_max_age):
    """start 의 remember 가 임시 쿠키를 거쳐 세션에 반영된다 (L1과 같은 14일 / 1일)"""
    r, _ = _login_with_google(auth_client, google, remember=remember)
    header = _set_cookie(r, "readable_session").lower()
    assert ("max-age=" in header) is has_max_age
    if has_max_age:
        assert f"max-age={14 * 24 * 60 * 60}" in header
    with auth_db_factory() as db:
        session = db.scalar(select(UserSession))
        assert session.remember is (remember == "1")
        assert clock.as_utc(session.expires_at) - clock.as_utc(session.created_at) == timedelta(days=days)


def test_session_cookie_options_same_as_l1(google, auth_client):
    header = _set_cookie(_login_with_google(auth_client, google)[0], "readable_session")
    attrs = [a.strip().lower() for a in header.split(";")[1:]]
    assert "httponly" in attrs and "samesite=lax" in attrs and "path=/" in attrs


def test_old_session_is_replaced(google, auth_client, auth_db_factory):
    """이미 로그인한 상태에서 구글로 로그인하면 예전 세션은 지우고 새 세션 (L1 login 과 같음)"""
    auth_client.post("/api/auth/signup", json={"login_id": "reader01", "password": "password123", "nickname": "독자"})
    old_cookie = auth_client.cookies.get("readable_session")
    _login_with_google(auth_client, google)
    assert _count(auth_db_factory, UserSession) == 1
    assert auth_client.cookies.get("readable_session") != old_cookie


def test_accepts_issuer_without_https(google, auth_client):
    r, _ = _login_with_google(auth_client, google, iss="accounts.google.com")
    assert r.headers["location"] == OK


def test_accepts_iat_slightly_in_future(google, auth_client):
    """서버 시계가 조금 다를 수 있어 발급 시각이 4분 미래여도 통과 (5분 여유)"""
    r, _ = _login_with_google(auth_client, google, iat=int(clock.utc_now().timestamp()) + 4 * 60)
    assert r.headers["location"] == OK


def test_accepts_sub_255_chars(google, auth_client):
    r, _ = _login_with_google(auth_client, google, sub="1" * 255)
    assert r.headers["location"] == OK


def test_oauth_cookie_cannot_be_reused(google, auth_client):
    """한 번 돌아오면 임시 쿠키가 지워져서, 같은 주소를 다시 열어도 실패"""
    r, saved = _login_with_google(auth_client, google)
    assert r.headers["location"] == OK
    again = _callback(auth_client, code=FAKE_CODE, state=saved.state)
    assert again.headers["location"] == FAILED


# ---------- 실패: 공통 확인 ----------


def _assert_failed(response, factory=None):
    """실패 화면으로, 임시 쿠키 지움, 로그인 안 됨, 회원 안 생김"""
    assert response.status_code == 302
    assert response.headers["location"] == FAILED  # 이유는 주소에 없음
    assert _oauth_cookie_cleared(response)
    assert _set_cookie(response, "readable_session") is None
    if factory is not None:
        assert _count(factory, User) == 0
        assert _count(factory, UserSession) == 0


def test_user_cancelled_at_google(google, auth_client, auth_db_factory):
    """구글에서 "취소" → 구글이 error=access_denied 로 돌려보냄"""
    saved = _begin(auth_client, google)
    r = _callback(auth_client, error="access_denied", state=saved.state)
    _assert_failed(r, auth_db_factory)
    assert google.calls == []  # 구글에 토큰을 요청하지도 않음


def test_without_oauth_cookie(google, auth_client, auth_db_factory):
    """시작하지 않았거나 10분이 지나 임시 쿠키가 없음"""
    r = _callback(auth_client, code=FAKE_CODE, state="anything")
    _assert_failed(r, auth_db_factory)
    assert google.calls == []


def test_state_mismatch(google, auth_client, auth_db_factory):
    """state 를 바꾼 주소 (남이 만든 로그인 결과 주소) → 실패"""
    _begin(auth_client, google)
    r = _callback(auth_client, code=FAKE_CODE, state="attacker-made-state")
    _assert_failed(r, auth_db_factory)
    assert google.calls == []


@pytest.mark.parametrize("missing", ["state", "code"])
def test_missing_state_or_code(google, auth_client, auth_db_factory, missing):
    saved = _begin(auth_client, google)
    params = {"code": FAKE_CODE, "state": saved.state}
    params.pop(missing)
    _assert_failed(_callback(auth_client, **params), auth_db_factory)


def test_non_ascii_state_fails_without_error(google, auth_client, auth_db_factory):
    _begin(auth_client, google)
    _assert_failed(_callback(auth_client, code=FAKE_CODE, state="한글state"), auth_db_factory)


def test_broken_oauth_cookie(google, auth_client, auth_db_factory):
    auth_client.cookies.set(google_oauth.OAUTH_COOKIE_NAME, "broken-value")
    _assert_failed(_callback(auth_client, code=FAKE_CODE, state="broken-value"), auth_db_factory)


def test_too_long_code_is_not_sent(google, auth_client, auth_db_factory):
    saved = _begin(auth_client, google)
    r = _callback(auth_client, code="c" * (google_oauth.CODE_MAX_LENGTH + 1), state=saved.state)
    _assert_failed(r, auth_db_factory)
    assert google.calls == []


def test_token_exchange_failure(google, auth_client, auth_db_factory):
    google.fail = True
    r, _ = _login_with_google(auth_client, google)
    _assert_failed(r, auth_db_factory)


def test_broken_id_token_from_google(google_settings, auth_client, auth_db_factory, monkeypatch):
    monkeypatch.setattr(google_oauth, "exchange_code", lambda *args: "not-a-jwt")
    saved = _begin(auth_client)
    _assert_failed(_callback(auth_client, code=FAKE_CODE, state=saved.state), auth_db_factory)


def _now() -> int:
    return int(clock.utc_now().timestamp())


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"iss": "https://evil.example.com"}, id="iss-다름"),
        pytest.param({"iss": None}, id="iss-없음"),
        pytest.param({"aud": "other-app.apps.googleusercontent.com"}, id="aud-다른앱"),
        pytest.param({"aud": [FAKE_GOOGLE_CLIENT_ID]}, id="aud-목록"),
        pytest.param({"aud": None}, id="aud-없음"),
        pytest.param({"exp": "EXP_PAST"}, id="exp-지남"),
        pytest.param({"exp": "EXP_NOW"}, id="exp-지금"),
        pytest.param({"exp": None}, id="exp-없음"),
        pytest.param({"exp": "9999999999"}, id="exp-글자"),
        pytest.param({"exp": True}, id="exp-참거짓"),
        pytest.param({"iat": "IAT_FUTURE"}, id="iat-6분미래"),
        pytest.param({"iat": None}, id="iat-없음"),
        pytest.param({"nonce": "other-nonce"}, id="nonce-다름"),
        pytest.param({"nonce": None}, id="nonce-없음"),
        pytest.param({"sub": ""}, id="sub-빈글자"),
        pytest.param({"sub": "   "}, id="sub-공백"),
        pytest.param({"sub": None}, id="sub-없음"),
        pytest.param({"sub": 12345}, id="sub-숫자"),
        pytest.param({"sub": "1" * 256}, id="sub-256자"),
    ],
)
def test_each_id_token_check_fails(google, auth_client, auth_db_factory, changes):
    """id_token 검사 7가지: 하나라도 틀리면 실패 (작업지시서 3-4의 3)"""
    resolved = {}
    for key, value in changes.items():
        resolved[key] = {
            "EXP_PAST": _now() - 1,
            "EXP_NOW": _now() - 0.0001,
            "IAT_FUTURE": _now() + 6 * 60,
        }.get(value, value) if isinstance(value, str) else value
    r, _ = _login_with_google(auth_client, google, **resolved)
    _assert_failed(r, auth_db_factory)


def test_unexpected_error_also_goes_to_failed(google, auth_client, auth_db_factory, monkeypatch):
    """DB 오류 같은 예상 못 한 문제도 500 오류 화면 대신 실패 화면 + 임시 쿠키 지움"""
    def broken(*args, **kwargs):
        raise RuntimeError("DB 연결 끊김 (가짜)")

    monkeypatch.setattr(auth_crud, "create_session", broken)
    r, _ = _login_with_google(auth_client, google)
    _assert_failed(r)
    assert _count(auth_db_factory, User) == 0  # 만들던 회원도 되돌림


# ---------- 거의 동시에 두 번 ----------


def test_race_uses_existing_user(google, auth_client, auth_db_factory, monkeypatch):
    """찾을 때는 없었는데 만들 때 이미 생긴 경우(거의 동시 요청): 중복 오류 → 먼저 만들어진 회원을 씀"""
    with auth_db_factory() as db:
        existing = auth_crud.create_oauth_user(db, "google", FAKE_SUB, "먼저온사람")
        db.commit()
        existing_id = existing.id

    real = auth_crud.get_user_by_oauth
    calls = {"n": 0}

    def first_time_none(db, provider, subject):
        calls["n"] += 1
        return None if calls["n"] == 1 else real(db, provider, subject)

    monkeypatch.setattr(auth_crud, "get_user_by_oauth", first_time_none)
    r, _ = _login_with_google(auth_client, google)

    assert r.headers["location"] == OK
    assert _count(auth_db_factory, User) == 1
    assert _count(auth_db_factory, OAuthAccount) == 1
    me = auth_client.get("/api/auth/me").json()["user"]
    assert me == {"login_id": None, "nickname": "먼저온사람"}
    with auth_db_factory() as db:
        assert db.scalar(select(UserSession.user_id)) == existing_id


# ---------- 저장하지 않는 것 ----------


def _all_db_text(factory) -> str:
    """DB의 모든 표·모든 칸의 값을 한 글자로 이어 붙임 (어디에도 토큰·이메일이 없는지 보려고)"""
    with factory() as db:
        chunks = []
        for table in Base.metadata.sorted_tables:  # models.py 에 정의된 표 8개 전부
            for row in db.execute(select(table)):
                chunks.append(" ".join(str(v) for v in row))
        return "\n".join(chunks)


def test_tokens_code_email_not_stored_or_returned(google_settings, auth_client, auth_db_factory, monkeypatch):
    """DB·응답 어디에도 id_token · access_token · code · client secret · 이메일이 없다"""
    holder = {}

    def fake_exchange(settings, code, code_verifier):
        holder["id_token"] = make_id_token(good_claims(holder["nonce"]))
        return holder["id_token"]

    monkeypatch.setattr(google_oauth, "exchange_code", fake_exchange)
    saved = _begin(auth_client)
    holder["nonce"] = saved.nonce
    r = _callback(auth_client, code=FAKE_CODE, state=saved.state)
    assert r.headers["location"] == OK

    stored = _all_db_text(auth_db_factory)
    response_text = r.text + " ".join(f"{k}: {v}" for k, v in r.headers.items())
    for secret in (holder["id_token"], FAKE_CODE, FAKE_GOOGLE_CLIENT_SECRET, FAKE_EMAIL, saved.nonce, saved.code_verifier):
        assert secret not in stored
        assert secret not in response_text
    assert FAKE_SUB in stored  # 저장하는 것은 고유 번호뿐


def test_google_user_cannot_log_in_with_id(google, auth_client):
    """구글 회원은 아이디·비밀번호가 없어서 아이디 로그인은 L1과 같은 401 (어떤 값을 넣어도)"""
    _login_with_google(auth_client, google)
    auth_client.post("/api/auth/logout")
    for login_id in ("홍길동", FAKE_SUB, ""):
        r = auth_client.post("/api/auth/login", json={"login_id": login_id, "password": "anything123"})
        assert r.status_code == 401
        assert r.json() == {"detail": LOGIN_FAILED_DETAIL}


def test_id_user_response_unchanged(auth_client):
    """아이디 회원의 응답은 전과 같다 (login_id 가 글자)"""
    r = auth_client.post("/api/auth/signup", json={"login_id": "reader01", "password": "password123", "nickname": "독자"})
    assert r.json() == {"login_id": "reader01", "nickname": "독자"}
    assert auth_client.get("/api/auth/me").json() == {"user": {"login_id": "reader01", "nickname": "독자"}}


# ---------- 함수 단위: id_token 풀기 ----------


def test_parse_id_token_reads_payload():
    claims = {"sub": "1", "name": "가나다"}
    assert parse_id_token(make_id_token(claims)) == claims


@pytest.mark.parametrize(
    "token",
    [
        "",  # 빈 글자
        "a.b",  # 두 부분
        "a.b.c.d",  # 네 부분
        "a..c",  # 내용이 비어 있음
        "a.!!!.c",  # BASE64URL 이 아님
        f"a.{base64.urlsafe_b64encode(b'not json').decode()}.c",  # JSON 이 아님
        f"a.{base64.urlsafe_b64encode(b'[1, 2]').decode()}.c",  # 사전(dict)이 아님
        f"a.{base64.urlsafe_b64encode(bytes([0xff, 0xfe])).decode()}.c",  # UTF-8 글자가 아님
    ],
)
def test_parse_id_token_rejects_broken(token):
    with pytest.raises(GoogleOAuthError):
        parse_id_token(token)


def test_verify_claims_returns_only_sub_and_name():
    identity = verify_id_token_claims(good_claims("n1"), FAKE_GOOGLE_CLIENT_ID, "n1", now=_now())
    assert identity == google_oauth.GoogleIdentity(subject=FAKE_SUB, name="홍길동")
    assert not hasattr(identity, "email")


def test_verify_claims_without_name():
    identity = verify_id_token_claims(good_claims("n1", name=None), FAKE_GOOGLE_CLIENT_ID, "n1", now=_now())
    assert identity.name is None


# ---------- 함수 단위: 닉네임 정리 ----------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("홍길동", "홍길동"),
        ("  홍길동  ", "홍길동"),
        ("홍​길동", "홍길동"),  # 폭 없는 공백(Cf) 제거
        ("홍길동\n", "홍길동"),  # 줄바꿈(Cc) 제거
        ("‮동길홍", "동길홍"),  # 글자 방향 뒤집기(Cf) 제거
        ("가" * 25, "가" * 20),  # 20자로 자름
        ("가" * 19 + " 나다", "가" * 19),  # 자른 끝의 공백 제거
        ("Gil Dong Hong", "Gil Dong Hong"),  # 가운데 공백은 그대로
        ("가", "구글 독자"),  # 2자 미만
        ("", "구글 독자"),
        ("   ", "구글 독자"),
        ("​​\n", "구글 독자"),  # 금지 문자만
        (None, "구글 독자"),  # 이름 없음
        (123, "구글 독자"),  # 글자가 아님
    ],
)
def test_clean_google_nickname(name, expected):
    assert clean_google_nickname(name) == expected


def test_google_nickname_follows_signup_rules(auth_client):
    """정리한 닉네임은 회원가입 닉네임 규칙(SignupRequest)도 통과한다"""
    for i, name in enumerate(("  홍​길동\n", "가" * 30, None)):
        r = auth_client.post(
            "/api/auth/signup",
            json={"login_id": f"rule{i:04d}", "password": "password123", "nickname": clean_google_nickname(name)},
        )
        assert r.status_code == 201, r.json()
        auth_client.post("/api/auth/logout")


# ---------- 함수 단위: 토큰 교환 (urllib 을 가짜로) ----------

SETTINGS = GoogleSettings(
    client_id=FAKE_GOOGLE_CLIENT_ID, client_secret=FAKE_GOOGLE_CLIENT_SECRET, redirect_uri=FAKE_GOOGLE_REDIRECT_URI
)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _fake_urlopen(monkeypatch, result):
    seen = {}

    def urlopen(request, timeout):
        seen["request"], seen["timeout"] = request, timeout
        if isinstance(result, Exception):
            raise result
        return FakeResponse(result)

    monkeypatch.setattr(google_oauth.urllib.request, "urlopen", urlopen)
    return seen


def test_exchange_code_posts_to_google(monkeypatch):
    seen = _fake_urlopen(monkeypatch, json.dumps({"id_token": "x.y.z", "access_token": FAKE_ACCESS_TOKEN}).encode())
    assert google_oauth.exchange_code(SETTINGS, FAKE_CODE, "v" * 43) == "x.y.z"  # access_token 은 버림

    request = seen["request"]
    assert request.full_url == "https://oauth2.googleapis.com/token"
    assert request.get_method() == "POST"
    assert seen["timeout"] == 10
    body = {k: v[0] for k, v in parse_qs(request.data.decode()).items()}
    assert body == {
        "code": FAKE_CODE,
        "client_id": FAKE_GOOGLE_CLIENT_ID,
        "client_secret": FAKE_GOOGLE_CLIENT_SECRET,
        "redirect_uri": FAKE_GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": "v" * 43,
    }


@pytest.mark.parametrize(
    "result",
    [
        pytest.param(
            urllib.error.HTTPError("https://oauth2.googleapis.com/token", 400, "Bad Request", {},
                                   io.BytesIO(b'{"error": "invalid_grant", "secret": "' + FAKE_GOOGLE_CLIENT_SECRET.encode() + b'"}')),
            id="400응답",
        ),
        pytest.param(urllib.error.URLError("연결 실패"), id="연결실패"),
        pytest.param(TimeoutError("시간 초과"), id="시간초과"),
        pytest.param(b"not json", id="JSON아님"),
        pytest.param(b"[1, 2]", id="사전아님"),
        pytest.param(json.dumps({"access_token": FAKE_ACCESS_TOKEN}).encode(), id="id_token없음"),
        pytest.param(json.dumps({"id_token": ""}).encode(), id="id_token빈글자"),
        pytest.param(b" " * 1_000_001, id="너무큼"),
    ],
)
def test_exchange_code_failures(monkeypatch, result):
    """실패하면 GoogleOAuthError. 메시지·원인에 구글 응답·secret·code 가 실리지 않는다"""
    _fake_urlopen(monkeypatch, result)
    with pytest.raises(GoogleOAuthError) as error:
        google_oauth.exchange_code(SETTINGS, FAKE_CODE, "v" * 43)
    text = str(error.value) + repr(error.value)
    assert FAKE_GOOGLE_CLIENT_SECRET not in text
    assert FAKE_CODE not in text
    assert error.value.__cause__ is None  # 원래 오류를 이어 붙이지 않음
