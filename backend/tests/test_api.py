"""1단계 API가 약속한 형식대로 응답하는지 확인하는 테스트"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_recommend_형식():
    r = client.post("/api/recommend", json={"query": "모험 이야기", "top_k": 2})
    assert r.status_code == 200
    books = r.json()["books"]
    assert len(books) == 2
    for b in books:
        assert set(b) == {"isbn13", "title", "score", "reason", "holdings"}
        for h in b["holdings"]:
            assert set(h) == {"lib_code", "homepage"}


def test_recommend_query_없으면_422():
    r = client.post("/api/recommend", json={})
    assert r.status_code == 422


def test_book_있음():
    r = client.get("/api/books/9790000000001")
    assert r.status_code == 200
    assert r.json()["holdings"]


def test_book_없으면_404():
    r = client.get("/api/books/0000000000000")
    assert r.status_code == 404


def test_docs에_404_표시():
    spec = client.get("/openapi.json").json()
    assert "404" in spec["paths"]["/api/books/{isbn13}"]["get"]["responses"]


def test_libraries():
    r = client.get("/api/libraries")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
