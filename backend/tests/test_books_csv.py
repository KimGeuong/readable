"""L6 2단계: books 새 칸 + 책 로더(scripts.load_books_csv) 테스트

가짜 데이터: tests/fixtures/books_v3_fake.csv (가짜 ISBN 990…, 6권 = LOW 4 · HIGH 2)
실제 데이터 파일은 저장소에 넣지 않는다 (결정기록 L6 ①)
"""
import csv
import hashlib
import io
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Book, BookshelfItem, Holding, Library, User
from scripts.create_tables import add_missing_columns, create_missing_tables
from scripts.load_books_csv import (
    COLUMNS,
    MAPO_LIB_CODE,
    MAPO_LIB_NAME,
    load_rows,
    main,
    parse_books_csv,
)
from scripts.seed_sample import seed

FIXTURE = Path(__file__).parent / "fixtures" / "books_v3_fake.csv"
FAKE_TEXT = FIXTURE.read_text(encoding="utf-8")
SF_BOOK = "9900000000011"  # LOW, SF, https 표지
TWO_GENRES = "9900000000028"  # LOW, 로맨스 · SF, http 표지
NO_PUBLISHER = "9900000000035"  # LOW, 출판사 · 표지 빈 값
HIGH_BOOK = "9900000000042"  # HIGH
QUOTED = "9900000000059"  # 제목·소개에 쉼표 · 따옴표 · 줄바꿈
NEW_COLUMNS = [
    "publication_year_raw", "cover_image_url", "keywords_merged_json", "detailed_genres_json",
    "detailed_genres_original_json", "source_group", "genre_group_status", "dataset_version",
]


def _rows():
    """가짜 CSV를 dict 목록으로 (줄 하나를 고쳐 오류 파일을 만들 때)"""
    return list(csv.DictReader(io.StringIO(FAKE_TEXT, newline="")))


def _csv_text(rows) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def _with(index: int, **changes) -> str:
    """가짜 CSV에서 index 번째 책의 칸만 바꾼 글자"""
    rows = _rows()
    rows[index].update(changes)
    return _csv_text(rows)


def _parsed(text_value: str = FAKE_TEXT):
    rows, errors = parse_books_csv(text_value)
    assert errors == []
    return rows


def _write(tmp_path, content: str | bytes) -> str:
    path = tmp_path / "books.csv"
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return str(path)


@pytest.fixture
def session_factory(auth_db_factory):
    """외래키 검사가 켜진 [샘플] DB (PostgreSQL처럼 holdings → books 외래키를 지킴)"""
    return auth_db_factory


def _count(s: Session, model) -> int:
    return s.scalar(select(func.count()).select_from(model))


def _snapshot(s: Session) -> list[tuple]:
    """books · holdings 내용 전체 (다시 돌려도 같은지 비교용)"""
    books = [tuple(getattr(b, c.name) for c in Book.__table__.columns)
             for b in s.scalars(select(Book).order_by(Book.isbn13))]
    holdings = s.execute(select(Holding.lib_code, Holding.isbn13).order_by(Holding.lib_code, Holding.isbn13)).all()
    return books + [tuple(h) for h in holdings]


# ---------- 검사 ----------


def test_가짜_CSV_6권_통과():
    rows = _parsed()
    assert [r.isbn13 for r in rows] == [
        SF_BOOK, TWO_GENRES, NO_PUBLISHER, HIGH_BOOK, QUOTED, "9900000000066",
    ]
    assert [r.source_group for r in rows].count("LOW") == 4


def test_BOM이_있어도_같은_결과():
    assert parse_books_csv(chr(0xFEFF) + FAKE_TEXT) == parse_books_csv(FAKE_TEXT)


def test_칸_이름은_CSV에서_books_칸으로():
    row = {r.isbn13: r for r in _parsed()}[SF_BOOK]
    assert row.title == "[가짜] 별을 세는 로봇"  # bookname → title
    assert row.description == "우주 정거장에서 혼자 별을 세는 로봇의 이야기."  # book_introduction → description
    assert row.detailed_genres_json == '["SF"]'  # JSON 글자 그대로


