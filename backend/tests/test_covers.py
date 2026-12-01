"""책 표지 주소 정리 (L9.1 2단계, 결정기록 L9.1 ①)

- clean_cover_url: https 그대로 · http → https · 허용 밖 호스트 → None · 빈 값 → None · javascript: 등 → None
- API: 추천 · 상세 응답의 cover_url 칸, [샘플] 책은 null, 기존 칸 · 순서 그대로, DB 값은 바꾸지 않음
"""
import pytest

from app.covers import ALLOWED_COVER_HOSTS, clean_cover_url
from app.models import Book
from tests.conftest import _client_with, _make_session_factory
from tests.test_realdata_recommend import FANTASY_SF, Books

ALADIN = "https://image.aladin.co.kr/product/25495/5/cover/k612633028_1.jpg"  # 작업지시서 예시 주소
SAMPLE_ISBN = "9790000000001"
RECOMMEND_OLD_KEYS = ["isbn13", "title", "score", "reason", "holdings", "hashtags"]
DETAIL_OLD_KEYS = ["isbn13", "title", "authors", "publisher", "description", "holdings"]


# ---------- 주소 정리 규칙 ----------


def test_허용_호스트는_딱_4곳():
    assert ALLOWED_COVER_HOSTS == {
        "image.aladin.co.kr", "bookthumb-phinf.pstatic.net", "shopping-phinf.pstatic.net", "image.yes24.com",
    }


def test_https는_그대로():
    assert clean_cover_url(ALADIN) == ALADIN


def test_http는_https로():
    assert clean_cover_url(ALADIN.replace("https://", "http://")) == ALADIN


@pytest.mark.parametrize("host", sorted(ALLOWED_COVER_HOSTS))
def test_허용_호스트_4곳_모두_통과(host):
    assert clean_cover_url(f"http://{host}/a/b.jpg") == f"https://{host}/a/b.jpg"


def test_쿼리는_남기고_샵_뒤는_버림():
    url = "http://bookthumb-phinf.pstatic.net/cover/1.jpg?type=m1&udate=2020"
    assert clean_cover_url(url + "#x") == "https://bookthumb-phinf.pstatic.net/cover/1.jpg?type=m1&udate=2020"


def test_앞뒤_공백과_대문자_호스트는_정리():
    assert clean_cover_url("  HTTP://Image.Aladin.co.kr/a.jpg \n") == "https://image.aladin.co.kr/a.jpg"


@pytest.mark.parametrize("raw", [
    "https://evil.example.com/a.jpg",           # 허용 밖 호스트
    "https://image.aladin.co.kr.evil.com/a.jpg",  # 허용 호스트로 시작만 하는 다른 호스트
    "https://evilimage.aladin.co.kr/a.jpg",       # 허용 호스트로 끝나기만 하는 다른 호스트
    "https://aladin.co.kr/a.jpg",                 # 상위 호스트
])
def test_허용_밖_호스트는_None(raw):
    assert clean_cover_url(raw) is None


@pytest.mark.parametrize("raw", [None, "", "   ", "\t\n"])
def test_빈_값은_None(raw):
    assert clean_cover_url(raw) is None


@pytest.mark.parametrize("raw", [
    "javascript:alert(1)",
    "JAVASCRIPT://image.aladin.co.kr/%0aalert(1)",
    "data:image/png;base64,AAAA",
    "ftp://image.aladin.co.kr/a.jpg",
    "//image.aladin.co.kr/a.jpg",                    # 스킴 없음
    "image.aladin.co.kr/a.jpg",                      # 스킴 없음
    "https://user:pw@image.aladin.co.kr/a.jpg",      # 아이디@
    "https://evil.com@image.aladin.co.kr/a.jpg",     # 아이디@ (호스트 속이기)
    "https://image.aladin.co.kr:8080/a.jpg",         # 포트
    "https://image.aladin.co.kr:abc/a.jpg",          # 이상한 포트
    "https://image.aladin.co.kr",                    # 그림 경로 없음
    "https://image.aladin.co.kr/",                   # 그림 경로 없음
    'https://image.aladin.co.kr/a.jpg" onerror="x',  # 따옴표
    "https://image.aladin.co.kr/a b.jpg",            # 가운데 공백
    "https://image.aladin.co.kr/a\nb.jpg",           # 줄바꿈
    "https://image.aladin.co.kr\\@evil.com/a.jpg",   # 역슬래시
    "https://image.aladin.co.kr/" + "a" * 500,       # 너무 긴 주소
    "아무 글자",
])
def test_이상한_값은_None(raw):
    assert clean_cover_url(raw) is None


