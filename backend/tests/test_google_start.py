"""구글 로그인(L2) 3단계: enabled API + start API

⚠️ start 는 구글 주소로 302 를 보낸다. 테스트는 follow_redirects=False 로 "따라가지 않고" 주소만 본다
   (진짜 구글에 접속하지 않음. 작업지시서 1장 5번).
"""
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import func, select

from app import google_oauth
from app.google_oauth import (
    OAuthStart,
    code_challenge_s256,
    is_valid_code_verifier,
    new_oauth_start,
)
from app.models import OAuthAccount, User, UserSession
from tests.conftest import (
    FAKE_GOOGLE_CLIENT_ID,
    FAKE_GOOGLE_CLIENT_SECRET,
    FAKE_GOOGLE_REDIRECT_URI,
)

START = "/api/auth/google/start"
ENABLED = "/api/auth/google/enabled"


def _start(client, remember: str | None = "0"):
    params = {} if remember is None else {"remember": remember}
    return client.get(START, params=params, follow_redirects=False)


def _oauth_cookie_header(response) -> str | None:
    """응답의 Set-Cookie 중 readable_oauth 한 줄 (없으면 None)"""
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{google_oauth.OAUTH_COOKIE_NAME}="):
            return header
    return None


def _cookie_value(header: str) -> str:
    return header.split(";", 1)[0].split("=", 1)[1]


def _query(response) -> dict[str, str]:
    """302 Location 주소의 값들 (값이 하나씩만 있는지도 확인)"""
    query = parse_qs(urlsplit(response.headers["location"]).query, keep_blank_values=True)
    assert all(len(v) == 1 for v in query.values()), query
    return {k: v[0] for k, v in query.items()}


# ---------- enabled ----------


def test_enabled_false_without_settings(client):
    r = client.get(ENABLED)
    assert r.status_code == 200
    assert r.json() == {"enabled": False}


def test_enabled_true_with_settings(google_settings, client):
    r = client.get(ENABLED)
    assert r.status_code == 200
    assert r.json() == {"enabled": True}  # 설정 값(client_id 등)은 알려 주지 않음
    assert FAKE_GOOGLE_CLIENT_SECRET not in r.text
    assert FAKE_GOOGLE_CLIENT_ID not in r.text


# ---------- start: 꺼져 있을 때 ----------


def test_start_404_without_settings(client):
    r = _start(client, "1")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}  # 없는 주소와 같은 모양
    assert _oauth_cookie_header(r) is None


# ---------- start: 구글 주소 ----------


def test_start_redirects_to_google(google_settings, client):
    r = _start(client)
    assert r.status_code == 302
    location = urlsplit(r.headers["location"])
    assert (location.scheme, location.netloc, location.path) == ("https", "accounts.google.com", "/o/oauth2/v2/auth")
    assert r.headers["cache-control"] == "no-store"


def test_start_url_has_exactly_the_designed_values(google_settings, client):
    """작업지시서 3-4의 값 9개뿐 (다른 값, 특히 client_secret 은 없음)"""
    q = _query(_start(client))
    assert set(q) == {
        "client_id", "redirect_uri", "response_type", "scope", "state",
        "code_challenge", "code_challenge_method", "nonce", "prompt",
    }
    assert q["client_id"] == FAKE_GOOGLE_CLIENT_ID
    assert q["redirect_uri"] == FAKE_GOOGLE_REDIRECT_URI
    assert q["response_type"] == "code"
    assert q["scope"] == "openid profile"  # 이메일은 요청하지 않음
    assert q["code_challenge_method"] == "S256"
    assert q["prompt"] == "select_account"


def test_start_never_sends_secret_or_email(google_settings, client):
    r = _start(client)
    whole = r.headers["location"] + " ".join(r.headers.get_list("set-cookie")) + r.text
    assert FAKE_GOOGLE_CLIENT_SECRET not in whole
    assert "email" not in r.headers["location"]


def test_cookie_values_match_url(google_settings, client):
    """주소의 state·nonce = 쿠키의 값, 주소의 code_challenge = 쿠키의 verifier 를 S256 한 값"""
    r = _start(client)
    q = _query(r)
    saved = OAuthStart.from_cookie(_cookie_value(_oauth_cookie_header(r)))
    assert saved is not None
    assert q["state"] == saved.state
    assert q["nonce"] == saved.nonce
    assert q["code_challenge"] == code_challenge_s256(saved.code_verifier)
    # code_verifier 원래 값은 주소(구글)로 보내지 않는다 (나중에 서버끼리만)
    assert saved.code_verifier not in r.headers["location"]


def test_each_start_makes_new_values(google_settings, client):
    first = OAuthStart.from_cookie(_cookie_value(_oauth_cookie_header(_start(client))))
    second = OAuthStart.from_cookie(_cookie_value(_oauth_cookie_header(_start(client))))
    assert first.state != second.state
    assert first.code_verifier != second.code_verifier
    assert first.nonce != second.nonce