def test_빈_출판사는_빈_글자_빈_표지는_NULL():
    row = {r.isbn13: r for r in _parsed()}[NO_PUBLISHER]
    assert row.publisher == ""  # 결정기록 L6 ③ (기존 칸이 NOT NULL)
    assert row.cover_image_url is None


def test_http_표지와_출판연도_글자는_그대로():
    rows = {r.isbn13: r for r in _parsed()}
    assert rows[TWO_GENRES].cover_image_url.startswith("http://")  # https 로 바꾸지 않음 (L6 ⑩)
    assert rows[TWO_GENRES].publication_year_raw == "c1989"
    assert rows[NO_PUBLISHER].publication_year_raw == "2003(c1976)"


def test_쉼표_따옴표_줄바꿈이_들어간_칸():
    row = {r.isbn13: r for r in _parsed()}[QUOTED]
    assert row.title == '[가짜] 시, 그리고 "따옴표"'
    assert row.description == '쉼표, "따옴표",\n줄바꿈이 들어간 소개.'


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"isbn13": "99000000000"}, "13자리"),
        ({"isbn13": "9.9E+12"}, "엑셀"),
        ({"bookname": ""}, "bookname이 비어"),
        ({"authors": " "}, "authors이 비어"),
        ({"dataset_version": ""}, "dataset_version이 비어"),
        ({"genre_group_status": ""}, "genre_group_status이 비어"),
        ({"source_group": "MID"}, "LOW 또는 HIGH"),
        ({"source_group": "low"}, "LOW 또는 HIGH"),
        ({"detailed_genres_json": '["SF"'}, "JSON 배열 글자가 아니"),
        ({"detailed_genres_json": '"SF"'}, "글자 목록"),
        ({"detailed_genres_json": "[1]"}, "글자 목록"),
        ({"detailed_genres_json": "[]"}, "빈 목록"),
        ({"detailed_genres_json": '["판타지"]'}, "14개 밖"),
        ({"detailed_genres_json": '["SF","SF"]'}, "두 번"),
        ({"keywords_merged_json": "로봇,우주"}, "keywords_merged_json이 JSON"),
        ({"detailed_genres_original_json": "{}"}, "detailed_genres_original_json은 글자 목록"),
        ({"cover_image_url": "javascript:alert(1)"}, "http:// 또는 https://"),
        ({"bookname": "가" * 501}, "500자 이하"),
        ({"publisher": "가" * 201}, "200자 이하"),
        ({"publication_year_raw": "1" * 21}, "20자 이하"),
    ],
)
def test_줄_오류(changes, reason):
    rows, errors = parse_books_csv(_with(0, **changes))
    assert len(errors) == 1 and errors[0].line == 2
    assert reason in errors[0].reason
    assert len(rows) == 5  # 나머지 줄은 통과 (그래도 오류가 있으면 main 은 쓰지 않음)


def test_파일_안_같은_isbn은_오류():
    _, errors = parse_books_csv(_with(1, isbn13=SF_BOOK))
    assert len(errors) == 1 and "2번째 줄과 같아요" in errors[0].reason


def test_dataset_version이_섞이면_오류():
    _, errors = parse_books_csv(_with(3, dataset_version="other-version"))
    assert len(errors) == 1 and "dataset_version이 앞 줄들과 달라요" in errors[0].reason


@pytest.mark.parametrize(
    "header, reason",
    [
        (",".join(COLUMNS[:-1]), "빠진 칸: dataset_version"),
        (",".join(COLUMNS) + ",extra", "모르는 칸: extra"),
        (",".join(COLUMNS) + ",isbn13", "두 번 나온 칸: isbn13"),
    ],
)
def test_머리줄_오류(header, reason):
    rows, errors = parse_books_csv(header + "\n")
    assert rows == [] and errors[0].line == 1 and reason in errors[0].reason


