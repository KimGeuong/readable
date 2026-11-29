"""L7 3단계: 회원 탈퇴 (POST /api/auth/withdraw)

테스트 이름에 막는 공격 이름을 넣는다 (작업지시서 1장 표):
  csrf(몰래 요청) · session_hijack(세션 탈취 후 장악) · brute_force(무작위 대입)
  idor(남의 계정 건드리기) · info_leak(정보 노출) · data_remains(개인정보 잔존)
"""
import logging

import pytest
from sqlalchemy import func, select

from app import auth_crud, security
from app.google_oauth import GoogleIdentity
from app.models import Book, BookshelfItem, OAuthAccount, User, UserSession
from app.routers.google_auth import _find_or_create_user

COOKIE = "readable_session"
PASSWORD = "correct-horse"
EVIL = {"Origin": "https://evil.example.com"}
BOOK1, BOOK2 = "9790000000001", "9790000000002"

INVALID = {"detail": "입력한 내용을 확인해 주세요"}
LOGIN_REQUIRED = {"detail": "로그인이 필요해요"}
FORBIDDEN = {"detail": "허용되지 않은 요청이에요"}
WRONG_PASSWORD = {"detail": "현재 비밀번호가 틀렸어요"}
WRONG_CONFIRM = {"detail": "'탈퇴'를 정확히 입력해 주세요"}
PASSWORD_LOCKED = {"detail": "비밀번호를 여러 번 틀렸어요. 10분 뒤에 다시 시도해 주세요."}
LOGIN_LOCKED = {"detail": "로그인 시도가 너무 많아요. 10분 뒤에 다시 시도해 주세요."}


# ---------- 도우미 ----------


def _signup(client, login_id="reader01", password=PASSWORD, nickname="책벌레"):
    """가입하면 바로 로그인된다 (쿠키가 client 에 남음)"""
    r = client.post("/api/auth/signup", json={"login_id": login_id, "password": password, "nickname": nickname})
    assert r.status_code == 201


def _login(client, login_id="reader01", password=PASSWORD):
    return client.post("/api/auth/login", json={"login_id": login_id, "password": password})


def _google_login(client, factory, subject="google-sub-1", nickname="구글 독자") -> int:
    """구글 회원을 DB에 직접 만들고 그 세션 쿠키를 client 에 넣는다 (구글 서버에 접속하지 않음). 회원 번호를 돌려줌"""
    with factory() as db:
        user = auth_crud.create_oauth_user(db, auth_crud.GOOGLE_PROVIDER, subject, nickname)
        token = auth_crud.create_session(db, user, remember=False)
        db.commit()
        user_id = user.id
    client.cookies.set(COOKIE, token)
    return user_id


def _add_books(client, *isbns):
    for isbn in isbns:
        assert client.post("/api/bookshelf", json={"isbn13": isbn}).status_code == 201


def _withdraw(client, headers=None, **body):
    return client.post("/api/auth/withdraw", json=body, headers=headers)


def _me(client):
    return client.get("/api/auth/me").json()["user"]


def _user_id(factory, login_id="reader01") -> int | None:
    with factory() as db:
        return db.scalar(select(User.id).where(User.login_id == login_id))


def _rows(factory, model, user_id=None) -> int:
    """표의 줄 수 (user_id 를 주면 그 회원의 줄만)"""
    with factory() as db:
        stmt = select(func.count()).select_from(model)
        if user_id is not None:
            column = model.id if model is User else model.user_id
            stmt = stmt.where(column == user_id)
        return db.scalar(stmt)


def _assert_all_gone(factory, user_id):
    """탈퇴한 회원과 관련된 표 4개가 모두 0줄"""
    assert _rows(factory, User, user_id) == 0
    assert _rows(factory, UserSession, user_id) == 0
    assert _rows(factory, BookshelfItem, user_id) == 0
    assert _rows(factory, OAuthAccount, user_id) == 0


def _cookie_header(r) -> str:
    [header] = r.headers.get_list("set-cookie")
    return header


