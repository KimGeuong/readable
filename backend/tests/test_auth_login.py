"""로그인 L1 5단계: 로그인 · 로그아웃 · 내 정보 (POST /api/auth/login, /logout, GET /api/auth/me)

시간이 필요한 시험(잠금 10분, 세션 1일·14일)은 실제로 기다리지 않고
app.clock.utc_now 를 바꿔치기해서 "시간이 흐른 것처럼" 만든다 (fake_clock).
"""
from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import select

from app import clock, security
from app.clock import as_utc
from app.models import User, UserSession
from app.security import hash_session_token

COOKIE = "readable_session"
PASSWORD = "correct-horse"
FAILED = {"detail": "아이디 또는 비밀번호가 틀렸어요"}
LOCKED = {"detail": "로그인 시도가 너무 많아요. 10분 뒤에 다시 시도해 주세요."}
INVALID = {"detail": "입력한 내용을 확인해 주세요"}


@pytest.fixture
def fake_clock(monkeypatch):
    """지금 시각을 마음대로 움직이는 시계. advance(minutes=10) 처럼 쓴다"""
    state = {"now": clock.utc_now()}
    monkeypatch.setattr(clock, "utc_now", lambda: state["now"])

    def advance(**kwargs):
        state["now"] += timedelta(**kwargs)

    return advance


def _signup(client, login_id="reader01", password=PASSWORD, nickname="책벌레"):
    r = client.post("/api/auth/signup", json={"login_id": login_id, "password": password, "nickname": nickname})
    assert r.status_code == 201
    client.cookies.clear()  # 가입하면 로그인되므로, 로그인 시험을 위해 쿠키를 비운다


def _login(client, login_id="reader01", password=PASSWORD, **extra):
    return client.post("/api/auth/login", json={"login_id": login_id, "password": password, **extra})


