"""로그인 L1 4단계: 회원가입 API (POST /api/auth/signup)"""
from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import func, select

from app import auth_crud
from app.clock import as_utc, utc_now
from app.models import User, UserSession
from app.security import hash_session_token

URL = "/api/auth/signup"
GOOD = {"login_id": "reader01", "password": "correct-horse", "nickname": "책벌레"}
INVALID = {"detail": "입력한 내용을 확인해 주세요"}


def _signup(client, **changes):
    return client.post(URL, json={**GOOD, **changes})


def _set_cookie_header(r) -> str:
    headers = r.headers.get_list("set-cookie")
    assert len(headers) == 1
    return headers[0]


def _users(factory) -> list[User]:
    with factory() as db:
        return list(db.scalars(select(User)))


# ---------- 성공 ----------


def test_signup_success_201_and_body(auth_client):
    r = _signup(auth_client)
    assert r.status_code == 201
    assert r.json() == {"login_id": "reader01", "nickname": "책벌레"}  # 비밀번호·세션 값 없음


def test_signup_sets_session_cookie(auth_client):
    r = _signup(auth_client)
    header = _set_cookie_header(r)

    assert header.startswith("readable_session=")
    assert "HttpOnly" in header
    assert "SameSite=lax" in header
    assert "Path=/" in header
    # 가입은 "로그인 상태 유지" 안 함 → 만료 없음 = 브라우저를 닫으면 사라짐
    assert "Max-Age" not in header
    assert "expires" not in header.lower()
    assert "Secure" not in header  # 기본값(COOKIE_SECURE 없음 = false). 6단계에서 설정으로 바꿈
    assert auth_client.cookies.get("readable_session")


def test_signup_saves_only_argon2id_hash(auth_client, auth_db_factory):
    _signup(auth_client)
    [user] = _users(auth_db_factory)

    assert user.login_id == "reader01"
    assert user.password_hash.startswith("$argon2id$")
    assert GOOD["password"] not in user.password_hash  # 평문이 들어 있지 않음
    PasswordHasher().verify(user.password_hash, GOOD["password"])  # 해시로 확인 가능
    assert user.failed_login_count == 0
    assert user.locked_until is None


def test_signup_session_saved_as_hash_for_one_day(auth_client, auth_db_factory):
    r = _signup(auth_client)
    token = auth_client.cookies.get("readable_session")

    with auth_db_factory() as db:
        [session] = list(db.scalars(select(UserSession)))
    assert session.token_hash == hash_session_token(token)  # DB에는 해시만
    assert session.token_hash != token
    assert token not in r.text  # 응답 본문에도 세션 값 없음
    assert session.remember is False
    left = as_utc(session.expires_at) - utc_now()
    assert timedelta(hours=23) < left <= timedelta(days=1)  # 서버 쪽 유효 기간 1일


def test_signup_strips_nickname(auth_client, auth_db_factory):
    r = _signup(auth_client, nickname="  책벌레  ")
    assert r.status_code == 201
    assert r.json()["nickname"] == "책벌레"
    assert _users(auth_db_factory)[0].nickname == "책벌레"


def test_signup_password_kept_as_typed(auth_client, auth_db_factory):
    """비밀번호의 앞뒤 공백은 지우지 않는다: 공백까지 포함한 값으로만 확인된다"""
    password = "  space pw  "
    assert _signup(auth_client, password=password).status_code == 201
    stored = _users(auth_db_factory)[0].password_hash

    PasswordHasher().verify(stored, password)
    with pytest.raises(VerifyMismatchError):
        PasswordHasher().verify(stored, password.strip())


def test_same_password_gives_different_hashes(auth_client, auth_db_factory):
    _signup(auth_client, login_id="reader01")
    auth_client.cookies.clear()
    _signup(auth_client, login_id="reader02")
    a, b = (u.password_hash for u in _users(auth_db_factory))
    assert a != b  # 솔트가 달라서


# ---------- 입력 규칙 (작업지시서 3-1) ----------


@pytest.mark.parametrize("login_id", ["abcd", "1234", "a1b2c3", "a" * 20, "reader01"])
def test_login_id_ok(auth_client, login_id):
    assert _signup(auth_client, login_id=login_id).status_code == 201


@pytest.mark.parametrize(
    "login_id",
    [
        "abc",  # 3자
        "a" * 21,  # 21자
        "Reader01",  # 대문자
        "reader_01",  # 기호
        "reader 01",  # 가운데 공백
        " reader01",  # 앞 공백 (지워 주지 않음)
        "reader01\n",  # 끝 줄바꿈
        "독자독자",  # 한글
        "ｒｅａｄｅｒ",  # 전각 영문
        "１２３４",  # 전각 숫자
        "٠١٢٣",  # 아랍 숫자
        "",
    ],
)
def test_login_id_rule_violation_422(auth_client, auth_db_factory, login_id):
    r = _signup(auth_client, login_id=login_id)
    assert r.status_code == 422
    assert r.json() == INVALID
    assert _users(auth_db_factory) == []