def test_start_does_not_log_in_or_touch_db(google_settings, auth_client, auth_db_factory):
    """시작만 해서는 회원·세션·구글 연결이 생기지 않고, 세션 쿠키도 없다"""
    r = _start(auth_client, "1")
    assert all(not h.startswith("readable_session=") for h in r.headers.get_list("set-cookie"))
    with auth_db_factory() as db:
        for model in (User, UserSession, OAuthAccount):
            assert db.scalar(select(func.count()).select_from(model)) == 0


# ---------- start: 임시 쿠키 옵션 ----------


def test_oauth_cookie_options(google_settings, client):
    header = _oauth_cookie_header(_start(client))
    assert header is not None
    attrs = [a.strip().lower() for a in header.split(";")[1:]]
    assert "httponly" in attrs
    assert "samesite=lax" in attrs
    assert "path=/api/auth/google" in attrs
    assert "max-age=600" in attrs
    assert "secure" not in attrs  # 기본 COOKIE_SECURE=false (내 PC http)


def test_oauth_cookie_secure_follows_setting(google_settings, client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    header = _oauth_cookie_header(_start(client))
    assert "secure" in [a.strip().lower() for a in header.split(";")[1:]]


# ---------- start: remember ----------


@pytest.mark.parametrize(("remember", "expected"), [("1", True), ("0", False), (None, False)])
def test_remember_saved_in_cookie(google_settings, client, remember, expected):
    """remember=1 → 14일 유지 / 0 또는 없음 → 유지 안 함. 값은 임시 쿠키에 담아 두었다가 callback 에서 쓴다"""
    r = _start(client, remember)
    assert r.status_code == 302
    assert OAuthStart.from_cookie(_cookie_value(_oauth_cookie_header(r))).remember is expected


@pytest.mark.parametrize("remember", ["2", "true", "yes", "", " 1", "01", "-1"])
def test_wrong_remember_goes_back_failed(google_settings, client, remember):
    """0·1이 아니면 구글로 보내지 않고 화면으로 실패 (결정기록 11/25 Q5). 임시 쿠키도 만들지 않음"""
    r = _start(client, remember)
    assert r.status_code == 302
    assert r.headers["location"] == "/?google=failed"
    assert _oauth_cookie_header(r) is None


# ---------- 계산 함수 ----------


def test_code_challenge_matches_rfc7636_example():
    """PKCE 규격 문서(RFC 7636 부록 B)의 예시 값과 똑같이 계산되는지"""
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert code_challenge_s256(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_code_challenge_is_base64url_sha256_without_padding():
    verifier = new_oauth_start(False).code_verifier
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    challenge = code_challenge_s256(verifier)
    assert challenge == expected
    assert "=" not in challenge and "+" not in challenge and "/" not in challenge


def test_new_values_follow_pkce_rules():
    start = new_oauth_start(True)
    assert is_valid_code_verifier(start.code_verifier)  # 43~128자, 허용 글자만
    assert len(start.state) >= 43 and len(start.nonce) >= 43  # 32바이트 무작위
    assert "." not in start.state + start.code_verifier + start.nonce  # 쿠키 구분자와 겹치지 않음


@pytest.mark.parametrize(
    "verifier, ok",
    [("a" * 42, False), ("a" * 43, True), ("a" * 128, True), ("a" * 129, False), ("a" * 42 + "!", False)],
)
def test_code_verifier_rules(verifier, ok):
    assert is_valid_code_verifier(verifier) is ok


def test_cookie_round_trip():
    start = new_oauth_start(True)
    assert OAuthStart.from_cookie(start.to_cookie()) == start


@pytest.mark.parametrize(
    "value",
    [None, "", "a.b.c", "s." + "v" * 43 + ".n.2", "s." + "v" * 43 + ".n.1.extra", ".".join(["", "v" * 43, "n", "1"]),
     ".".join(["s", "short", "n", "1"]), ".".join(["s", "v" * 43, "", "0"])],
)
def test_broken_cookie_is_rejected(value):
    """모양이 틀린 임시 쿠키는 None (callback 에서 실패 처리)"""
    assert OAuthStart.from_cookie(value) is None


def test_oauth_values_not_in_repr():
    """실수로 출력해도 state·verifier·nonce 가 보이지 않는다"""
    start = new_oauth_start(False)
    text = repr(start)
    assert start.state not in text and start.code_verifier not in text and start.nonce not in text


# ---------- 기존 동작 ----------


def test_google_routes_listed_in_docs(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/auth/google/enabled" in paths
    assert "/api/auth/google/start" in paths


def test_get_requests_pass_origin_check(google_settings, client):
    """GET 은 출처 검사 대상이 아니다 (다른 Origin 이 붙어도 403 이 아님)"""
    r = client.get(START, params={"remember": "0"}, headers={"Origin": "https://evil.example"}, follow_redirects=False)
    assert r.status_code == 302