def test_빈_파일과_데이터_없는_파일():
    assert "비어 있어요" in parse_books_csv("")[1][0].reason
    assert "데이터 줄이 없어요" in parse_books_csv(",".join(COLUMNS) + "\n\n")[1][0].reason


def test_칸_수가_다르면_오류():
    _, errors = parse_books_csv(FAKE_TEXT + "9900000000073,모자란 줄\n")
    assert errors[-1].reason.startswith("칸 수가")


# ---------- 쓰기 ----------


def test_정상_쓰기_책_도서관_소장(session_factory):
    with session_factory() as s:
        before = _count(s, Book)
        result = load_rows(s, _parsed())
        assert (result.inserted, result.updated, result.unchanged) == (6, 0, 0)
        assert result.holdings_added == 6 and result.library_added

        assert _count(s, Book) == before + 6
        lib = s.get(Library, MAPO_LIB_CODE)
        assert (lib.name, lib.address, lib.homepage) == (MAPO_LIB_NAME, "", "")  # 결정기록 L6 ④
        held = s.scalars(select(Holding.isbn13).where(Holding.lib_code == MAPO_LIB_CODE)).all()
        assert sorted(held) == sorted(r.isbn13 for r in _parsed())  # HIGH 도 소장 (추천에서만 뺌)

        book = s.get(Book, TWO_GENRES)
        assert book.source_group == "LOW" and book.kdc == ""
        assert book.detailed_genres_json == '["로맨스","SF"]'
        assert s.get(Book, NO_PUBLISHER).publisher == ""
        assert s.get(Book, NO_PUBLISHER).cover_image_url is None


def test_샘플_책은_그대로(session_factory):
    with session_factory() as s:
        sample = s.get(Book, "9790000000001")
        before = tuple(getattr(sample, c.name) for c in Book.__table__.columns)
        load_rows(s, _parsed())
        s.expire_all()
        sample = s.get(Book, "9790000000001")
        assert tuple(getattr(sample, c.name) for c in Book.__table__.columns) == before
        assert sample.source_group is None  # 샘플 = source_group 없음 (결정기록 L6 ⑦)