def _me(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    return r.json()


def _sessions(factory) -> list[UserSession]:
    with factory() as db:
        return list(db.scalars(select(UserSession).order_by(UserSession.id)))


def _user(factory, login_id="reader01") -> User:
    with factory() as db:
        return db.scalar(select(User).where(User.login_id == login_id))


def _cookie_header(r) -> str:
    [header] = r.headers.get_list("set-cookie")
    return header


# ---------- 로그인 성공 ----------


def test_login_success(auth_client):
    _signup(auth_client)
    r = _login(auth_client)
    assert r.status_code == 200
    assert r.json() == {"login_id": "reader01", "nickname": "책벌레"}
    assert auth_client.cookies.get(COOKIE)


def test_login_without_remember_cookie_ends_with_browser(auth_client, auth_db_factory):
    _signup(auth_client)
    r = _login(auth_client)  # remember 를 보내지 않으면 false
    header = _cookie_header(r)
    assert "HttpOnly" in header and "SameSite=lax" in header and "Path=/" in header
    assert "Max-Age" not in header and "expires" not in header.lower()

    [*_, session] = _sessions(auth_db_factory)
    assert session.remember is False
    left = as_utc(session.expires_at) - clock.utc_now()
    assert timedelta(hours=23) < left <= timedelta(days=1)


def test_login_with_remember_keeps_14_days(auth_client, auth_db_factory):
    _signup(auth_client)
    r = _login(auth_client, remember=True)
    assert "Max-Age=1209600" in _cookie_header(r)  # 14일 = 1,209,600초

    [*_, session] = _sessions(auth_db_factory)
    assert session.remember is True
    left = as_utc(session.expires_at) - clock.utc_now()
    assert timedelta(days=13, hours=23) < left <= timedelta(days=14)


def test_session_saved_as_hash_only(auth_client, auth_db_factory):
    _signup(auth_client)
    r = _login(auth_client)
    token = auth_client.cookies.get(COOKIE)
    hashes = [s.token_hash for s in _sessions(auth_db_factory)]
    assert hash_session_token(token) in hashes
    assert token not in hashes
    assert token not in r.text
    assert PASSWORD not in r.text


def test_each_login_makes_new_session_and_drops_old_cookie(auth_client, auth_db_factory):
    r = auth_client.post("/api/auth/signup", json={"login_id": "reader01", "password": PASSWORD, "nickname": "책벌레"})
    first = auth_client.cookies.get(COOKIE)  # 가입 때 받은 쿠키를 그대로 들고 로그인

    _login(auth_client)
    second = auth_client.cookies.get(COOKIE)

    assert second != first  # 예전 값을 다시 쓰지 않음
    sessions = _sessions(auth_db_factory)
    assert [s.token_hash for s in sessions] == [hash_session_token(second)]  # 예전 세션 줄은 지워짐
    auth_client.cookies.set(COOKIE, first)
    assert _me(auth_client) == {"user": None}
    assert r.status_code == 201


def test_login_cleans_up_expired_sessions(auth_client, auth_db_factory, fake_clock):
    _signup(auth_client, "short01")
    _signup(auth_client, "long01")
    _signup(auth_client, "new01")
    _login(auth_client, "short01")  # 1일
    auth_client.cookies.clear()
    _login(auth_client, "long01", remember=True)  # 14일
    auth_client.cookies.clear()

    fake_clock(days=2)  # 가입 때 세션(1일)과 short01 세션은 만료
    _login(auth_client, "new01")

    with auth_db_factory() as db:
        rows = db.execute(select(User.login_id, UserSession.remember).join(User, User.id == UserSession.user_id)).all()
    assert sorted(rows) == [("long01", True), ("new01", False)]


# ---------- 로그인 실패: 모두 같은 401 ----------


def test_wrong_password_and_unknown_id_look_the_same(auth_client):
    _signup(auth_client)
    wrong = _login(auth_client, password="wrong-password")
    unknown = _login(auth_client, login_id="nobody99")

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == FAILED
    assert "set-cookie" not in wrong.headers and "set-cookie" not in unknown.headers
    assert "wrong-password" not in wrong.text


@pytest.mark.parametrize("login_id", ["ABC", "reader 01", "독자", ""])
def test_rule_breaking_login_id_is_401_not_422(auth_client, login_id):
    r = _login(auth_client, login_id=login_id)
    assert r.status_code == 401
    assert r.json() == FAILED


def test_password_with_spaces_must_match_exactly(auth_client):
    _signup(auth_client, password="  space pw  ")
    assert _login(auth_client, password="space pw").status_code == 401
    assert _login(auth_client, password="  space pw  ").status_code == 200


def test_unknown_id_still_checks_a_dummy_hash(auth_client, monkeypatch):
    """없는 아이디도 비밀번호 검사를 한 번 한다 (응답 시간으로 아이디 존재를 알 수 없게)"""
    calls = []
    original = security.verify_dummy
    monkeypatch.setattr(security, "verify_dummy", lambda pw: (calls.append(1), original(pw)))

    assert _login(auth_client, login_id="nobody99").status_code == 401
    assert calls == [1]


def test_google_only_account_fails_the_same(auth_client, auth_db_factory, monkeypatch):
    """비밀번호가 없는 계정(L2 구글용)은 아이디·비밀번호로 로그인할 수 없다. 응답도 같다"""
    with auth_db_factory() as db:
        db.add(User(login_id="google01", password_hash=None, nickname="구글사람"))
        db.commit()
    calls = []
    monkeypatch.setattr(security, "verify_dummy", lambda pw: calls.append(1))

    r = _login(auth_client, login_id="google01", password="anything-here")
    assert r.status_code == 401
    assert r.json() == FAILED
    assert calls == [1]


@pytest.mark.parametrize("changes", [{"login_id": "a" * 21}, {"password": "p" * 65}])
def test_too_long_values_fail_without_hashing(auth_client, monkeypatch, changes):
    calls = []
    monkeypatch.setattr(security, "verify_password", lambda *a: calls.append("real") or False)
    monkeypatch.setattr(security, "verify_dummy", lambda pw: calls.append("dummy"))

    r = auth_client.post("/api/auth/login", json={"login_id": "reader01", "password": PASSWORD, **changes})
    assert r.status_code == 401
    assert r.json() == FAILED
    assert calls == []  # 해시 계산을 하지 않음


def test_broken_hash_in_db_fails_safely(auth_client, auth_db_factory):
    with auth_db_factory() as db:
        db.add(User(login_id="broken01", password_hash="not-a-real-hash", nickname="망가짐"))
        db.commit()
    r = _login(auth_client, login_id="broken01", password="anything-here")
    assert r.status_code == 401
    assert r.json() == FAILED


@pytest.mark.parametrize(
    "body",
    [
        {"login_id": "reader01"},  # 비밀번호 없음
        {"password": PASSWORD},  # 아이디 없음
        {"login_id": "reader01", "password": 12345678},  # 글자가 아님
        {"login_id": "reader01", "password": PASSWORD, "remember": "maybe"},  # 참/거짓이 아님
    ],
)
def test_malformed_body_422_without_input(auth_client, body):
    r = auth_client.post("/api/auth/login", json=body)
    assert r.status_code == 422
    assert r.json() == INVALID
    assert PASSWORD not in r.text


# ---------- 5번 실패 → 10분 잠금 ----------


def _fail(client, times, login_id="reader01"):
    for _ in range(times):
        assert _login(client, login_id=login_id, password="wrong-password").status_code == 401


def test_failed_count_is_saved_and_reset_on_success(auth_client, auth_db_factory):
    _signup(auth_client)
    _fail(auth_client, 3)
    assert _user(auth_db_factory).failed_login_count == 3

    assert _login(auth_client).status_code == 200
    user = _user(auth_db_factory)
    assert user.failed_login_count == 0
    assert user.locked_until is None


def test_four_failures_then_success_is_not_locked(auth_client):
    _signup(auth_client)
    _fail(auth_client, 4)
    assert _login(auth_client).status_code == 200
    auth_client.cookies.clear()
    _fail(auth_client, 4)  # 성공으로 0이 됐으니 다시 4번까지는 괜찮음
    assert _login(auth_client).status_code == 200


def test_five_failures_lock_even_correct_password(auth_client, fake_clock):
    _signup(auth_client)
    _fail(auth_client, 5)

    r = _login(auth_client)  # 6번째: 비밀번호가 맞아도
    assert r.status_code == 429
    assert r.json() == LOCKED
    assert "set-cookie" not in r.headers


def test_lock_ends_after_10_minutes(auth_client, fake_clock):
    _signup(auth_client)
    _fail(auth_client, 5)

    fake_clock(minutes=9, seconds=59)
    assert _login(auth_client).status_code == 429  # 아직 잠김
    fake_clock(seconds=1)  # 딱 10분
    assert _login(auth_client).status_code == 200


def test_attempts_while_locked_do_not_count(auth_client, fake_clock):
    _signup(auth_client)
    _fail(auth_client, 5)
    for _ in range(10):  # 잠긴 동안 틀린 비밀번호를 계속 보내도
        assert _login(auth_client, password="wrong-password").status_code == 429

    fake_clock(minutes=10)
    assert _login(auth_client).status_code == 200  # 풀리면 바로 로그인 가능


def test_after_lock_one_mistake_does_not_relock(auth_client, fake_clock):
    """잠글 때 횟수를 0으로 → 풀린 뒤 한 번 틀려도 다시 잠기지 않음 (결정기록 11/24 질문 2)"""
    _signup(auth_client)
    _fail(auth_client, 5)
    fake_clock(minutes=10)

    assert _login(auth_client, password="wrong-password").status_code == 401
    assert _login(auth_client).status_code == 200


def test_relock_after_five_more_failures(auth_client, fake_clock):
    _signup(auth_client)
    _fail(auth_client, 5)
    fake_clock(minutes=10)
    _fail(auth_client, 5)
    assert _login(auth_client).status_code == 429


def test_lock_is_per_account(auth_client):
    _signup(auth_client, "reader01")
    _signup(auth_client, "reader02")
    _fail(auth_client, 5, "reader01")
    assert _login(auth_client, "reader02").status_code == 200


def test_unknown_id_failures_do_not_lock_anything(auth_client):
    _signup(auth_client)
    _fail(auth_client, 10, "nobody99")
    assert _login(auth_client).status_code == 200


# ---------- 다시 해시 (예전 설정의 해시) ----------


def test_old_hash_settings_are_upgraded_on_login(auth_client, auth_db_factory):
    weak = PasswordHasher(time_cost=1, memory_cost=8 * 1024)  # 예전(약한) 설정이라고 가정
    old_hash = weak.hash(PASSWORD)
    assert security.needs_rehash(old_hash)
    with auth_db_factory() as db:
        db.add(User(login_id="old01", password_hash=old_hash, nickname="옛사람"))
        db.commit()

    assert _login(auth_client, login_id="old01").status_code == 200
    new_hash = _user(auth_db_factory, "old01").password_hash
    assert new_hash != old_hash
    assert not security.needs_rehash(new_hash)
    assert security.verify_password(new_hash, PASSWORD)


def test_current_hash_is_not_rewritten(auth_client, auth_db_factory):
    _signup(auth_client)
    before = _user(auth_db_factory).password_hash
    _login(auth_client)
    assert _user(auth_db_factory).password_hash == before


# ---------- 내 정보 ----------


def test_me_without_login_is_null_not_error(auth_client):
    assert _me(auth_client) == {"user": None}


def test_me_after_login(auth_client):
    _signup(auth_client)
    _login(auth_client)
    assert _me(auth_client) == {"user": {"login_id": "reader01", "nickname": "책벌레"}}


def test_me_after_signup(auth_client):
    auth_client.post("/api/auth/signup", json={"login_id": "reader01", "password": PASSWORD, "nickname": "책벌레"})
    assert _me(auth_client)["user"]["login_id"] == "reader01"


def test_me_with_made_up_cookie_is_null(auth_client):
    auth_client.cookies.set(COOKIE, "made-up-value")
    assert _me(auth_client) == {"user": None}


def test_session_without_remember_ends_after_one_day(auth_client, fake_clock):
    _signup(auth_client)
    _login(auth_client)
    fake_clock(hours=23, minutes=59)
    assert _me(auth_client)["user"] is not None
    fake_clock(minutes=1)  # 딱 1일
    assert _me(auth_client) == {"user": None}


def test_session_with_remember_ends_after_14_days(auth_client, fake_clock):
    _signup(auth_client)
    _login(auth_client, remember=True)
    fake_clock(days=13)
    assert _me(auth_client)["user"] is not None
    fake_clock(days=1)
    assert _me(auth_client) == {"user": None}


# ---------- 로그아웃 ----------


def test_logout_deletes_session_and_cookie(auth_client, auth_db_factory):
    _signup(auth_client)
    _login(auth_client)
    token = auth_client.cookies.get(COOKIE)

    r = auth_client.post("/api/auth/logout")
    assert r.status_code == 204
    assert r.content == b""
    header = _cookie_header(r)
    assert header.startswith(f"{COOKIE}=")
    assert "Max-Age=0" in header  # 브라우저에게 "지금 지워"
    assert hash_session_token(token) not in [s.token_hash for s in _sessions(auth_db_factory)]
    assert _me(auth_client) == {"user": None}

    auth_client.cookies.set(COOKIE, token)  # 예전 쿠키를 다시 들고 와도
    assert _me(auth_client) == {"user": None}


def test_logout_only_ends_this_session(auth_client, auth_db_factory):
    _signup(auth_client)
    _login(auth_client)
    other = auth_client.cookies.get(COOKIE)  # 다른 브라우저라고 생각
    auth_client.cookies.clear()
    _login(auth_client)

    auth_client.post("/api/auth/logout")
    auth_client.cookies.set(COOKIE, other)
    assert _me(auth_client)["user"] is not None


@pytest.mark.parametrize("cookie", [None, "made-up-value"])
def test_logout_without_login_is_204(auth_client, cookie):
    if cookie:
        auth_client.cookies.set(COOKIE, cookie)
    assert auth_client.post("/api/auth/logout").status_code == 204


# ---------- 기존 기능 ----------


def test_search_still_works_while_logged_in_and_out(auth_client):
    _signup(auth_client)
    _login(auth_client)
    logged_in = auth_client.post("/api/recommend", json={"query": "모험"}).json()
    auth_client.post("/api/auth/logout")
    logged_out = auth_client.post("/api/recommend", json={"query": "모험"}).json()
    assert logged_in == logged_out
