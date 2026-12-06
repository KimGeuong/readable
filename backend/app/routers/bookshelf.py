"""내 책장 API (로그인 L1): 조회 · 담기 · 빼기

- 로그인해야만 쓸 수 있다 (안 하면 401 "로그인이 필요해요"). 검색·상세는 지금처럼 로그인 없이 된다.
- POST·DELETE는 요청 출처 검사(app/origin_check.py)를 먼저 통과해야 한다.
- 422는 회원가입·로그인과 같은 모양 {"detail": "입력한 내용을 확인해 주세요"} (새 API끼리 하나로)
- L11.5: 책마다 맨 끝에 cover_url (GET 목록 · POST 담기 응답 모두, 같은 모양 BookshelfBook)
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_crud, crud
from app.clock import as_utc
from app.covers import clean_cover_url
from app.db import get_db
from app.models import Book, BookshelfItem, User
from app.routers.auth import _INVALID_INPUT_RESPONSE, HideInputValidationRoute, get_current_user
from app.routers.books import NOT_FOUND_DETAIL, is_isbn13
from app.schemas import BookshelfAddRequest, BookshelfBook, BookshelfResponse, ErrorResponse

LOGIN_REQUIRED_DETAIL = "로그인이 필요해요"
BOOKSHELF_FULL_DETAIL = f"내 책장은 최대 {auth_crud.BOOKSHELF_MAX}권까지 담을 수 있어요"

router = APIRouter(prefix="/api/bookshelf", route_class=HideInputValidationRoute)

_LOGIN_REQUIRED_RESPONSE = {
    "model": ErrorResponse,
    "description": "로그인하지 않음",
    "content": {"application/json": {"example": {"detail": LOGIN_REQUIRED_DETAIL}}},
}


def require_user(user: User | None = Depends(get_current_user)) -> User:
    """로그인한 사람만 통과 (아니면 401)"""
    if user is None:
        raise HTTPException(status_code=401, detail=LOGIN_REQUIRED_DETAIL)
    return user


def _to_out(item: BookshelfItem, book: Book) -> BookshelfBook:
    return BookshelfBook(
        isbn13=book.isbn13,
        title=book.title,
        authors=book.authors,
        publisher=book.publisher,
        added_at=as_utc(item.created_at),  # SQLite 에서도 시간대(UTC)가 붙어 나가게
        cover_url=clean_cover_url(book.cover_image_url),  # L11.5: DB 원본을 정리해서 (못 쓰면 None, L9.1 과 같은 함수)
    )


@router.get("", response_model=BookshelfResponse, responses={401: _LOGIN_REQUIRED_RESPONSE})
def list_bookshelf(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """내 책장 목록 (최근에 담은 순)"""
    rows = auth_crud.list_bookshelf(db, user.id)
    return BookshelfResponse(books=[_to_out(item, book) for item, book in rows])


@router.post(
    "",
    status_code=201,
    response_model=BookshelfBook,
    responses={
        200: {"model": BookshelfBook, "description": "이미 담겨 있음 (그대로 둠)"},
        401: _LOGIN_REQUIRED_RESPONSE,
        404: {
            "model": ErrorResponse,
            "description": "ISBN 형식이 틀렸거나 없는 책",
            "content": {"application/json": {"example": {"detail": NOT_FOUND_DETAIL}}},
        },
        409: {
            "model": ErrorResponse,
            "description": "책장이 가득 참",
            "content": {"application/json": {"example": {"detail": BOOKSHELF_FULL_DETAIL}}},
        },
        422: _INVALID_INPUT_RESPONSE,
    },
)
def add_to_bookshelf(
    req: BookshelfAddRequest,
    response: Response,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """책 담기. 새로 담으면 201, 이미 있으면 200 (같은 책은 한 줄뿐)"""
    # 형식이 틀린 ISBN은 DB를 찾지 않고 404 (상세 API와 같은 규칙·같은 문장, L0 B3)
    if not is_isbn13(req.isbn13):
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    book = crud.get_book(db, req.isbn13)
    if book is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)

    existing = auth_crud.get_bookshelf_item(db, user.id, req.isbn13)
    if existing is not None:
        response.status_code = 200  # 이미 있음: 가득 찬 책장이어도 그대로 200
        return _to_out(existing, book)

    if auth_crud.count_bookshelf(db, user.id) >= auth_crud.BOOKSHELF_MAX:
        raise HTTPException(status_code=409, detail=BOOKSHELF_FULL_DETAIL)

    try:
        item = auth_crud.add_bookshelf_item(db, user.id, req.isbn13)
        db.commit()
    except IntegrityError:
        # 같은 책을 거의 동시에 두 번 담은 경우: 다른 요청이 먼저 넣었으므로 "이미 있음"
        db.rollback()
        item = auth_crud.get_bookshelf_item(db, user.id, req.isbn13)
        response.status_code = 200
    return _to_out(item, book)


@router.delete("/{isbn13}", status_code=204, responses={401: _LOGIN_REQUIRED_RESPONSE})
def remove_from_bookshelf(isbn13: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """책 빼기. 담겨 있지 않은 책(형식이 틀린 번호 포함)을 빼도 204"""
    auth_crud.remove_bookshelf_item(db, user.id, isbn13)
    db.commit()
    return Response(status_code=204)
