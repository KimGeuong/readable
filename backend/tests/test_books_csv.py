"""books 새 칸 + 책 로더(scripts.load_books_csv) 테스트 (L6 2단계 → L8 3단계: PM 도서 마스터 형식)

가짜 데이터: tests/fixtures/book_master_fake.csv (도서 마스터 65칸, 가짜 ISBN 990…, 6권 = LOW 4 · HIGH 2)
옛 형식 확인용: tests/fixtures/books_v3_fake.csv (L6 책 CSV 13칸)
실제 데이터 파일은 저장소에 넣지 않는다 (결정기록 L6 ①). 실제 파일 머리줄 대조는 원본이 있을 때만
"""
import csv
import hashlib
import io
import json
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, Book, BookshelfItem, Holding, Library, User
from scripts.create_tables import add_missing_columns, create_missing_tables
from scripts.load_books_csv import (
    COLUMN_MAP,
    MASTER_COLUMNS,
    MAPO_LIB_CODE,
    MAPO_LIB_NAME,
    load_rows,
    main,
    make_dataset_version,
    parse_books_csv,
)
from scripts.seed_sample import seed

FIXTURES = Path(__file__).parent / "fixtures"
FAKE_TEXT = (FIXTURES / "book_master_fake.csv").read_text(encoding="utf-8")
OLD_TEXT = (FIXTURES / "books_v3_fake.csv").read_text(encoding="utf-8")
REAL_MASTER = Path(os.environ.get("READABLE_V5_DIR", r"C:\dev\v5")) / "book_db_master.csv"
VERSION = "book-master-sha256-fake00000000"
SF_BOOK = "9900000000011"  # LOW, GB03 · SF, https 표지
TWO_GENRES = "9900000000028"  # LOW, GB01 · GB03 / 로맨스 · SF, http 표지
NO_PUBLISHER = "9900000000035"  # LOW, GB05, 출판사 · 표지 빈 값
HIGH_BOOK = "9900000000042"  # HIGH, GB07
QUOTED = "9900000000059"  # LOW, GB07 · GB05 · GB06 (장르 버튼 3개), 제목·소개에 쉼표 · 따옴표 · 줄바꿈
# L6 에서 붙인 칸 8개 + L8 에서 붙인 칸 1개 (create_tables 가 붙이는 순서 = models.Book 칸 순서)
L6_COLUMNS = [
    "publication_year_raw", "cover_image_url", "keywords_merged_json", "detailed_genres_json",
    "detailed_genres_original_json", "source_group", "genre_group_status", "dataset_version",
]
NEW_COLUMNS = [*L6_COLUMNS, "major_genre_ids_json"]


def _rows():
    """가짜 CSV를 dict 목록으로 (줄 하나를 고쳐 오류 파일을 만들 때)"""
    return list(csv.DictReader(io.StringIO(FAKE_TEXT, newline="")))


def _csv_text(rows) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=MASTER_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def _with(index: int, **changes) -> str:
    """가짜 CSV에서 index 번째 책의 칸만 바꾼 글자"""
    rows = _rows()
    rows[index].update(changes)
    return _csv_text(rows)


def _parsed(text_value: str = FAKE_TEXT, version: str = VERSION):
    rows, errors = parse_books_csv(text_value, version)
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
    assert {r.dataset_version for r in rows} == {VERSION}  # 모든 줄에 받은 판 이름


def test_BOM이_있어도_같은_결과():
    assert parse_books_csv(chr(0xFEFF) + FAKE_TEXT, VERSION) == parse_books_csv(FAKE_TEXT, VERSION)


def test_칸_이름은_CSV에서_books_칸으로():
    """1단계 C-5 칸 대응표"""
    row = {r.isbn13: r for r in _parsed()}[SF_BOOK]
    assert row.title == "[가짜] 별을 세는 로봇"  # bookname → title
    assert row.description == "우주 정거장에서 혼자 별을 세는 로봇의 이야기."  # book_introduction → description
    assert row.publication_year_raw == "2023"  # publication_year → publication_year_raw
    assert row.cover_image_url == "https://image.example.com/cover/9900000000011.jpg"  # book_image_url
    assert row.major_genre_ids_json == '["GB03"]'  # major_1~3_genre_id → 새 칸
    assert COLUMN_MAP["bookname"] == "title" and set(COLUMN_MAP) <= set(MASTER_COLUMNS)