# ---------- API ----------


@pytest.fixture
def covered():
    """[샘플] 책 + 실데이터 LOW 책 4권 (https · http · 허용 밖 호스트 · 표지 없음)"""
    factory = _make_session_factory(with_sample=True)
    with factory() as s:
        b = Books(s)
        isbns = {name: b.add([FANTASY_SF], score) for name, score in
                 [("https", 0.9), ("http", 0.8), ("evil", 0.7), ("none", 0.6)]}
        raw = {"https": ALADIN, "http": ALADIN.replace("https://", "http://"),
               "evil": "https://evil.example.com/a.jpg", "none": None}
        for name, isbn13 in isbns.items():
            s.get(Book, isbn13).cover_image_url = raw[name]
        s.commit()
    return factory, isbns, raw


def _call(factory, monkeypatch, recommender: str, method: str, path: str, body: dict | None = None):
    monkeypatch.setenv("RECOMMENDER", recommender)
    gen = _client_with(factory)
    client = next(gen)
    try:
        r = client.post(path, json=body) if method == "POST" else client.get(path)
    finally:
        next(gen, None)
    assert r.status_code == 200
    return r.json()


def test_추천_응답에_정리된_표지_주소(covered, monkeypatch):
    factory, isbns, _ = covered
    books = _call(factory, monkeypatch, "ml_mock", "POST", "/api/recommend",
                  {"preferences": {"genres": [FANTASY_SF]}})["books"]
    by_isbn = {b["isbn13"]: b["cover_url"] for b in books}
    assert by_isbn[isbns["https"]] == ALADIN
    assert by_isbn[isbns["http"]] == ALADIN  # http → https
    assert by_isbn[isbns["evil"]] is None    # 허용 밖 호스트
    assert by_isbn[isbns["none"]] is None    # 빈 값
    for b in books:
        assert list(b) == RECOMMEND_OLD_KEYS + ["cover_url", "reason_detail"]  # 기존 칸 · 순서 그대로, 새 칸은 맨 끝 (L9.3: reason_detail)


def test_기본_mock_샘플_책은_null(covered, monkeypatch):
    factory, _, _ = covered
    books = _call(factory, monkeypatch, "mock", "POST", "/api/recommend", {"query": "모험"})["books"]
    assert books
    assert all(b["title"].startswith("[샘플]") and b["cover_url"] is None for b in books)
    assert all(list(b) == RECOMMEND_OLD_KEYS + ["cover_url", "reason_detail"] for b in books)  # L9.3: reason_detail 맨 끝


@pytest.mark.parametrize("name, expected", [("https", ALADIN), ("http", ALADIN), ("evil", None), ("none", None)])
def test_상세_응답에_정리된_표지_주소(covered, monkeypatch, name, expected):
    factory, isbns, _ = covered
    body = _call(factory, monkeypatch, "mock", "GET", f"/api/books/{isbns[name]}")
    assert body["cover_url"] == expected
    assert list(body) == DETAIL_OLD_KEYS + ["cover_url"]


def test_상세_샘플_책은_null(covered, monkeypatch):
    factory, _, _ = covered
    body = _call(factory, monkeypatch, "mock", "GET", f"/api/books/{SAMPLE_ISBN}")
    assert body["cover_url"] is None
    assert list(body) == DETAIL_OLD_KEYS + ["cover_url"]


def test_DB_값은_바꾸지_않음(covered, monkeypatch):
    """응답에서만 정리하고, DB 의 원본 주소(http · 허용 밖)는 그대로 둔다"""
    factory, isbns, raw = covered
    _call(factory, monkeypatch, "ml_mock", "POST", "/api/recommend", {"preferences": {"genres": [FANTASY_SF]}})
    for name in isbns:
        _call(factory, monkeypatch, "mock", "GET", f"/api/books/{isbns[name]}")
    with factory() as s:
        assert {name: s.get(Book, isbn13).cover_image_url for name, isbn13 in isbns.items()} == raw
