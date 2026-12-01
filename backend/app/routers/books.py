"""책 상세 API"""
import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import crud
from app.covers import clean_cover_url
from app.db import get_db
from app.schemas import BookDetail, ErrorResponse

router = APIRouter(prefix="/api")

NOT_FOUND_DETAIL = "책을 찾을 수 없습니다"

# ISBN 형식 (백엔드 보완 B3): 0~9 숫자 정확히 13개
#   - isdigit() 나 \d 를 쓰지 않는 이유: 아랍 숫자(١٢٣)·전각 숫자(１２３)도 "숫자"로 인정해 버림
ISBN13_PATTERN = re.compile(r"[0-9]{13}")


def is_isbn13(value: str) -> bool:
    """13자리 숫자(0~9)인지"""
    return ISBN13_PATTERN.fullmatch(value) is not None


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
    # 형식이 틀린 ISBN은 DB를 찾지 않고 바로 404 (422가 아닌 이유: 상세 화면이 404를 "책 정보를 찾을 수 없어요"로 안내)
    if not is_isbn13(isbn13):
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    book = crud.get_book(db, isbn13)
    if book is None:
        # 없는 책이면 404 (Not Found)
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    return BookDetail(
        isbn13=book.isbn13,
        title=book.title,
        authors=book.authors,
        publisher=book.publisher,
        description=book.description,
        holdings=crud.get_holdings(db, [isbn13])[isbn13],
        cover_url=clean_cover_url(book.cover_image_url),  # L9.1: DB 원본을 정리해서 (못 쓰면 None)
    )