def test_다시_돌려도_같은_결과(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        first = _snapshot(s)
        result = load_rows(s, _parsed())
        assert (result.inserted, result.updated, result.unchanged) == (0, 0, 6)
        assert result.holdings_added == 0 and not result.library_added
        assert _snapshot(s) == first


def test_바뀐_줄만_갱신(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        result = load_rows(s, _parsed(_with(0, bookname="[가짜] 새 제목")))
        assert (result.inserted, result.updated, result.unchanged) == (0, 1, 5)
        assert s.get(Book, SF_BOOK).title == "[가짜] 새 제목"


def test_책장에_담긴_책은_다시_돌려도_그대로(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        user = User(login_id="reader01", password_hash="x", nickname="독자")
        s.add(user)
        s.commit()
        s.add(BookshelfItem(user_id=user.id, isbn13=SF_BOOK))
        s.commit()

        # 그 책이 빠진 새 파일 + 제목이 바뀐 파일로 다시 불러와도 책장 줄과 책은 남는다 (지우지 않음)
        rows = [r for r in _rows() if r["isbn13"] != SF_BOOK]
        result = load_rows(s, _parsed(_csv_text(rows)))
        assert result.kept_not_in_file == 1
        load_rows(s, _parsed(_with(0, bookname="[가짜] 바뀐 제목")))
        s.expire_all()
        assert s.scalars(select(BookshelfItem.isbn13)).all() == [SF_BOOK]
        assert s.get(Book, SF_BOOK).title == "[가짜] 바뀐 제목"


def test_이미_있는_도서관_줄은_덮어쓰지_않음(session_factory):
    with session_factory() as s:
        s.add(Library(lib_code=MAPO_LIB_CODE, name="이미 있는 이름", address="주소", homepage="https://lib.example"))
        s.commit()
        result = load_rows(s, _parsed())
        assert not result.library_added
        assert s.get(Library, MAPO_LIB_CODE).homepage == "https://lib.example"


def test_dry_run은_쓰지_않음(session_factory):
    with session_factory() as s:
        before = _snapshot(s)
        result = load_rows(s, _parsed(), dry_run=True)
        assert (result.inserted, result.holdings_added, result.library_added) == (6, 6, True)
        assert _snapshot(s) == before
        assert s.get(Library, MAPO_LIB_CODE) is None


def test_쓰다가_실패하면_아무것도_안_바뀜(session_factory, monkeypatch):
    with session_factory() as s:
        before = _snapshot(s)

        def broken_commit():
            raise RuntimeError("DB 연결 끊김 흉내")

        monkeypatch.setattr(s, "commit", broken_commit)
        with pytest.raises(RuntimeError):
            load_rows(s, _parsed())
        monkeypatch.undo()
        s.expire_all()
        assert _snapshot(s) == before


def test_쓸_책이_0권이면_멈춤(session_factory):
    with session_factory() as s, pytest.raises(ValueError, match="한 권도"):
        load_rows(s, [])


# ---------- main (명령줄) ----------


def test_main_정상과_출력(tmp_path, session_factory, capsys):
    path = _write(tmp_path, chr(0xFEFF) + FAKE_TEXT)
    assert main([path], session_factory) == 0
    out = capsys.readouterr().out
    assert hashlib.sha256((chr(0xFEFF) + FAKE_TEXT).encode("utf-8")).hexdigest() in out
    assert "dataset_version: fake-v3-test" in out
    assert "LOW: 4권" in out and "HIGH: 2권" in out
    assert "새로 넣을 책 6" in out
    with session_factory() as s:
        assert s.get(Book, QUOTED) is not None


def test_main_오류가_하나라도_있으면_아무것도_안씀(tmp_path, session_factory, capsys):
    with session_factory() as s:
        before = _snapshot(s)
    path = _write(tmp_path, _with(4, source_group="MID"))
    assert main([path], session_factory) == 1
    out = capsys.readouterr().out
    assert "아무것도 쓰지 않았어요" in out
    with session_factory() as s:
        assert _snapshot(s) == before


def test_main_dry_run(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, FAKE_TEXT), "--dry-run"], session_factory) == 0
    assert "[dry-run]" in capsys.readouterr().out
    with session_factory() as s:
        assert s.get(Book, SF_BOOK) is None


def test_main_expect_sha256(tmp_path, session_factory, capsys):
    path = _write(tmp_path, FAKE_TEXT)
    sha = hashlib.sha256(FAKE_TEXT.encode("utf-8")).hexdigest()
    assert main([path, "--expect-sha256", "0" * 64], session_factory) == 1
    assert "기대한 값과 달라요" in capsys.readouterr().out
    with session_factory() as s:
        assert s.get(Book, SF_BOOK) is None
    assert main([path, "--expect-sha256", sha.upper()], session_factory) == 0  # 대문자로 줘도 같음


def test_main_UTF8이_아니면_실패(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, FAKE_TEXT.encode("cp949", errors="replace"))], session_factory) == 1
    assert "UTF-8" in capsys.readouterr().out


def test_main_파일이_없으면_실패(tmp_path, session_factory, capsys):
    assert main([str(tmp_path / "없는파일.csv")], session_factory) == 1
    assert "찾을 수 없어요" in capsys.readouterr().out


def test_main_출력에_책_내용이_없다(tmp_path, session_factory, capsys):
    path = _write(tmp_path, _with(0, source_group="MID", bookname="비밀제목"))
    main([path], session_factory)
    main([_write(tmp_path, FAKE_TEXT)], session_factory)
    out = capsys.readouterr().out
    for value in ["비밀제목", SF_BOOK, "별을 세는 로봇", "가짜출판사", "image.example.com"]:
        assert value not in out


