"""추천 API

이 파일은 '연결'만 한다:
  1) 추천기(recommender.py)에게 isbn13 + 점수 목록을 받고
  2) DB(crud.py)에서 책 제목·소장 도서관을 채워서
  3) 약속한 응답 모양(schemas.py)으로 돌려준다.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import crud
from app.db import get_db
from app.models import Book
from app.recommender import Recommender, get_recommender
from app.schemas import RecommendedBook, RecommendRequest, RecommendResponse

router = APIRouter(prefix="/api")


def make_reason(query: str, book: Book) -> str:
    """[임시] 추천 이유 문장. AI가 붙으면 더 구체적인 이유로 바뀔 예정"""
    return f"[샘플] '{query}' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"


def has_text(value: str | None) -> bool:
    """글자가 실제로 있는지: None, "", 공백만("   ", 탭·줄바꿈·전각 공백) 이면 False (백엔드 보완 B2)"""
    return bool(value and value.strip())


@router.post("/recommend", response_model=RecommendResponse)
def recommend(
    req: RecommendRequest,
    db: Session = Depends(get_db),  # 요청마다 DB 세션을 자동으로 받음
    recommender: Recommender = Depends(get_recommender),  # 지금 쓸 추천기를 자동으로 받음
):
    recs = recommender.recommend(db, req.query, req.genre, req.lib_codes, req.top_k)

    isbns = [r.isbn13 for r in recs]
    books = crud.get_books(db, isbns)
    holdings = crud.get_holdings(db, isbns, req.lib_codes)

    results = []
    for r in recs:  # 추천기가 정한 순서(점수 순)를 그대로 유지
        book = books.get(r.isbn13)
        if book is None:
            continue  # 추천기가 DB에 없는 책을 주면 건너뜀 (AI 교체 대비 안전장치)
        results.append(
            RecommendedBook(
                isbn13=book.isbn13,
                title=book.title,
                score=r.score,
                # 추천기가 이유를 줬으면 그것을 글자 그대로, 없거나 공백뿐이면 기본 문장을 사용
                reason=r.reason if has_text(r.reason) else make_reason(req.query, book),
                holdings=holdings[r.isbn13],
            )
        )
    return RecommendResponse(books=results)
