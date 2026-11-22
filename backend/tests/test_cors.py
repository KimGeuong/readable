"""CORS 설정 테스트

- 허용 주소(http://localhost:5173)에서 온 요청에만 허락 헤더가 붙는지
- GET, POST 만 허용되는지 (PUT, DELETE 는 거절)
- CORS_ALLOW_ORIGINS 설정 읽기 (기본값, 여러 개, '*' 금지)
"""
import pytest

from app.config import get_cors_origins

ALLOWED = "http://localhost:5173"
OTHER = "http://evil.example.com"


def preflight(client, origin, method):
    """브라우저가 POST 전에 먼저 보내는 '물어보기' 요청(OPTIONS)을 흉내"""
    return client.options(
        "/api/recommend",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        },
    )


# ---------- 실제 요청 ----------

def test_허용주소_GET에는_허락헤더(client):
    r = client.get("/api/libraries", headers={"Origin": ALLOWED})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == ALLOWED


def test_허용주소_POST에는_허락헤더(client):
    r = client.post("/api/recommend", json={"query": "모험"}, headers={"Origin": ALLOWED})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == ALLOWED


def test_다른주소에는_허락헤더_없음(client):
    # 서버는 응답하지만 허락 헤더가 없어서, 브라우저가 화면 코드에 결과를 넘겨주지 않는다
    r = client.get("/api/libraries", headers={"Origin": OTHER})
    assert "access-control-allow-origin" not in r.headers


def test_127주소도_다른주소로_취급(client):
    # 브라우저는 localhost 와 127.0.0.1 을 다른 주소로 본다
    r = client.get("/api/libraries", headers={"Origin": "http://127.0.0.1:5173"})
    assert "access-control-allow-origin" not in r.headers


# ---------- 사전 요청 (preflight) ----------

def test_preflight_허용주소_POST_허락(client):
    r = preflight(client, ALLOWED, "POST")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == ALLOWED
    allowed_methods = r.headers["access-control-allow-methods"]
    assert "GET" in allowed_methods and "POST" in allowed_methods
    assert "PUT" not in allowed_methods and "DELETE" not in allowed_methods


@pytest.mark.parametrize("method", ["PUT", "DELETE", "PATCH"])
def test_preflight_GET_POST_말고는_거절(client, method):
    r = preflight(client, ALLOWED, method)
    assert r.status_code == 400


def test_preflight_다른주소_거절(client):
    r = preflight(client, OTHER, "POST")
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers


# ---------- 설정 읽기 ----------

def test_설정없으면_기본값(monkeypatch):
    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)
    assert get_cors_origins() == ["http://localhost:5173"]


def test_빈값이면_기본값(monkeypatch):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "  ")
    assert get_cors_origins() == ["http://localhost:5173"]


def test_여러주소_공백과_끝슬래시_정리(monkeypatch):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", " https://readable.example.com/ , http://localhost:5173 ")
    assert get_cors_origins() == ["https://readable.example.com", "http://localhost:5173"]


def test_별표는_금지(monkeypatch):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*")
    with pytest.raises(ValueError):
        get_cors_origins()