def _assert_cookie_cleared(r):
    header = _cookie_header(r)
    assert header.startswith(f"{COOKIE}=")
    assert "Max-Age=0" in header  # 브라우저에게 "지금 지워라"
    assert "HttpOnly" in header and "SameSite=lax" in header and "Path=/" in header  # 만든 때와 같은 옵션


# =====================================================================
# 아이디 회원
# =====================================================================


def test_login_id_member_withdraw_success(auth_client, auth_db_factory):
    _signup(auth_client)
    _add_books(auth_client, BOOK1, BOOK2)
    user_id = _user_id(auth_db_factory)

    r = _withdraw(auth_client, password=PASSWORD)
    assert r.status_code == 204
    assert r.content == b""
    _assert_cookie_cleared(r)
    _assert_all_gone(auth_db_factory, user_id)
    assert _me(auth_client) is None


def test_data_remains_all_sessions_of_member_are_deleted(auth_client, auth_db_factory):
    """다른 기기의 로그인(세션)도 함께 지워진다"""
    _signup(auth_client)
    auth_client.cookies.clear()
    _login(auth_client)
    other_device = auth_client.cookies.get(COOKIE)
    user_id = _user_id(auth_db_factory)
    assert _rows(auth_db_factory, UserSession, user_id) == 2

    assert _withdraw(auth_client, password=PASSWORD).status_code == 204
    assert _rows(auth_db_factory, UserSession, user_id) == 0
    auth_client.cookies.set(COOKIE, other_device)
    assert _me(auth_client) is None
    assert auth_client.get("/api/bookshelf").status_code == 401


def test_books_table_is_not_touched(auth_client, auth_db_factory):
    """책장 줄만 지워지고 책(books) 자체는 그대로"""
    books_before = _rows(auth_db_factory, Book)
    _signup(auth_client)
    _add_books(auth_client, BOOK1)
    assert _withdraw(auth_client, password=PASSWORD).status_code == 204
    assert _rows(auth_db_factory, Book) == books_before
    assert auth_client.get(f"/api/books/{BOOK1}").status_code == 200


def test_session_hijack_wrong_password_is_rejected(auth_client, auth_db_factory):
    """세션을 훔친 사람은 비밀번호를 몰라서 탈퇴시킬 수 없다"""
    _signup(auth_client)
    _add_books(auth_client, BOOK1)
    user_id = _user_id(auth_db_factory)

    r = _withdraw(auth_client, password="guess-password")
    assert r.status_code == 400
    assert r.json() == WRONG_PASSWORD
    assert "set-cookie" not in r.headers
    assert _rows(auth_db_factory, User, user_id) == 1
    assert _rows(auth_db_factory, BookshelfItem, user_id) == 1
    assert _me(auth_client) is not None  # 틀려도 로그아웃되지 않음


@pytest.mark.parametrize(
    "body",
    [
        {},  # 아무것도 없음
        {"password": None},
        {"password": ""},
        {"confirm_text": "탈퇴"},  # 아이디 회원은 확인 글자만으로는 안 됨
        {"password": "guess-password", "confirm_text": "탈퇴"},
    ],
)
def test_session_hijack_login_id_member_needs_password(auth_client, auth_db_factory, body):
    _signup(auth_client)
    user_id = _user_id(auth_db_factory)
    r = _withdraw(auth_client, **body)
    assert r.status_code == 400
    assert r.json() == WRONG_PASSWORD
    assert _rows(auth_db_factory, User, user_id) == 1


def test_password_must_match_exactly(auth_client, auth_db_factory):
    """앞뒤 공백도 비밀번호의 일부 (가입 · 로그인과 같음)"""
    _signup(auth_client)
    assert _withdraw(auth_client, password=f" {PASSWORD} ").status_code == 400
    assert _user_id(auth_db_factory) is not None


# ---------- 무작위 대입 (로그인과 같은 잠금) ----------


def _wrong(client, times):
    for _ in range(times):
        assert _withdraw(client, password="wrong-password").status_code == 400