def test_파이썬_목록_글자를_JSON으로():
    """detailed_genres 는 파이썬 목록 글자(['로맨스', 'SF']) → L6 와 같은 JSON 모양(["로맨스","SF"])"""
    rows = {r.isbn13: r for r in _parsed()}
    assert rows[TWO_GENRES].detailed_genres_json == '["로맨스","SF"]'
    assert rows[NO_PUBLISHER].detailed_genres_json == '["일상·힐링"]'  # 한글 그대로 (\\u 글자 아님)


def test_장르_버튼은_major_1_2_3_순서대로():
    rows = {r.isbn13: r for r in _parsed()}
    assert json.loads(rows[TWO_GENRES].major_genre_ids_json) == ["GB01", "GB03"]
    assert json.loads(rows[QUOTED].major_genre_ids_json) == ["GB07", "GB05", "GB06"]  # 정렬하지 않음


def test_빈_출판사는_빈_글자_빈_표지는_NULL():
    row = {r.isbn13: r for r in _parsed()}[NO_PUBLISHER]
    assert row.publisher == ""  # 결정기록 L6 ③ (기존 칸이 NOT NULL)
    assert row.cover_image_url is None


def test_http_표지와_출판연도_글자는_그대로():
    rows = {r.isbn13: r for r in _parsed()}
    assert rows[TWO_GENRES].cover_image_url.startswith("http://")  # https 로 바꾸지 않음 (L6 ⑩)
    assert rows[TWO_GENRES].publication_year_raw == "c1989"
    assert rows[NO_PUBLISHER].publication_year_raw == "2003(c1976)"
    assert rows[QUOTED].publication_year_raw == "2017."  # 숫자가 아닌 글자도 그대로 (1단계 이상한 점 3)


def test_쉼표_따옴표_줄바꿈이_들어간_칸():
    row = {r.isbn13: r for r in _parsed()}[QUOTED]
    assert row.title == '[가짜] 시, 그리고 "따옴표"'
    assert row.description == '쉼표, "따옴표",\n줄바꿈이 들어간 소개.'


def test_판_이름은_파일_SHA_앞_12글자():
    assert make_dataset_version("eebb5c8fb26010cf00886a9297c8922cd110c4eb4ff66caa1b3671afcab3610a") == \
        "book-master-sha256-eebb5c8fb260"


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"isbn13": "99000000000"}, "13자리"),
        ({"isbn13": "9.9E+12"}, "엑셀"),
        ({"bookname": ""}, "bookname이 비어"),
        ({"authors": " "}, "authors이 비어"),
        ({"genre_group_status": ""}, "genre_group_status이 비어"),
        ({"source_group": "MID"}, "LOW 또는 HIGH"),
        ({"source_group": "low"}, "LOW 또는 HIGH"),
        ({"detailed_genres": "['SF'"}, "모양의 목록 글자"),
        ({"detailed_genres": '"SF"'}, "모양의 목록 글자"),
        ({"detailed_genres": "[1]"}, "글자 목록"),
        ({"detailed_genres": "[]"}, "빈 목록"),
        ({"detailed_genres": "['판타지']"}, "14개 밖"),
        ({"detailed_genres": "['SF', 'SF']"}, "두 번"),
        ({"detailed_genres": "[__import__('os')]"}, "읽을 수 없어요"),  # 코드를 실행하지 않음
        ({"detailed_genres": "['SF',"}, "모양의 목록 글자"),
        ({"major_1_genre_id": ""}, "major_1_genre_id이 비어"),
        ({"major_1_genre_id": "GB08"}, "GB01~GB07) 밖"),
        ({"major_1_genre_id": "로맨스"}, "GB01~GB07) 밖"),  # 옛 장르 이름
        ({"major_2_genre_id": "GB03"}, "두 번"),  # 0번 책은 major_1 = GB03
        ({"major_3_genre_id": "GB01"}, "중간이 비어"),  # major_2 가 비었는데 3이 있음
        ({"book_image_url": "javascript:alert(1)"}, "http:// 또는 https://"),
        ({"bookname": "가" * 501}, "500자 이하"),
        ({"publisher": "가" * 201}, "200자 이하"),
        ({"publication_year": "1" * 21}, "20자 이하"),
        ({"genre_group_status": "s" * 31}, "30자 이하"),
    ],
)
def test_줄_오류(changes, reason):
    rows, errors = parse_books_csv(_with(0, **changes), VERSION)
    assert len(errors) == 1 and errors[0].line == 2
    assert reason in errors[0].reason
    assert len(rows) == 5  # 나머지 줄은 통과 (그래도 오류가 있으면 main 은 쓰지 않음)


