"""로그인 L1 6단계: 요청 출처 검사(Origin) + 쿠키 Secure 설정(COOKIE_SECURE)

테스트에서 허용 주소는 conftest.py 가 정한 http://localhost:5173 하나다.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import get_cookie_secure
from app.main import app
from app.models import User, UserSession
from app.origin_check import is_protected_path

ALLOWED = "http://localhost:5173"
FORBIDDEN = {"detail": "허용되지 않은 요청이에요"}
SIGNUP = {"login_id": "reader01", "password": "correct-horse", "nickname": "책벌레"}
LOGIN = {"login_id": "reader01", "password": "correct-horse"}


def _count(factory, model) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(model))


# ---------- 어느 주소를 검사하나 ----------


@pytest.mark.parametrize(
    "path, protected",
    [
        ("/api/auth/signup", True),
        ("/api/auth/login", True),
        ("/api/auth/logout", True),
        ("/api/bookshelf", True),
        ("/api/bookshelf/9790000000001", True),
        ("/api/bookshelfx", False),  # 이름만 비슷한 다른 주소
        ("/api/feedback", True),  # L11.2 추천 반응
        ("/api/feedback/9790000000001", True),
        ("/api/feedbackx", False),  # L11.2: 이름만 비슷한 다른 주소
        ("/api/saved-preferences", True),  # L11.4 저장한 취향
        ("/api/saved-preferences/", True),
        ("/api/saved-preferencesx", False),  # L11.4: 이름만 비슷한 다른 주소
        ("/api/preferences/clarify", False),  # L11.4: 기존 추가 질문 API 는 그대로 검사 안 함
        ("/api/auth", False),
        ("/api/recommend", False),
        ("/api/books/9790000000001", False),
        ("/api/libraries", False),
        ("/health", False),
    ],
)
def test_protected_paths(path, protected):
    assert is_protected_path(path) is protected


# ---------- 허용 안 된 출처 → 403 ----------


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example.com",  # 다른 사이트
        "http://127.0.0.1:8000",  # Swagger(/docs) 화면 = 403이 정상
        "http://127.0.0.1:5173",  # 같은 PC라도 목록과 글자가 다르면 안 됨
        "http://localhost:5174",  # 포트가 다름
        "http://localhost:4173",  # vite preview (필요하면 .env 에 추가, 결정기록 질문 6)
        "https://localhost:5173",  # http/https 다름
        "null",  # 출처를 숨긴 요청 (샌드박스 iframe 등)
    ],
)
def test_signup_from_other_origin_403(auth_client, auth_db_factory, origin):
    r = auth_client.post("/api/auth/signup", json=SIGNUP, headers={"Origin": origin})
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    assert "set-cookie" not in r.headers
    assert _count(auth_db_factory, User) == 0  # 라우터까지 가지 않아 가입되지 않음


def test_login_from_other_origin_403(auth_client):
    auth_client.post("/api/auth/signup", json=SIGNUP)
    auth_client.cookies.clear()
    r = auth_client.post("/api/auth/login", json=LOGIN, headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    assert "set-cookie" not in r.headers


def test_logout_from_other_origin_cannot_log_you_out(auth_client, auth_db_factory):
    """나쁜 사이트가 몰래 로그아웃 요청을 보내도 세션은 그대로"""
    auth_client.post("/api/auth/signup", json=SIGNUP)
    r = auth_client.post("/api/auth/logout", headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403
    assert _count(auth_db_factory, UserSession) == 1
    assert auth_client.get("/api/auth/me").json()["user"] is not None


@pytest.mark.parametrize("method", ["post", "delete"])
def test_bookshelf_from_other_origin_403(auth_client, method):
    """책장 API(7단계)도 미리 보호된다: 주소가 아직 없어도 라우터보다 먼저 막힘"""
    path = "/api/bookshelf" if method == "post" else "/api/bookshelf/9790000000001"
    r = getattr(auth_client, method)(path, headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403
    assert r.json() == FORBIDDEN


# ---------- 통과하는 경우 ----------


def test_allowed_origin_passes(auth_client):
    headers = {"Origin": ALLOWED}  # Vite 프록시가 넘겨주는 브라우저의 Origin
    assert auth_client.post("/api/auth/signup", json=SIGNUP, headers=headers).status_code == 201
    assert auth_client.post("/api/auth/logout", headers=headers).status_code == 204
    assert auth_client.post("/api/auth/login", json=LOGIN, headers=headers).status_code == 200


def test_no_origin_passes(auth_client):
    """Origin 이 없는 요청(테스트 도구·서버끼리 호출)은 통과"""
    assert auth_client.post("/api/auth/signup", json=SIGNUP).status_code == 201


def test_get_is_not_checked(auth_client):
    r = auth_client.get("/api/auth/me", headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 200
    assert r.json() == {"user": None}


def test_existing_apis_are_not_checked(auth_client):
    """기존 API는 출처 검사 대상이 아니다 (응답은 그대로, 브라우저 차단은 기존 CORS가 담당)"""
    evil = {"Origin": "https://evil.example.com"}
    assert auth_client.post("/api/recommend", json={"query": "모험"}, headers=evil).status_code == 200
    assert auth_client.get("/api/books/9790000000001", headers=evil).status_code == 200
    assert auth_client.get("/api/libraries", headers=evil).status_code == 200


def test_cors_settings_unchanged(auth_client):
    """CORS 는 그대로: 쿠키를 붙인 다른 주소 요청은 허락하지 않음(allow_credentials=False), DELETE 도 허용 목록에 없음"""
    r = auth_client.options(
        "/api/auth/login",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST"},
    )
    assert r.headers.get("access-control-allow-origin") == ALLOWED
    assert "access-control-allow-credentials" not in r.headers
    assert "DELETE" not in r.headers.get("access-control-allow-methods", "")


# ---------- COOKIE_SECURE ----------


def _signup_cookie(client) -> str:
    r = client.post("/api/auth/signup", json=SIGNUP)
    [header] = r.headers.get_list("set-cookie")
    return header


def test_cookie_not_secure_by_default(auth_client):
    assert "Secure" not in _signup_cookie(auth_client)


def test_cookie_secure_when_true(auth_client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    header = _signup_cookie(auth_client)
    assert "Secure" in header
    assert "HttpOnly" in header and "SameSite=lax" in header  # 다른 옵션은 그대로


def test_logout_cookie_also_secure_when_true(auth_client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    r = auth_client.post("/api/auth/logout")
    [header] = r.headers.get_list("set-cookie")
    assert "Secure" in header  # 지우라는 쿠키도 만든 쿠키와 같은 옵션이어야 브라우저가 지움


@pytest.mark.parametrize(
    "value, expected",
    [(None, False), ("", False), ("false", False), ("true", True), ("TRUE", True), (" true ", True), ("False", False)],
)
def test_get_cookie_secure_values(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("COOKIE_SECURE", raising=False)
    else:
        monkeypatch.setenv("COOKIE_SECURE", value)
    assert get_cookie_secure() is expected


@pytest.mark.parametrize("typo", ["yes", "1", "ture", "on"])
def test_cookie_secure_typo_stops_server_start(monkeypatch, typo):
    """오타가 있으면 조용히 false 로 돌지 않고, 서버가 켜질 때 바로 멈춘다"""
    monkeypatch.setenv("COOKIE_SECURE", typo)
    with pytest.raises(ValueError):
        get_cookie_secure()
    with pytest.raises(ValueError):
        with TestClient(app):  # 서버 시작(lifespan) 실행
            pass
