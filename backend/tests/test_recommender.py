"""추천 모듈(app/recommender.py) 준비 작업 테스트

- filter_candidates(): Mock과 나중의 AI가 함께 쓰는 거르기 규칙
- RECOMMENDER 설정과 '서버 시작 때 한 번만 만들기'
- 추천기가 준 reason 사용
- holdings.isbn13 인덱스
"""
import pytest
from sqlalchemy import inspect

from app.main import app
from app.recommender import (
    MockRecommender,
    Recommendation,
    build_recommender,
    filter_candidates,
    genre_to_kdc_prefix,
    get_recommender,
)

B1, B2, B3, B4, B5 = (f"979000000000{i}" for i in range(1, 6))
NOT_IN_DB = "9790000000099"


# ---------- filter_candidates ----------

def test_filter_전체후보(db):
    # 4번(인기)과 5번(소장 없음)이 빠진다
    assert filter_candidates(db, None, None, None) == [B1, B2, B3]


def test_filter_주어진_후보_순서유지(db):
    # AI가 준 순서를 그대로 유지하고, 규칙에 걸리는 책과 DB에 없는 책은 뺀다
    given = [B3, B5, NOT_IN_DB, B4, B1]
    assert filter_candidates(db, given, None, None) == [B3, B1]


def test_filter_빈_후보(db):
    assert filter_candidates(db, [], None, None) == []


def test_filter_장르와_도서관(db):
    assert filter_candidates(db, None, "문학", None) == [B1]
    assert filter_candidates(db, None, None, ["SAMPLE002"]) == [B1, B3]
    assert filter_candidates(db, None, "없는장르", None) == []


@pytest.mark.parametrize("alias", ["소설", "시", "에세이", "수필", " 소설 "])
def test_장르_별칭은_문학(db, alias):
    # 문학의 하위 장르 이름(별칭)도 문학(8)으로 바뀌고, 결과도 "문학"과 같아야 한다
    assert genre_to_kdc_prefix(alias) == "8"
    assert filter_candidates(db, None, alias, None) == [B1]


# ---------- RECOMMENDER 설정 ----------

def test_build_mock():
    assert isinstance(build_recommender("mock"), MockRecommender)
    assert isinstance(build_recommender(" MOCK "), MockRecommender)  # 공백·대소문자 허용


def test_build_모르는_이름이면_에러():
    with pytest.raises(ValueError):
        build_recommender("azure-없음")


def test_추천기는_서버시작때_한번만(client):
    first = app.state.recommender
    assert isinstance(first, MockRecommender)
    client.post("/api/recommend", json={"query": "a"})
    client.post("/api/recommend", json={"query": "b"})
    assert app.state.recommender is first  # 요청이 와도 새로 만들지 않음


# ---------- reason ----------

class FakeRecommender:
    """AI 추천기 흉내: 이유를 주는 책, 안 주는 책, DB에 없는 책을 섞어서 반환"""

    def recommend(self, db, query, genre, lib_codes, top_k, *, context=None):  # L4 1단계 허락(11/26)
        return [
            Recommendation(isbn13=B2, score=0.9, reason="AI가 준 이유"),
            Recommendation(isbn13=NOT_IN_DB, score=0.8, reason="DB에 없는 책"),
            Recommendation(isbn13=B1, score=0.7),
        ]


def test_reason_있으면_사용_없으면_기본문장(client):
    app.dependency_overrides[get_recommender] = lambda: FakeRecommender()
    r = client.post("/api/recommend", json={"query": "모험"})
    books = r.json()["books"]

    assert [b["isbn13"] for b in books] == [B2, B1]  # DB에 없는 책은 건너뜀
    assert books[0]["reason"] == "AI가 준 이유"
    assert books[1]["reason"].startswith("[샘플] '모험'")  # 기본 문장
    # 응답 형식은 그대로
    for b in books:
        assert set(b) == {"isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"}  # L9: hashtags · L9.1: cover_url · L9.3: reason_detail 추가


# ---------- 인덱스 ----------

def test_holdings_isbn13_인덱스(db):
    indexes = inspect(db.get_bind()).get_indexes("holdings")
    assert any(ix["column_names"] == ["isbn13"] for ix in indexes)