def test_main_새_칸이_없으면_create_tables_안내(tmp_path, capsys):
    engine = _old_books_engine()
    factory = sessionmaker(bind=engine, autoflush=False)
    assert main([_write(tmp_path, FAKE_TEXT)], factory) == 1
    assert "create_tables" in capsys.readouterr().out


# ---------- API: 홈페이지 · 주소가 "" 인 도서관 (김경 요청 ①) ----------


def test_API_실데이터_책_상세는_홈페이지_빈_글자(session_factory, auth_client):
    with session_factory() as s:
        load_rows(s, _parsed())

    r = auth_client.get(f"/api/books/{TWO_GENRES}")
    assert r.status_code == 200
    body = r.json()
    assert body["holdings"] == [{"lib_code": MAPO_LIB_CODE, "homepage": ""}]
    assert body["publisher"] == "가짜출판사"
    assert set(body) == {"isbn13", "title", "authors", "publisher", "description", "holdings"}  # 응답 칸 그대로

    r = auth_client.get(f"/api/books/{NO_PUBLISHER}")
    assert r.status_code == 200 and r.json()["publisher"] == ""


def test_API_도서관_목록에_마포중앙도서관_주소_빈_글자(session_factory, auth_client):
    with session_factory() as s:
        load_rows(s, _parsed())

    r = auth_client.get("/api/libraries")
    assert r.status_code == 200
    mapo = [lib for lib in r.json() if lib["lib_code"] == MAPO_LIB_CODE]
    assert mapo == [{"lib_code": MAPO_LIB_CODE, "name": MAPO_LIB_NAME, "address": "", "homepage": ""}]


# ---------- create_tables: 이미 있는 DB에 칸 붙이기 ----------

# L5까지의 books 표 모양 (새 칸 없음)
_OLD_BOOKS_DDL = (
    "CREATE TABLE books (isbn13 VARCHAR(13) PRIMARY KEY, title VARCHAR(500) NOT NULL, "
    "authors VARCHAR(500) NOT NULL, publisher VARCHAR(200) NOT NULL, kdc VARCHAR(20) NOT NULL, "
    "description TEXT NOT NULL)"
)


def _old_books_engine():
    """L5까지의 DB 흉내: 칸 6개짜리 books 표 + 샘플 책 1권"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as conn:
        conn.execute(text(_OLD_BOOKS_DDL))
        conn.execute(text(
            "INSERT INTO books VALUES ('9790000000001', '[샘플] 바다로 간 고양이', '작가', '출판사', '813', '소개')"
        ))
    return engine


def test_create_tables가_books에_새_칸만_붙이고_데이터는_그대로():
    engine = _old_books_engine()

    created, existing = create_missing_tables(engine)

    assert "books" in existing and "books" not in created
    columns = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("books")}
    assert set(NEW_COLUMNS) <= set(columns)
    assert all(columns[name] for name in NEW_COLUMNS)  # 새 칸은 모두 비워 둘 수 있음
    with Session(engine) as s:
        book = s.get(Book, "9790000000001")
        assert (book.title, book.kdc, book.description) == ("[샘플] 바다로 간 고양이", "813", "소개")
        assert book.source_group is None and book.cover_image_url is None


def test_칸_붙이기는_두_번_해도_안전():
    engine = _old_books_engine()
    assert add_missing_columns(engine) == [f"books.{name}" for name in NEW_COLUMNS]
    assert add_missing_columns(engine) == []
    create_missing_tables(engine)
    assert add_missing_columns(engine) == []


def test_칸을_붙인_옛_DB에_로더가_쓸_수_있음():
    engine = _old_books_engine()
    create_missing_tables(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as s:
        seed(s)
        result = load_rows(s, _parsed())
        assert result.inserted == 6
        assert s.get(Book, "9790000000001").title == "[샘플] 바다로 간 고양이"


def test_새_표에서는_books_새_칸이_처음부터_있음():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    assert add_missing_columns(engine) == []
    columns = {c["name"] for c in inspect(engine).get_columns("books")}
    assert set(NEW_COLUMNS) <= columns
