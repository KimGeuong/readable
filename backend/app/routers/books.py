"""책 상세 API"""
from fastapi import APIRouter, HTTPException

from app import mock_data
from app.schemas import BookDetail, Holding

router = APIRouter(prefix="/api")


def get_holdings(isbn13: str) -> list[Holding]:
    """이 책을 가진 도서관 목록 (도서관 홈페이지 주소 포함)"""
    homepages = {lib["lib_code"]: lib["homepage"] for lib in mock_data.LIBRARIES}
    return [
        Holding(lib_code=lib_code, homepage=homepages.get(lib_code, ""))
        for lib_code, isbn in mock_data.HOLDINGS
        if isbn == isbn13
    ]


@router.get("/books/{isbn13}", response_model=BookDetail)
def get_book(isbn13: str):
    book = next((b for b in mock_data.BOOKS if b["isbn13"] == isbn13), None)
    if book is None:
        # 없는 책이면 404 (Not Found)
        raise HTTPException(status_code=404, detail="책을 찾을 수 없습니다")
    return BookDetail(**book, holdings=get_holdings(isbn13))