def test_brute_force_wrong_password_is_counted(auth_client, auth_db_factory):
    _signup(auth_client)
    _wrong(auth_client, 3)
    with auth_db_factory() as db:
        assert db.scalar(select(User.failed_login_count)) == 3


def test_brute_force_five_wrong_locks_even_correct_password(auth_client, auth_db_factory):
    _signup(auth_client)
    _wrong(auth_client, 5)
    r = _withdraw(auth_client, password=PASSWORD)
    assert r.status_code == 429
    assert r.json() == PASSWORD_LOCKED
    assert _user_id(auth_db_factory) is not None  # 탈퇴되지 않음


def test_brute_force_withdraw_lock_also_blocks_login(auth_client):
    _signup(auth_client)
    _wrong(auth_client, 5)
    auth_client.cookies.clear()
    r = _login(auth_client)
    assert r.status_code == 429
    assert r.json() == LOGIN_LOCKED


def test_brute_force_too_long_password_fails_without_hashing(auth_client, monkeypatch):
    _signup(auth_client)
    calls = []
    original = security.verify_password
    monkeypatch.setattr(security, "verify_password", lambda *a: calls.append(1) or original(*a))
    r = _withdraw(auth_client, password="p" * 65)
    assert r.status_code == 400
    assert calls == []


# =====================================================================
# 구글 회원
# =====================================================================


def test_google_member_withdraw_success(auth_client, auth_db_factory):
    user_id = _google_login(auth_client, auth_db_factory)
    _add_books(auth_client, BOOK1)
    assert _rows(auth_db_factory, OAuthAccount, user_id) == 1

    r = _withdraw(auth_client, confirm_text="탈퇴")
    assert r.status_code == 204
    _assert_cookie_cleared(r)
    _assert_all_gone(auth_db_factory, user_id)
    assert _me(auth_client) is None


def test_google_member_confirm_text_trims_spaces(auth_client, auth_db_factory):
    user_id = _google_login(auth_client, auth_db_factory)
    assert _withdraw(auth_client, confirm_text="  탈퇴 ").status_code == 204
    _assert_all_gone(auth_db_factory, user_id)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"confirm_text": None},
        {"confirm_text": ""},
        {"confirm_text": "탈 퇴"},
        {"confirm_text": "탈퇴함"},
        {"confirm_text": "탈퇴합니다"},
        {"confirm_text": "withdraw"},
        {"password": "anything-here"},  # 구글 회원은 비밀번호가 없음
    ],
)
def test_google_member_wrong_confirm_text_is_rejected(auth_client, auth_db_factory, body):
    user_id = _google_login(auth_client, auth_db_factory)
    r = _withdraw(auth_client, **body)
    assert r.status_code == 400
    assert r.json() == WRONG_CONFIRM
    assert "set-cookie" not in r.headers
    assert _rows(auth_db_factory, User, user_id) == 1
    assert _rows(auth_db_factory, OAuthAccount, user_id) == 1
    assert _me(auth_client) is not None


def test_google_wrong_confirm_does_not_touch_lock(auth_client, auth_db_factory):
    """구글 회원은 비밀번호가 없어서 잠금 개념을 쓰지 않는다 (L2 와 같음)"""
    user_id = _google_login(auth_client, auth_db_factory)
    for _ in range(6):
        assert _withdraw(auth_client, confirm_text="틀림").status_code == 400
    with auth_db_factory() as db:
        user = db.get(User, user_id)
        assert user.failed_login_count == 0 and user.locked_until is None