def test_파일_안_같은_isbn은_오류():
    _, errors = parse_books_csv(_with(1, isbn13=SF_BOOK), VERSION)
    assert len(errors) == 1 and "2번째 줄과 같아요" in errors[0].reason


@pytest.mark.parametrize(
    "header, reason",
    [
        (",".join(MASTER_COLUMNS[:-1]), "빠진 칸: library_scope"),
        (",".join(MASTER_COLUMNS) + ",extra", "모르는 칸: extra"),
        (",".join(MASTER_COLUMNS) + ",isbn13", "두 번 나온 칸: isbn13"),
    ],
)
def test_머리줄_오류(header, reason):
    rows, errors = parse_books_csv(header + "\n", VERSION)
    assert rows == [] and errors[0].line == 1 and reason in errors[0].reason


def test_옛_L6_책_CSV는_알아듣는_오류로_멈춤():
    rows, errors = parse_books_csv(OLD_TEXT, VERSION)
    assert rows == [] and len(errors) == 1
    assert errors[0].reason == "옛(L6) 책 CSV 형식이에요. 새 도서 마스터(book_db_master.csv)를 주세요"


def test_빈_파일과_데이터_없는_파일():
    assert "비어 있어요" in parse_books_csv("", VERSION)[1][0].reason
    assert "데이터 줄이 없어요" in parse_books_csv(",".join(MASTER_COLUMNS) + "\n\n", VERSION)[1][0].reason


def test_칸_수가_다르면_오류():
    _, errors = parse_books_csv(FAKE_TEXT + "9900000000073,모자란 줄\n", VERSION)
    assert errors[-1].reason.startswith("칸 수가")


@pytest.mark.skipif(not REAL_MASTER.exists(), reason="원본 도서 마스터가 없음 (저장소 밖 데이터)")
def test_실제_도서_마스터_머리줄은_65칸_그대로():
    with REAL_MASTER.open(encoding="utf-8-sig", newline="") as f:
        header = next(csv.reader(f))
    assert tuple(header) == MASTER_COLUMNS and len(MASTER_COLUMNS) == 65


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
        assert book.major_genre_ids_json == '["GB01","GB03"]'
        assert book.dataset_version == VERSION
        assert book.keywords_merged_json is None  # 새 파일에 없는 칸 → 새 책은 비어 있음
        assert s.get(Book, NO_PUBLISHER).publisher == ""
        assert s.get(Book, NO_PUBLISHER).cover_image_url is None


def test_새_파일에_없는_칸은_기존_값_그대로(session_factory):
    """L6 로 불러온 책이면 keywords_merged_json · detailed_genres_original_json · kdc 는 남는다 (1단계 C-5)"""
    with session_factory() as s:
        s.add(Book(isbn13=SF_BOOK, title="[가짜] L6 제목", authors="가짜 작가 지음", publisher="가짜출판사",
                   kdc="813", description="L6 소개", keywords_merged_json='["로봇","우주"]',
                   detailed_genres_json='["SF"]', detailed_genres_original_json='["과학 소설"]',
                   source_group="LOW", genre_group_status="best_fit", dataset_version="nlp-master-sha256-old"))
        s.commit()
        result = load_rows(s, _parsed())
        assert (result.inserted, result.updated) == (5, 1)
        # 바뀐 칸만 세고 값은 담지 않음 (같은 장르 · 출판사 · 상태는 그대로라서 세지 않음)
        assert result.changed_fields == {
            "cover_image_url": 1, "dataset_version": 1, "description": 1,
            "major_genre_ids_json": 1, "publication_year_raw": 1, "title": 1,
        }
        book = s.get(Book, SF_BOOK)
        assert (book.keywords_merged_json, book.detailed_genres_original_json, book.kdc) == (
            '["로봇","우주"]', '["과학 소설"]', "813")
        assert (book.title, book.major_genre_ids_json, book.dataset_version) == (
            "[가짜] 별을 세는 로봇", '["GB03"]', VERSION)


def test_샘플_책은_그대로(session_factory):
    with session_factory() as s:
        sample = s.get(Book, "9790000000001")
        before = tuple(getattr(sample, c.name) for c in Book.__table__.columns)
        load_rows(s, _parsed())
        s.expire_all()
        sample = s.get(Book, "9790000000001")
        assert tuple(getattr(sample, c.name) for c in Book.__table__.columns) == before
        assert sample.source_group is None and sample.major_genre_ids_json is None  # 샘플 = 실데이터 칸 없음