def test_login_id_not_string_422(auth_client):
    assert _signup(auth_client, login_id=12345).status_code == 422


@pytest.mark.parametrize("password", ["a" * 8, "a" * 64, "한글비밀번호입니다", "  8chars"])
def test_password_ok(auth_client, password):
    assert _signup(auth_client, password=password).status_code == 201


@pytest.mark.parametrize("password", ["a" * 7, "a" * 65, ""])
def test_password_length_violation_422(auth_client, password):
    r = _signup(auth_client, password=password)
    assert r.status_code == 422
    assert r.json() == INVALID


@pytest.mark.parametrize("nickname", ["가나", "가" * 20, "책 읽는 사람", "독자🙂", "Reader_01"])
def test_nickname_ok(auth_client, nickname):
    assert _signup(auth_client, nickname=nickname).status_code == 201


@pytest.mark.parametrize(
    "nickname",
    [
        "가",  # 1자
        "  가  ",  # 공백을 빼면 1자
        "     ",  # 공백만
        "가" * 21,  # 21자
        "가\n나",  # 줄바꿈
        "가\t나",  # 탭
        "가\x00나",  # 널 문자
        "가​나",  # 폭 없는 공백
        "가‮나",  # 글자 방향 뒤집기
        "가 나",  # 줄 나눔 문자
    ],
)
def test_nickname_violation_422(auth_client, nickname):
    r = _signup(auth_client, nickname=nickname)
    assert r.status_code == 422
    assert r.json() == INVALID


@pytest.mark.parametrize("missing", ["login_id", "password", "nickname"])
def test_missing_field_422(auth_client, missing):
    body = {k: v for k, v in GOOD.items() if k != missing}
    r = auth_client.post(URL, json=body)
    assert r.status_code == 422
    assert r.json() == INVALID


def test_broken_json_422(auth_client):
    r = auth_client.post(URL, content=b'{"login_id": "reader01", "password": ', headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json() == INVALID


# ---------- 422에 보낸 값이 나오지 않음 ----------


@pytest.mark.parametrize(
    "changes",
    [
        {"login_id": "BAD-ID"},  # 아이디가 틀림 (비밀번호는 정상)
        {"password": "short"},  # 비밀번호가 짧음
        {"password": "p" * 65 + "SECRET"},  # 비밀번호가 김
        {"nickname": "가\n나"},
    ],
)
def test_422_never_echoes_input(auth_client, changes):
    body = {**GOOD, **changes}
    r = auth_client.post(URL, json=body)
    assert r.status_code == 422
    assert r.json() == INVALID
    assert body["password"] not in r.text
    assert "input" not in r.text
    assert "set-cookie" not in r.headers


def test_existing_api_422_shape_unchanged(auth_client):
    """기존 /api/recommend 의 422는 FastAPI 기본 모양(목록) 그대로"""
    r = auth_client.post("/api/recommend", json={"genre": "8"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list)
    assert detail[0]["loc"] == ["body", "query"]


# ---------- 아이디 중복 ----------


def test_duplicate_login_id_409(auth_client, auth_db_factory):
    assert _signup(auth_client).status_code == 201
    auth_client.cookies.clear()

    r = _signup(auth_client, password="another-pass", nickname="다른사람")
    assert r.status_code == 409
    assert r.json() == {"detail": "이미 사용 중인 아이디예요"}
    assert "set-cookie" not in r.headers  # 로그인되지 않음
    assert len(_users(auth_db_factory)) == 1
    with auth_db_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserSession)) == 1  # 처음 가입한 세션만


def test_duplicate_login_id_race_409(auth_client, auth_db_factory, monkeypatch):
    """거의 동시에 같은 아이디로 가입: 앞의 검사를 통과해도 DB의 중복 금지가 막아서 409"""
    _signup(auth_client)
    auth_client.cookies.clear()
    monkeypatch.setattr(auth_crud, "get_user_by_login_id", lambda db, login_id: None)  # 검사를 건너뛰게

    r = _signup(auth_client, nickname="다른사람")
    assert r.status_code == 409
    assert r.json() == {"detail": "이미 사용 중인 아이디예요"}
    assert len(_users(auth_db_factory)) == 1


def test_signup_without_login_still_works_for_search(auth_client):
    """회원가입 기능이 생겨도 로그인 없이 검색·상세는 그대로"""
    assert auth_client.post("/api/recommend", json={"query": "모험"}).status_code == 200
    assert auth_client.get("/api/books/9790000000001").status_code == 200