def test_same_google_account_logs_in_again_as_new_member(auth_client, auth_db_factory):
    """탈퇴 뒤 같은 구글 계정(같은 sub)으로 다시 들어오면 새 회원 (예전 책장 · 닉네임 없음)"""
    old_id = _google_login(auth_client, auth_db_factory, subject="same-sub", nickname="예전 닉네임")
    _add_books(auth_client, BOOK1)
    assert _withdraw(auth_client, confirm_text="탈퇴").status_code == 204

    _assert_all_gone(auth_db_factory, old_id)

    with auth_db_factory() as db:
        user = _find_or_create_user(db, GoogleIdentity(subject="same-sub", name="구글 독자"))
        db.commit()
        new_id, nickname = user.id, user.nickname
    # 회원 번호는 비교하지 않는다: 테스트 DB(SQLite)는 지운 마지막 번호를 다시 쓸 수 있음 (PostgreSQL 은 다시 쓰지 않음)
    # 대신 "예전 닉네임 · 책장이 없다" = 새로 만든 회원
    assert nickname == "구글 독자"
    assert _rows(auth_db_factory, User) == 1
    assert _rows(auth_db_factory, OAuthAccount) == 1
    assert _rows(auth_db_factory, BookshelfItem, new_id) == 0


# =====================================================================
# 공통: 로그인 · 출처 · 남의 계정 · 다시 가입
# =====================================================================


def test_withdraw_without_login_401(auth_client):
    r = _withdraw(auth_client, password=PASSWORD)
    assert r.status_code == 401
    assert r.json() == LOGIN_REQUIRED


def test_withdraw_without_login_is_401_even_with_bad_body(auth_client):
    assert auth_client.post("/api/auth/withdraw", json={"password": 1234}).status_code == 401


def test_withdraw_with_made_up_cookie_401(auth_client, auth_db_factory):
    _signup(auth_client)
    auth_client.cookies.set(COOKIE, "made-up-value")
    assert _withdraw(auth_client, password=PASSWORD).status_code == 401
    assert _user_id(auth_db_factory) is not None


def test_old_cookie_after_withdraw_is_401(auth_client):
    _signup(auth_client)
    token = auth_client.cookies.get(COOKIE)
    assert _withdraw(auth_client, password=PASSWORD).status_code == 204
    auth_client.cookies.set(COOKIE, token)
    assert _withdraw(auth_client, password=PASSWORD).status_code == 401
    assert auth_client.patch("/api/auth/me", json={"nickname": "유령"}).status_code == 401


@pytest.mark.parametrize("body", [{"password": 12345678}, {"confirm_text": ["탈퇴"]}, {"password": {"a": 1}}])
def test_malformed_body_422_without_input(auth_client, auth_db_factory, body):
    _signup(auth_client)
    r = _withdraw(auth_client, **body)
    assert r.status_code == 422
    assert r.json() == INVALID
    assert _user_id(auth_db_factory) is not None


def test_csrf_withdraw_from_other_origin_403(auth_client, auth_db_factory):
    _signup(auth_client)
    r = _withdraw(auth_client, headers=EVIL, password=PASSWORD)
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    assert "set-cookie" not in r.headers
    assert _user_id(auth_db_factory) is not None


def test_csrf_google_member_withdraw_from_other_origin_403(auth_client, auth_db_factory):
    user_id = _google_login(auth_client, auth_db_factory)
    r = _withdraw(auth_client, headers=EVIL, confirm_text="탈퇴")
    assert r.status_code == 403
    assert _rows(auth_db_factory, User, user_id) == 1


def test_withdraw_from_allowed_origin_passes(auth_client):
    _signup(auth_client)
    r = _withdraw(auth_client, headers={"Origin": "http://localhost:5173"}, password=PASSWORD)
    assert r.status_code == 204


