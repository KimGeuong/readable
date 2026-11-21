"""DB에서 데이터를 읽어오는 함수 모음.

router(주소 처리)가 SQL/ORM 세부사항을 몰라도 되도록, DB 조회는 모두 여기서 한다.
CRUD = Create(생성) / Read(조회) / Update(수정) / Delete(삭제)의 앞글자.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas
from app.models import Book, Holding, Library


def get_book(db: Session, isbn13: str) -> Book | None:
    """ISBN으로 책 한 권 찾기 (없으면 None)"""
    return db.get(Book, isbn13)


def get_books(db: Session, isbns: list[str]) -> dict[str, Book]:
    """여러 ISBN의 책을 한 번에 조회 → {isbn13: Book}"""
    if not isbns:
        return {}
    rows = db.scalars(select(Book).where(Book.isbn13.in_(isbns)))
    return {book.isbn13: book for book in rows}


def get_holdings(
    db: Session, isbns: list[str], lib_codes: list[str] | None = None
) -> dict[str, list[schemas.Holding]]:
    """여러 책의 소장 도서관 목록을 한 번에 조회 → {isbn13: [Holding, ...]}

    lib_codes가 주어지면 그 도서관들의 소장 정보만 남긴다.
    """
    result: dict[str, list[schemas.Holding]] = {isbn: [] for isbn in isbns}
    if not isbns:
        return result

    # holdings 표와 libraries 표를 합쳐서(join) 도서관 홈페이지까지 함께 가져온다
    stmt = (
        select(Holding.isbn13, Holding.lib_code, Library.homepage)
        .join(Library, Library.lib_code == Holding.lib_code)
        .where(Holding.isbn13.in_(isbns))
        .order_by(Holding.lib_code)
    )
    if lib_codes:
        stmt = stmt.where(Holding.lib_code.in_(lib_codes))

    for isbn13, lib_code, homepage in db.execute(stmt):
        result[isbn13].append(schemas.Holding(lib_code=lib_code, homepage=homepage))
    return result


def list_libraries(db: Session) -> list[Library]:
    """도서관 전체 목록 (없으면 빈 리스트)"""
    return list(db.scalars(select(Library).order_by(Library.lib_code)))