def test_다시_돌려도_같은_결과(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        first = _snapshot(s)
        result = load_rows(s, _parsed())
        assert (result.inserted, result.updated, result.unchanged) == (0, 0, 6)
        assert result.holdings_added == 0 and not result.library_added and result.changed_fields == {}
        assert _snapshot(s) == first


def test_바뀐_줄만_갱신(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        result = load_rows(s, _parsed(_with(0, bookname="[가짜] 새 제목")))
        assert (result.inserted, result.updated, result.unchanged) == (0, 1, 5)
        assert result.changed_fields == {"title": 1}
        assert s.get(Book, SF_BOOK).title == "[가짜] 새 제목"


def test_판이_바뀌면_모든_책의_dataset_version이_바뀜(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        result = load_rows(s, _parsed(version="book-master-sha256-new000000000"))
        assert result.updated == 6 and result.changed_fields == {"dataset_version": 6}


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
    content = chr(0xFEFF) + FAKE_TEXT
    path = _write(tmp_path, content)
    assert main([path], session_factory) == 0
    out = capsys.readouterr().out
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    assert sha in out
    assert f"dataset_version: {make_dataset_version(sha)}" in out  # 판 이름 = 파일 SHA
    assert "LOW: 4권" in out and "HIGH: 2권" in out
    # LOW 4권: GB03 / GB01·GB03 / GB05 / GB07·GB05·GB06 (HIGH 는 세지 않음)
    assert "장르 버튼별 권수: GB01 1 · GB02 0 · GB03 2 · GB04 0 · GB05 2 · GB06 1 · GB07 1" in out
    assert "새로 넣을 책 6" in out
    with session_factory() as s:
        assert s.get(Book, QUOTED).dataset_version == make_dataset_version(sha)


def test_main_바뀌는_칸별_권수를_보여_줌(tmp_path, session_factory, capsys):
    main([_write(tmp_path, FAKE_TEXT)], session_factory)
    capsys.readouterr()
    assert main([_write(tmp_path, _with(0, book_introduction="새 소개", publisher="새출판사")), "--dry-run"],
                session_factory) == 0
    out = capsys.readouterr().out
    assert "[dry-run] 새로 넣을 책 0 · 바뀔 책 6 · 그대로 0" in out  # 파일이 바뀌어 판 이름(SHA)도 바뀜 → 6권 모두
    assert "바뀌는 칸별 권수: dataset_version 6 · description 1 · publisher 1" in out
    assert "새 소개" not in out and "새출판사" not in out  # 값은 보여 주지 않음


def test_main_오류가_하나라도_있으면_아무것도_안씀(tmp_path, session_factory, capsys):
    with session_factory() as s:
        before = _snapshot(s)
    path = _write(tmp_path, _with(4, source_group="MID"))
    assert main([path], session_factory) == 1
    out = capsys.readouterr().out
    assert "아무것도 쓰지 않았어요" in out
    with session_factory() as s:
        assert _snapshot(s) == before


def test_main_옛_형식_파일은_안내하고_아무것도_안씀(tmp_path, session_factory, capsys):
    with session_factory() as s:
        before = _snapshot(s)
    assert main([_write(tmp_path, OLD_TEXT)], session_factory) == 1
    assert "옛(L6) 책 CSV 형식이에요" in capsys.readouterr().out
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


def test_main_L6_칸만_있고_장르_버튼_칸이_없어도_create_tables_안내(tmp_path, capsys):
    """L6 상태 DB(8칸은 있음, major_genre_ids_json 없음) → 새 칸 1개가 없다고 멈춤"""
    engine = _old_books_engine()
    with engine.begin() as conn:
        for name in L6_COLUMNS:
            conn.execute(text(f"ALTER TABLE books ADD COLUMN {name} TEXT"))
    factory = sessionmaker(bind=engine, autoflush=False)
    assert main([_write(tmp_path, FAKE_TEXT)], factory) == 1
    assert "새 칸 1개가 아직 없어요" in capsys.readouterr().out


# ---------- API: 홈페이지 · 주소가 "" 인 도서관 (김경 요청 ①) ----------


def test_API_실데이터_책_상세는_홈페이지_빈_글자(session_factory, auth_client):
    with session_factory() as s:
        load_rows(s, _parsed())

    r = auth_client.get(f"/api/books/{TWO_GENRES}")
    assert r.status_code == 200
    body = r.json()
    assert body["holdings"] == [{"lib_code": MAPO_LIB_CODE, "homepage": ""}]
    assert body["publisher"] == "가짜출판사"
    assert set(body) == {"isbn13", "title", "authors", "publisher", "description", "holdings", "cover_url"}  # 응답 칸 그대로 (L9.1: cover_url 추가)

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
        assert book.source_group is None and book.cover_image_url is None and book.major_genre_ids_json is None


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


def _l5_engine():
    """L5 상태(VM 지금 상태) DB 흉내: books 는 옛 6칸, genre_demand_scores 없음, 회원 · 책장 · 샘플 책 있음"""
    engine = _old_books_engine()
    # L9 1단계 허락(12/01): L5 에는 book_tags 도 없었음 → 빼고 만든다
    others = [t for t in Base.metadata.sorted_tables if t.name not in ("books", "genre_demand_scores", "book_tags")]
    Base.metadata.create_all(engine, tables=others)
    now = "2026-11-30 00:00:00.000000"  # SQLite 에는 시각을 글자로 (파이썬 datetime 그대로 넣는 방식은 3.12 부터 경고)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (login_id, password_hash, nickname, failed_login_count, created_at) "
                          "VALUES ('reader01', 'hash', '독자', 0, :now)"), {"now": now})
        conn.execute(text("INSERT INTO bookshelf (user_id, isbn13, created_at) VALUES (1, '9790000000001', :now)"),
                     {"now": now})
    return engine


def test_L5_상태_DB에_create_tables를_돌리면_L6_L8_칸과_수요_표가_생기고_데이터는_그대로():
    """김경 추가 지시 1 (결정기록 L8 ④): 서버를 켜는 것이 아니라 create_tables 가 칸 · 표를 붙인다"""
    engine = _l5_engine()
    assert "genre_demand_scores" not in inspect(engine).get_table_names()

    created, existing = create_missing_tables(engine)

    assert created == ["book_tags", "genre_demand_scores"]
    assert {"books", "users", "bookshelf", "demand_scores"} <= set(existing)
    columns = {c["name"] for c in inspect(engine).get_columns("books")}
    assert set(NEW_COLUMNS) <= columns  # L6 8칸 + L8 장르 버튼 칸
    with Session(engine) as s:
        assert s.get(Book, "9790000000001").title == "[샘플] 바다로 간 고양이"
        assert s.scalar(select(func.count()).select_from(User)) == 1
        assert s.scalars(select(BookshelfItem.isbn13)).all() == ["9790000000001"]
    # 두 번째는 아무것도 하지 않음
    assert create_missing_tables(engine)[0] == [] and add_missing_columns(engine) == []


def test_서버를_켜는_것만으로는_칸이_붙지_않음(monkeypatch):
    """결정기록 L8 ④: 칸 추가는 create_tables 를 실행할 때만 (서버 시작 코드는 표 구조를 바꾸지 않음)

    어느 길로 칸을 붙이든 잡히게, 서버가 켜지는 동안 **모든 DB 연결에 나가는 SQL** 을 엿듣는다
    (SQLAlchemy 엔진 이벤트 before_cursor_execute 를 Engine 클래스 전체에 건다).
    CREATE TABLE · ALTER TABLE 이 하나라도 나가면 실패.
    """
    from fastapi.testclient import TestClient
    from sqlalchemy import Engine, event

    from app import db as app_db
    from app.main import app

    engine = _l5_engine()
    monkeypatch.setattr(app_db, "engine", engine)  # 서버 코드가 app.db 의 엔진을 쓰면 L5 DB 로 가게
    monkeypatch.setattr(app_db, "SessionLocal", sessionmaker(bind=engine, autoflush=False))
    schema_sql: list[str] = []

    def spy(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith(("CREATE TABLE", "ALTER TABLE")):
            schema_sql.append(statement.split("(")[0].strip())  # 표 · 칸 이름까지만 (값 없음)

    event.listen(Engine, "before_cursor_execute", spy)
    try:
        with TestClient(app):  # 서버 시작(lifespan) 실행
            pass
    finally:
        event.remove(Engine, "before_cursor_execute", spy)

    assert schema_sql == []
    assert "major_genre_ids_json" not in {c["name"] for c in inspect(engine).get_columns("books")}
    assert "genre_demand_scores" not in inspect(engine).get_table_names()
