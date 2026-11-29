"""L7 2단계: 닉네임 변경 (PATCH /api/auth/me) · 비밀번호 변경 (POST /api/auth/password)

테스트 이름에 막는 공격 이름을 넣는다 (작업지시서 1장 표):
  csrf(몰래 요청) · session_hijack(세션 탈취 후 장악) · brute_force(무작위 대입)
  stolen_session(탈취된 세션 계속 사용) · session_fixation(세션 고정) · idor(남의 계정 건드리기)
  info_leak(정보 노출) · xss(스크립트 · 보이지 않는 문자)
"""
import logging
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import auth_crud, clock, security
from app.clock import as_utc
from app.models import User, UserSession
from app.routers import bookshelf
from app.routers.auth import LOGIN_REQUIRED_DETAIL
from app.schemas import NicknameChangeRequest, SignupRequest

COOKIE = "readable_session"
PASSWORD = "correct-horse"
NEW_PASSWORD = "brand-new-horse"
EVIL = {"Origin": "https://evil.example.com"}

INVALID = {"detail": "입력한 내용을 확인해 주세요"}
LOGIN_REQUIRED = {"detail": "로그인이 필요해요"}
FORBIDDEN = {"detail": "허용되지 않은 요청이에요"}
WRONG_CURRENT = {"detail": "현재 비밀번호가 틀렸어요"}
SAME_PASSWORD = {"detail": "지금 비밀번호와 다른 비밀번호를 입력해 주세요"}
NO_PASSWORD_ACCOUNT = {"detail": "비밀번호를 바꿀 수 없는 계정이에요"}
PASSWORD_LOCKED = {"detail": "비밀번호를 여러 번 틀렸어요. 10분 뒤에 다시 시도해 주세요."}
LOGIN_LOCKED = {"detail": "로그인 시도가 너무 많아요. 10분 뒤에 다시 시도해 주세요."}


@pytest.fixture
def fake_clock(monkeypatch):
    """지금 시각을 마음대로 움직이는 시계 (test_auth_login.py 와 같은 방식)"""
    state = {"now": clock.utc_now()}
    monkeypatch.setattr(clock, "utc_now", lambda: state["now"])

    def advance(**kwargs):
        state["now"] += timedelta(**kwargs)

    return advance


# ---------- 도우미 ----------


def _signup(client, login_id="reader01", password=PASSWORD, nickname="책벌레"):
    """가입하면 바로 로그인된다 (쿠키가 client 에 남음)"""
    r = client.post("/api/auth/signup", json={"login_id": login_id, "password": password, "nickname": nickname})
    assert r.status_code == 201


def _login(client, login_id="reader01", password=PASSWORD, remember=False):
    return client.post("/api/auth/login", json={"login_id": login_id, "password": password, "remember": remember})


def _google_login(client, factory, subject="google-sub-1", nickname="구글 독자"):
    """구글 회원을 DB에 직접 만들고 그 세션 쿠키를 client 에 넣는다 (구글 서버에 접속하지 않음)"""
    with factory() as db:
        user = auth_crud.create_oauth_user(db, auth_crud.GOOGLE_PROVIDER, subject, nickname)
        token = auth_crud.create_session(db, user, remember=False)
        db.commit()
    client.cookies.set(COOKIE, token)


def _me(client):
    return client.get("/api/auth/me").json()["user"]


def _user(factory, login_id="reader01") -> User:
    with factory() as db:
        return db.scalar(select(User).where(User.login_id == login_id))


def _sessions(factory) -> list[UserSession]:
    with factory() as db:
        return list(db.scalars(select(UserSession).order_by(UserSession.id)))


def _change_password(client, current=PASSWORD, new=NEW_PASSWORD, **headers):
    return client.post(
        "/api/auth/password", json={"current_password": current, "new_password": new}, headers=headers or None
    )


def _cookie_header(r) -> str:
    [header] = r.headers.get_list("set-cookie")
    return header


# =====================================================================
# 닉네임 변경
# =====================================================================


def test_change_nickname_success(auth_client, auth_db_factory):
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json={"nickname": "새벽독서가"})
    assert r.status_code == 200
    assert r.json() == {"login_id": "reader01", "nickname": "새벽독서가"}  # UserOut 모양 그대로
    assert "set-cookie" not in r.headers  # 세션은 그대로
    assert _me(auth_client) == {"login_id": "reader01", "nickname": "새벽독서가"}  # 헤더 "○○님"이 읽는 값
    assert _user(auth_db_factory).nickname == "새벽독서가"


