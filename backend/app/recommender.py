"""추천 모듈: "어떤 책을, 몇 점으로 추천할지"만 결정한다.

약속(인터페이스): recommend(...)는 [Recommendation(isbn13, score), ...] 를 점수 높은 순으로 돌려준다.
- 책 제목, 소장 도서관, 응답 모양 만들기는 router(routers/recommend.py)가 한다.
- 그래서 나중에 AI 모델로 바꿀 때는, 같은 약속을 지키는 클래스를 만들고
  get_recommender()가 그것을 돌려주게 바꾸기만 하면 된다.

지금은 MockRecommender: 규칙으로 후보를 고르고 '가짜 점수'를 매긴다.
"""
import hashlib
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Book, Holding, PopularitySnapshot


@dataclass
class Recommendation:
    """추천 결과 한 건: 책 번호와 점수만"""
    isbn13: str
    score: float


class Recommender(Protocol):
    """추천기가 지켜야 할 약속. Mock이든 AI든 이 모양의 recommend()만 있으면 된다."""

    def recommend(
        self,
        db: Session,
        query: str,
        genre: str | None,
        lib_codes: list[str] | None,
        top_k: int,
    ) -> list[Recommendation]: ...


# 장르 이름 → KDC(한국십진분류) 앞자리
GENRE_TO_KDC = {
    "총류": "0", "철학": "1", "종교": "2", "사회과학": "3", "자연과학": "4", "과학": "4",
    "기술과학": "5", "예술": "6", "언어": "7", "문학": "8", "역사": "9",
}


def genre_to_kdc_prefix(genre: str) -> str | None:
    """'문학' → '8', '81' → '81' (숫자는 그대로). 모르는 장르면 None"""
    g = genre.strip()
    if g.isdigit():
        return g
    return GENRE_TO_KDC.get(g)


def fake_score(query: str, isbn13: str) -> float:
    """[가짜 점수] 질문+ISBN으로 0.50~0.99 사이 숫자를 만든다.

    같은 질문이면 항상 같은 점수가 나오도록(테스트하기 쉽게) 해시를 사용.
    책 내용과는 아무 관계 없는 임시 점수다.
    """
    digest = hashlib.sha256(f"{query}|{isbn13}".encode("utf-8")).digest()
    return round(0.50 + (digest[0] / 255) * 0.49, 2)


class MockRecommender:
    """규칙 기반 임시 추천기

    1) 소장 중인 책만 (lib_codes가 오면 그 도서관에 있는 책만)
    2) 인기 목록(popularity_snapshots)에 있는 책은 제외 → '숨은 책' 추천
    3) genre가 오면 kdc 앞자리로 필터
    4) 가짜 점수로 정렬해서 top_k개
    """

    def recommend(self, db, query, genre, lib_codes, top_k):
        # 소장 중인 책 번호 목록 (서브쿼리: 쿼리 안에 들어가는 쿼리)
        held = select(Holding.isbn13)
        if lib_codes:
            held = held.where(Holding.lib_code.in_(lib_codes))

        # 인기 목록에 있는 책 번호 목록
        popular = select(PopularitySnapshot.isbn13)

        stmt = select(Book.isbn13).where(
            Book.isbn13.in_(held),
            Book.isbn13.not_in(popular),
        )

        if genre:
            prefix = genre_to_kdc_prefix(genre)
            if prefix is None:
                return []  # 모르는 장르 → 추천 없음
            stmt = stmt.where(Book.kdc.startswith(prefix))

        isbns = db.scalars(stmt).all()
        recs = [Recommendation(isbn13=i, score=fake_score(query, i)) for i in isbns]
        # 점수 높은 순, 점수가 같으면 ISBN 순 (항상 같은 순서가 나오게)
        recs.sort(key=lambda r: (-r.score, r.isbn13))
        return recs[:top_k]


def get_recommender() -> Recommender:
    """지금 사용할 추천기를 돌려준다. AI로 바꿀 때는 여기만 바꾼다."""
    return MockRecommender()
