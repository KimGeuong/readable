"""책 상세 API"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import crud
from app.db import get_db
from app.schemas import BookDetail, ErrorResponse

router = APIRouter(prefix="/api")


@router.get(
    "/books/{isbn13}",
    response_model=BookDetail,
    # /docs 설명서에 "404일 때는 이런 모양으로 응답한다"고 표시
    responses={
        404: {
            "model": ErrorResponse,
            "description": "해당 ISBN의 책이 없음",
            "content": {"application/json": {"example": {"detail": "책을 찾을 수 없습니다"}}},
        }
    },
)
def get_book(isbn13: str, db: Session = Depends(get_db)):
    book = crud.get_book(db, isbn13)
    if book is None:
        # 없는 책이면 404 (Not Found)
        raise HTTPException(status_code=404, detail="책을 찾을 수 없습니다")
    return BookDetail(
        isbn13=book.isbn13,
        title=book.title,
        authors=book.authors,
        publisher=book.publisher,
        description=book.description,
        holdings=crud.get_holdings(db, [isbn13])[isbn13],
    )