def test_change_nickname_strips_spaces(auth_client):
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json={"nickname": "  책 읽는 밤  "})
    assert r.status_code == 200
    assert r.json()["nickname"] == "책 읽는 밤"


def test_change_nickname_google_member(auth_client, auth_db_factory):
    _google_login(auth_client, auth_db_factory)
    r = auth_client.patch("/api/auth/me", json={"nickname": "바뀐 구글 독자"})
    assert r.status_code == 200
    assert r.json() == {"login_id": None, "nickname": "바뀐 구글 독자"}
    assert _me(auth_client)["nickname"] == "바뀐 구글 독자"


@pytest.mark.parametrize(
    "nickname",
    [
        "책",  # 1자
        "가" * 21,  # 21자
        "   가   ",  # 공백을 빼면 1자
        "",
        "책\n벌레",  # 줄바꿈 (Cc)
        "책\t벌레",  # 탭 (Cc)
        "책\u200b벌레",  # 폭 없는 공백 (Cf) — 같은 닉네임처럼 보이게 속이기
        "\u202E레벌책",  # 글자 방향 뒤집기 (Cf) — 화면 속이기
        "책\u2028벌레",  # 줄 나눔 (Zl)
    ],
)
def test_xss_nickname_rule_violation_422_without_input(auth_client, auth_db_factory, nickname):
    """가입과 같은 규칙 위반은 422, 응답에 보낸 값이 없고 닉네임은 그대로"""
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json={"nickname": nickname})
    assert r.status_code == 422
    assert r.json() == INVALID
    assert _user(auth_db_factory).nickname == "책벌레"


@pytest.mark.parametrize("body", [{}, {"nickname": 1234}, {"nickname": None}, {"name": "책벌레2"}])
def test_change_nickname_malformed_body_422(auth_client, body):
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json=body)
    assert r.status_code == 422
    assert r.json() == INVALID


def test_xss_script_like_nickname_is_kept_as_plain_text(auth_client):
    """<script> 같은 글자는 규칙상 허용되지만 서버는 글자 그대로 저장 · 응답만 한다
    (화면은 React 기본 이스케이프로 글자로만 보여 준다 → 4단계 화면 점검)"""
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json={"nickname": "<b>굵게</b>"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["nickname"] == "<b>굵게</b>"


@pytest.mark.parametrize(
    "nickname",
    ["책벌레", "ab", "가" * 20, "가" * 21, "책", " 책벌레 ", "책\u200b벌레", "\u202E책", "책\n벌레", "📚책벌레", "Book Lover"],
)
def test_nickname_rule_is_same_as_signup(nickname):
    """닉네임 변경 규칙 = 회원가입 규칙 (같은 값은 둘 다 받거나 둘 다 거절, 저장되는 값도 같음)"""
    def check(model, **extra):
        try:
            return model(nickname=nickname, **extra).nickname
        except ValueError:
            return "거절"

    assert check(NicknameChangeRequest) == check(SignupRequest, login_id="reader01", password=PASSWORD)


def test_change_nickname_without_login_401(auth_client):
    r = auth_client.patch("/api/auth/me", json={"nickname": "새닉네임"})
    assert r.status_code == 401
    assert r.json() == LOGIN_REQUIRED


def test_change_nickname_without_login_is_401_even_with_bad_body(auth_client):
    """로그인 확인이 본문 검사보다 먼저 (로그인 안 한 사람에게 규칙 힌트를 주지 않음)"""
    r = auth_client.patch("/api/auth/me", json={"nickname": "책"})
    assert r.status_code == 401


def test_change_nickname_with_made_up_or_expired_cookie_401(auth_client, fake_clock):
    auth_client.cookies.set(COOKIE, "made-up-value")
    assert auth_client.patch("/api/auth/me", json={"nickname": "새닉네임"}).status_code == 401

    auth_client.cookies.clear()
    _signup(auth_client)  # 하루짜리 세션
    fake_clock(days=1)
    assert auth_client.patch("/api/auth/me", json={"nickname": "새닉네임"}).status_code == 401


def test_csrf_change_nickname_from_other_origin_403(auth_client, auth_db_factory):
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json={"nickname": "해킹됨"}, headers=EVIL)
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    assert _user(auth_db_factory).nickname == "책벌레"


