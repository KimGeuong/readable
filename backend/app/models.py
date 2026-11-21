"""DB 표(테이블) 4개를 파이썬 클래스로 정의한 파일.

클래스 하나 = 표 하나, 속성 하나 = 칸(컬럼) 하나.
"""
from datetime import date

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Library(Base):
    """도서관 정보"""
    __tablename__ = "libraries"

    lib_code: Mapped[str] = mapped_column(String(20), primary_key=True)  # 도서관 코드 (고유)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300), default="")
    homepage: Mapped[str] = mapped_column(String(300), default="")


class Book(Base):
    """책 정보"""
    __tablename__ = "books"

    isbn13: Mapped[str] = mapped_column(String(13), primary_key=True)  # 13자리 ISBN (고유)
    title: Mapped[str] = mapped_column(String(500))
    authors: Mapped[str] = mapped_column(String(500), default="")
    publisher: Mapped[str] = mapped_column(String(200), default="")
    kdc: Mapped[str] = mapped_column(String(20), default="")  # 한국십진분류 (장르 필터에 사용)
    description: Mapped[str] = mapped_column(Text, default="")


class Holding(Base):
    """어느 도서관이 어떤 책을 가지고 있는지 (도서관 ↔ 책 연결 표)"""
    __tablename__ = "holdings"

    # (도서관, 책) 쌍이 한 줄을 구분하는 기준 = 복합 기본키
    lib_code: Mapped[str] = mapped_column(ForeignKey("libraries.lib_code"), primary_key=True)
    # index=True: 기본키 순서가 (lib_code, isbn13)라서 "이 책을 가진 도서관" 찾기용 인덱스를 따로 둔다
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13"), primary_key=True, index=True)
    reg_date: Mapped[date | None] = mapped_column(default=None)  # 도서관 등록일
    shelf: Mapped[str | None] = mapped_column(String(100), default=None)  # 서가 위치


class PopularitySnapshot(Base):
    """어느 시점의 인기 대출 목록 (예: 전국 2026-10 순위)"""
    __tablename__ = "popularity_snapshots"
    # 같은 범위·기간에 같은 책이 두 번 들어가지 않게 막는다
    __table_args__ = (UniqueConstraint("scope", "period", "isbn13"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(50))   # 범위 (예: national, 지역, 도서관)
    period: Mapped[str] = mapped_column(String(20))  # 기간 (예: 2026-10)
    # 인기 책은 우리 books 표에 없을 수도 있으므로 외래키를 걸지 않는다
    isbn13: Mapped[str] = mapped_column(String(13), index=True)
    rank: Mapped[int]
    loan_count: Mapped[int | None] = mapped_column(default=None)  # 대출 횟수 (비어도 됨)