def test_idor_withdraw_only_deletes_me_and_keeps_others(auth_client, auth_db_factory):
    """본문에 다른 회원 번호를 넣어도 나만 지워지고, 다른 회원(아이디 · 구글)의 데이터는 그대로"""
    _signup(auth_client, login_id="victim01")
    _add_books(auth_client, BOOK1, BOOK2)
    victim_id = _user_id(auth_db_factory, "victim01")
    victim_token = auth_client.cookies.get(COOKIE)

    auth_client.cookies.clear()
    google_id = _google_login(auth_client, auth_db_factory, subject="other-google")
    _add_books(auth_client, BOOK1)
    google_token = auth_client.cookies.get(COOKIE)

    auth_client.cookies.clear()
    _signup(auth_client, login_id="attacker1")
    attacker_id = _user_id(auth_db_factory, "attacker1")
    r = _withdraw(auth_client, password=PASSWORD, user_id=victim_id, id=google_id)
    assert r.status_code == 204

    _assert_all_gone(auth_db_factory, attacker_id)
    # 피해자(아이디 회원): 회원 · 세션 · 책장 2권 그대로, 로그인 유지
    assert _rows(auth_db_factory, User, victim_id) == 1
    assert _rows(auth_db_factory, UserSession, victim_id) == 1
    assert _rows(auth_db_factory, BookshelfItem, victim_id) == 2
    auth_client.cookies.set(COOKIE, victim_token)
    assert _me(auth_client)["login_id"] == "victim01"
    # 다른 구글 회원: 회원 · 세션 · 책장 · 구글 연결 그대로
    assert _rows(auth_db_factory, OAuthAccount, google_id) == 1
    assert _rows(auth_db_factory, BookshelfItem, google_id) == 1
    auth_client.cookies.set(COOKIE, google_token)
    assert _me(auth_client)["nickname"] == "구글 독자"


def test_same_login_id_can_sign_up_again(auth_client, auth_db_factory):
    """탈퇴 뒤 같은 아이디로 다시 가입 가능 = 새 회원 (예전 책장 없음)"""
    _signup(auth_client, nickname="예전 닉네임")
    _add_books(auth_client, BOOK1)
    old_id = _user_id(auth_db_factory)
    assert _withdraw(auth_client, password=PASSWORD).status_code == 204

    _assert_all_gone(auth_db_factory, old_id)

    _signup(auth_client, password="another-horse", nickname="새 닉네임")
    # 회원 번호는 비교하지 않음 (SQLite 는 지운 번호를 다시 쓸 수 있음). 예전 닉네임 · 책장이 없으면 새 회원
    assert _rows(auth_db_factory, User) == 1
    assert _me(auth_client) == {"login_id": "reader01", "nickname": "새 닉네임"}
    assert auth_client.get("/api/bookshelf").json() == {"books": []}


def test_old_password_does_not_work_after_withdraw(auth_client):
    _signup(auth_client)
    assert _withdraw(auth_client, password=PASSWORD).status_code == 204
    r = _login(auth_client)
    assert r.status_code == 401
    assert r.json() == {"detail": "아이디 또는 비밀번호가 틀렸어요"}  # 탈퇴했는지도 알려 주지 않음


# ---------- 정보 노출 ----------


def test_info_leak_no_password_or_session_in_logs(auth_client, auth_db_factory, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    _signup(auth_client)
    tokens = [auth_client.cookies.get(COOKIE)]
    _withdraw(auth_client, password="wrong-password-xyz")
    _withdraw(auth_client, password=12345678)
    _withdraw(auth_client, password=PASSWORD)
    _google_login(auth_client, auth_db_factory)
    tokens.append(auth_client.cookies.get(COOKIE))
    _withdraw(auth_client, confirm_text="틀린글자")
    _withdraw(auth_client, confirm_text="탈퇴")

    out = capsys.readouterr()
    logs = caplog.text + out.out + out.err
    for secret in [PASSWORD, "wrong-password-xyz", "12345678", *tokens]:
        assert secret not in logs


def test_info_leak_responses_have_no_password_or_session(auth_client):
    _signup(auth_client)
    token = auth_client.cookies.get(COOKIE)
    responses = [
        _withdraw(auth_client, password="wrong-password-xyz"),
        _withdraw(auth_client, password=12345678),
        _withdraw(auth_client, password=PASSWORD),
    ]
    for r in responses:
        for secret in [PASSWORD, "wrong-password-xyz", "12345678", token]:
            assert secret not in r.text
        assert "hash" not in r.text.lower()


def test_withdraw_api_is_in_docs(auth_client):
    paths = auth_client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/api/auth/withdraw"]