def test_change_nickname_from_allowed_origin_passes(auth_client):
    _signup(auth_client)
    r = auth_client.patch("/api/auth/me", json={"nickname": "새닉네임"}, headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 200


def test_idor_change_nickname_ignores_user_id_in_body(auth_client, auth_db_factory):
    """본문에 다른 회원 번호를 넣어도 쿠키의 회원(나)만 바뀐다"""
    _signup(auth_client, login_id="victim01", nickname="피해자")
    victim_id = _user(auth_db_factory, "victim01").id
    auth_client.cookies.clear()
    _signup(auth_client, login_id="attacker1", nickname="공격자")

    r = auth_client.patch("/api/auth/me", json={"nickname": "바꿔치기", "user_id": victim_id, "id": victim_id})
    assert r.status_code == 200
    assert _user(auth_db_factory, "victim01").nickname == "피해자"
    assert _user(auth_db_factory, "attacker1").nickname == "바꿔치기"


def test_existing_me_get_is_unchanged(auth_client):
    """기존 GET /api/auth/me 응답 모양은 그대로"""
    assert auth_client.get("/api/auth/me").json() == {"user": None}
    _signup(auth_client)
    assert auth_client.get("/api/auth/me").json() == {"user": {"login_id": "reader01", "nickname": "책벌레"}}


def test_login_required_text_is_same_as_bookshelf():
    """새 API 의 401 문장 = 내 책장 API 의 401 문장"""
    assert LOGIN_REQUIRED_DETAIL == bookshelf.LOGIN_REQUIRED_DETAIL


# =====================================================================
# 비밀번호 변경
# =====================================================================


def test_change_password_success(auth_client, auth_db_factory):
    _signup(auth_client)
    old_hash = _user(auth_db_factory).password_hash

    r = _change_password(auth_client)
    assert r.status_code == 204
    assert r.content == b""

    new_hash = _user(auth_db_factory).password_hash
    assert new_hash != old_hash
    assert new_hash.startswith("$argon2id$")  # 평문이 아니라 해시
    assert NEW_PASSWORD not in new_hash
    assert _me(auth_client)["login_id"] == "reader01"  # 지금 기기는 로그인 유지


def test_after_change_old_password_fails_and_new_password_works(auth_client):
    _signup(auth_client)
    assert _change_password(auth_client).status_code == 204
    auth_client.cookies.clear()

    old = _login(auth_client, password=PASSWORD)
    assert old.status_code == 401
    assert old.json() == {"detail": "아이디 또는 비밀번호가 틀렸어요"}
    assert _login(auth_client, password=NEW_PASSWORD).status_code == 200


def test_session_hijack_wrong_current_password_is_rejected(auth_client, auth_db_factory):
    """세션을 훔친 사람은 현재 비밀번호를 몰라서 바꿀 수 없다"""
    _signup(auth_client)
    old_hash = _user(auth_db_factory).password_hash

    r = _change_password(auth_client, current="guess-password")
    assert r.status_code == 400
    assert r.json() == WRONG_CURRENT
    assert "set-cookie" not in r.headers
    assert _user(auth_db_factory).password_hash == old_hash
    assert _me(auth_client) is not None  # 틀려도 로그아웃되지 않음 (401 이 아니라 400)


@pytest.mark.parametrize(
    "body",
    [
        {"new_password": NEW_PASSWORD},  # 현재 비밀번호 없음
        {"current_password": None, "new_password": NEW_PASSWORD},
        {"current_password": 12345678, "new_password": NEW_PASSWORD},
    ],
)
def test_session_hijack_without_current_password_is_rejected(auth_client, auth_db_factory, body):
    _signup(auth_client)
    old_hash = _user(auth_db_factory).password_hash
    r = auth_client.post("/api/auth/password", json=body)
    assert r.status_code == 422
    assert r.json() == INVALID
    assert _user(auth_db_factory).password_hash == old_hash


def test_same_password_is_rejected(auth_client, auth_db_factory):
    _signup(auth_client)
    old_hash = _user(auth_db_factory).password_hash
    r = _change_password(auth_client, new=PASSWORD)
    assert r.status_code == 400
    assert r.json() == SAME_PASSWORD
    assert _user(auth_db_factory).password_hash == old_hash
    assert len(_sessions(auth_db_factory)) == 1  # 세션도 그대로


def test_password_with_spaces_is_different_password(auth_client):
    """앞뒤 공백도 비밀번호의 일부 (가입 · 로그인과 같음) → 공백만 다르면 다른 비밀번호"""
    _signup(auth_client)
    assert _change_password(auth_client, new=f" {PASSWORD} ").status_code == 204
    auth_client.cookies.clear()
    assert _login(auth_client, password=f" {PASSWORD} ").status_code == 200


@pytest.mark.parametrize("new", ["short77", "p" * 65, ""])
def test_new_password_rule_violation_422_without_input(auth_client, auth_db_factory, new):
    _signup(auth_client)
    old_hash = _user(auth_db_factory).password_hash
    r = _change_password(auth_client, new=new)
    assert r.status_code == 422
    assert r.json() == INVALID
    assert PASSWORD not in r.text
    assert _user(auth_db_factory).password_hash == old_hash


@pytest.mark.parametrize("new", ["p" * 8, "p" * 64])
def test_new_password_edge_lengths_ok(auth_client, new):
    _signup(auth_client)
    assert _change_password(auth_client, new=new).status_code == 204


def test_google_member_cannot_change_password(auth_client, auth_db_factory):
    """구글 회원(비밀번호 없음)은 API 를 직접 불러도 거절, 비밀번호가 생기지 않음"""
    _google_login(auth_client, auth_db_factory)
    r = _change_password(auth_client, current="anything-here")
    assert r.status_code == 400
    assert r.json() == NO_PASSWORD_ACCOUNT
    with auth_db_factory() as db:
        user = db.scalar(select(User))
        assert user.password_hash is None
        assert user.failed_login_count == 0
    assert _me(auth_client)["nickname"] == "구글 독자"  # 로그인 유지


def test_change_password_without_login_401(auth_client):
    r = _change_password(auth_client)
    assert r.status_code == 401
    assert r.json() == LOGIN_REQUIRED


def test_change_password_without_login_is_401_even_with_bad_body(auth_client):
    assert auth_client.post("/api/auth/password", json={}).status_code == 401


def test_change_password_with_made_up_cookie_401(auth_client):
    auth_client.cookies.set(COOKIE, "made-up-value")
    assert _change_password(auth_client).status_code == 401


def test_csrf_change_password_from_other_origin_403(auth_client, auth_db_factory):
    _signup(auth_client)
    old_hash = _user(auth_db_factory).password_hash
    r = _change_password(auth_client, **EVIL)
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    assert "set-cookie" not in r.headers
    assert _user(auth_db_factory).password_hash == old_hash


def test_idor_change_password_only_changes_my_account(auth_client, auth_db_factory):
    _signup(auth_client, login_id="victim01")
    victim = _user(auth_db_factory, "victim01")
    auth_client.cookies.clear()
    _signup(auth_client, login_id="attacker1")

    r = auth_client.post(
        "/api/auth/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD, "user_id": victim.id},
    )
    assert r.status_code == 204
    assert _user(auth_db_factory, "victim01").password_hash == victim.password_hash
    auth_client.cookies.clear()
    assert _login(auth_client, login_id="victim01", password=PASSWORD).status_code == 200


# ---------- 다른 기기 로그아웃 · 새 세션 ----------


def test_stolen_session_on_other_device_is_logged_out(auth_client, auth_db_factory):
    """비밀번호를 바꾸면 다른 기기(훔친 세션 포함)는 모두 401, 지금 기기는 유지"""
    _signup(auth_client)
    auth_client.cookies.clear()
    _login(auth_client)
    other_device = auth_client.cookies.get(COOKIE)  # 다른 기기 (또는 훔친 쿠키)
    auth_client.cookies.clear()
    _login(auth_client)
    this_device_old = auth_client.cookies.get(COOKIE)
    assert len(_sessions(auth_db_factory)) == 3  # 가입 · 로그인 2번

    assert _change_password(auth_client).status_code == 204
    this_device_new = auth_client.cookies.get(COOKIE)

    # 지금 기기: 새 세션 하나만 남음
    assert [s.token_hash for s in _sessions(auth_db_factory)] == [security.hash_session_token(this_device_new)]
    assert _me(auth_client)["login_id"] == "reader01"
    assert auth_client.get("/api/bookshelf").status_code == 200

    # 다른 기기 · 지금 기기의 옛 쿠키: 로그인 풀림
    for token in (other_device, this_device_old):
        auth_client.cookies.set(COOKIE, token)
        assert _me(auth_client) is None
        assert auth_client.get("/api/bookshelf").status_code == 401
        assert _change_password(auth_client, current=NEW_PASSWORD, new="another-horse").status_code == 401


def test_other_members_sessions_are_kept(auth_client, auth_db_factory):
    _signup(auth_client, login_id="other001")
    other_token = auth_client.cookies.get(COOKIE)
    auth_client.cookies.clear()
    _signup(auth_client)
    assert _change_password(auth_client).status_code == 204

    auth_client.cookies.set(COOKIE, other_token)
    assert _me(auth_client)["login_id"] == "other001"


def test_session_fixation_cookie_value_changes(auth_client):
    """지금 기기도 새 세션 값으로 바뀐다 (옛 값을 누가 알고 있어도 쓸모없음)"""
    _signup(auth_client)
    before = auth_client.cookies.get(COOKIE)
    r = _change_password(auth_client)
    after = auth_client.cookies.get(COOKIE)
    assert after and after != before
    header = _cookie_header(r)
    assert "HttpOnly" in header and "SameSite=lax" in header and "Path=/" in header


def test_remember_is_kept_after_change(auth_client, auth_db_factory):
    """"로그인 상태 유지(14일)"로 로그인했으면 새 세션 · 쿠키도 14일"""
    _signup(auth_client)
    auth_client.cookies.clear()
    _login(auth_client, remember=True)

    r = _change_password(auth_client)
    assert f"Max-Age={14 * 24 * 60 * 60}" in _cookie_header(r)
    [session] = _sessions(auth_db_factory)
    assert session.remember is True
    left = as_utc(session.expires_at) - clock.utc_now()
    assert timedelta(days=13, hours=23) < left <= timedelta(days=14)


def test_not_remember_is_kept_after_change(auth_client, auth_db_factory):
    """체크 안 했으면 새 쿠키도 브라우저를 닫으면 사라짐 (만료 없음), 서버 세션은 하루"""
    _signup(auth_client)
    auth_client.cookies.clear()
    _login(auth_client, remember=False)

    header = _cookie_header(_change_password(auth_client))
    assert "Max-Age" not in header and "expires" not in header.lower()
    [session] = _sessions(auth_db_factory)
    assert session.remember is False
    left = as_utc(session.expires_at) - clock.utc_now()
    assert timedelta(hours=23) < left <= timedelta(days=1)


def test_cookie_secure_follows_setting(auth_client, monkeypatch):
    _signup(auth_client)
    monkeypatch.setenv("COOKIE_SECURE", "true")
    assert "Secure" in _cookie_header(_change_password(auth_client))


# ---------- 무작위 대입 (잠금 · 로그인과 같은 횟수) ----------


def _wrong(client, times):
    for _ in range(times):
        assert _change_password(client, current="wrong-password").status_code == 400


def test_brute_force_wrong_current_password_is_counted(auth_client, auth_db_factory):
    _signup(auth_client)
    _wrong(auth_client, 2)
    assert _user(auth_db_factory).failed_login_count == 2


def test_brute_force_five_wrong_locks_even_correct_password(auth_client, auth_db_factory):
    _signup(auth_client)
    _wrong(auth_client, 5)
    r = _change_password(auth_client)  # 맞는 비밀번호여도
    assert r.status_code == 429
    assert r.json() == PASSWORD_LOCKED
    assert security.verify_password(_user(auth_db_factory).password_hash, PASSWORD)  # 바뀌지 않음
    assert _me(auth_client) is not None  # 잠겨도 지금 세션은 그대로


def test_brute_force_lock_also_blocks_login(auth_client):
    """같은 잠금 칸 → 변경 화면에서 5번 틀리면 로그인도 10분 잠김"""
    _signup(auth_client)
    _wrong(auth_client, 5)
    auth_client.cookies.clear()
    r = _login(auth_client)
    assert r.status_code == 429
    assert r.json() == LOGIN_LOCKED


def test_brute_force_login_failures_and_change_failures_add_up(auth_client):
    """로그인 3번 + 변경 2번 틀림 = 5번 → 잠금"""
    _signup(auth_client)
    session_cookie = auth_client.cookies.get(COOKIE)
    auth_client.cookies.clear()
    for _ in range(3):
        assert _login(auth_client, password="wrong-password").status_code == 401
    auth_client.cookies.set(COOKIE, session_cookie)
    _wrong(auth_client, 2)
    assert _change_password(auth_client).status_code == 429


def test_brute_force_four_wrong_then_correct_resets_count(auth_client, auth_db_factory):
    _signup(auth_client)
    _wrong(auth_client, 4)
    assert _change_password(auth_client).status_code == 204
    assert _user(auth_db_factory).failed_login_count == 0


def test_brute_force_lock_ends_after_10_minutes(auth_client, fake_clock):
    _signup(auth_client)
    _wrong(auth_client, 5)
    fake_clock(minutes=9, seconds=59)
    assert _change_password(auth_client).status_code == 429
    fake_clock(seconds=1)  # 딱 10분
    assert _change_password(auth_client).status_code == 204


def test_brute_force_attempts_while_locked_do_not_count(auth_client, auth_db_factory, fake_clock):
    _signup(auth_client)
    _wrong(auth_client, 5)
    for _ in range(3):
        assert _change_password(auth_client, current="wrong-password").status_code == 429
    fake_clock(minutes=10)
    assert _user(auth_db_factory).failed_login_count == 0
    assert _change_password(auth_client).status_code == 204


def test_brute_force_too_long_current_password_fails_without_hashing(auth_client, auth_db_factory, monkeypatch):
    _signup(auth_client)
    calls = []
    original = security.verify_password
    monkeypatch.setattr(security, "verify_password", lambda *a: calls.append(1) or original(*a))
    r = _change_password(auth_client, current="p" * 65)
    assert r.status_code == 400
    assert r.json() == WRONG_CURRENT
    assert calls == []  # 해시 계산을 하지 않음
    assert _user(auth_db_factory).failed_login_count == 1  # 틀린 시도로 셈


# ---------- 정보 노출 ----------


def test_info_leak_no_password_or_session_in_logs(auth_client, caplog, capsys):
    """변경 흐름 전체(성공 · 실패 · 422)에서 로그 · 화면 출력에 비밀번호 · 세션 값이 없다"""
    caplog.set_level(logging.DEBUG)
    _signup(auth_client)
    tokens = [auth_client.cookies.get(COOKIE)]
    _change_password(auth_client, current="wrong-password-xyz")
    _change_password(auth_client, new="short77")
    _change_password(auth_client, new=PASSWORD)
    _change_password(auth_client)
    tokens.append(auth_client.cookies.get(COOKIE))
    auth_client.patch("/api/auth/me", json={"nickname": "책\u200b벌레"})

    out = capsys.readouterr()
    logs = caplog.text + out.out + out.err
    for secret in [PASSWORD, NEW_PASSWORD, "wrong-password-xyz", "short77", *tokens]:
        assert secret not in logs


def test_info_leak_responses_have_no_password_or_session(auth_client):
    _signup(auth_client)
    token = auth_client.cookies.get(COOKIE)
    responses = [
        _change_password(auth_client, current="wrong-password-xyz"),
        _change_password(auth_client, new="short77"),
        _change_password(auth_client, new=PASSWORD),
        _change_password(auth_client),
        auth_client.patch("/api/auth/me", json={"nickname": "책\u200b벌레"}),
        auth_client.patch("/api/auth/me", json={"nickname": "새닉네임"}),
    ]
    for r in responses:
        for secret in [PASSWORD, NEW_PASSWORD, "wrong-password-xyz", "short77", token]:
            assert secret not in r.text
        assert "password" not in r.text.lower() and "hash" not in r.text.lower()


def test_new_apis_are_in_docs(auth_client):
    paths = auth_client.get("/openapi.json").json()["paths"]
    assert "patch" in paths["/api/auth/me"] and "get" in paths["/api/auth/me"]
    assert "post" in paths["/api/auth/password"]
