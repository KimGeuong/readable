"""도서별 태그 표(book_tags) + 태그 로더(scripts.load_book_tags_csv) 테스트 (L9 2단계, 결정기록 L9 ③)

가짜 데이터
  - 책: tests/fixtures/book_master_fake.csv (LOW 4 · HIGH 2, test_books_csv 와 같은 파일)
  - 수요: tests/fixtures/demand_integrated_fake.csv (점수 있는 LOW 3권: 011 · 028 · 035)
  - 태그: tests/fixtures/book_tags_fake.csv (9줄 = confirmed 3 · similar 6, 책 5권 = LOW 4 · HIGH 1)
    3번째 줄(011 S001)은 근거 글 안에 줄바꿈이 있어서 파일에서 3~4번째 줄을 차지함 → 그 뒤 줄 번호는 하나씩 밀림
"""
import csv
import hashlib
import io
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import Book, BookTag, GenreDemandScore, Holding
from app.standard_tags import STANDARD_TAGS
from scripts.create_tables import create_missing_tables
from scripts.load_book_tags_csv import (
    BOOKS_FIRST,
    COLUMNS,
    load_rows,
    main,
    make_dataset_version,
    parse_tags_csv,
    plan_rows,
)
from scripts.load_books_csv import load_rows as load_books
from scripts.load_books_csv import parse_books_csv
from scripts.load_genre_demand_csv import load_rows as load_demand
from scripts.load_genre_demand_csv import parse_demand_csv
from scripts.load_genre_demand_csv import plan_rows as plan_demand

FIXTURES = Path(__file__).parent / "fixtures"
BOOKS_TEXT = (FIXTURES / "book_master_fake.csv").read_text(encoding="utf-8")
DEMAND_TEXT = (FIXTURES / "demand_integrated_fake.csv").read_text(encoding="utf-8")
TAGS_TEXT = (FIXTURES / "book_tags_fake.csv").read_text(encoding="utf-8")
BOOK_VERSION = "book-master-sha256-fake00000000"
VERSION = "book-tags-sha256-fake00000000"
SF_BOOK = "9900000000011"  # LOW, 점수 있음: G010 confirmed · S001 similar · M001 similar
TWO_GENRES = "9900000000028"  # LOW, 점수 있음: G001 confirmed · G010 similar
HEALING = "9900000000035"  # LOW, 점수 있음(0): similar 만 2개
POEM = "9900000000059"  # LOW, 점수 없음: S002 confirmed
HIGH_BOOK = "9900000000042"  # HIGH: G003 similar
SAMPLE_BOOK = "9790000000001"  # [샘플] 책 (source_group 없음)
EXPECTED = [  # (isbn13, tag_id, tag_status) — 파일 순서
    (SF_BOOK, "G010", "confirmed"), (SF_BOOK, "S001", "similar"), (SF_BOOK, "M001", "similar"),
    (TWO_GENRES, "G001", "confirmed"), (TWO_GENRES, "G010", "similar"),
    (HEALING, "S003", "similar"), (HEALING, "M002", "similar"),
    (POEM, "S002", "confirmed"), (HIGH_BOOK, "G003", "similar"),
]
LINES = [2, 4, 5, 6, 7, 8, 9, 10, 11]  # 각 데이터 줄의 파일 줄 번호 (2번째 데이터 줄이 두 줄짜리)


def _rows():
    return list(csv.DictReader(io.StringIO(TAGS_TEXT, newline="")))


def _csv_text(rows) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def _with(index: int, **changes) -> str:
    rows = _rows()
    rows[index].update(changes)
    return _csv_text(rows)


def _parsed(text_value: str = TAGS_TEXT):
    rows, errors = parse_tags_csv(text_value)
    assert errors == []
    return rows


def _write(tmp_path, content: str | bytes) -> str:
    path = tmp_path / "tags.csv"
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return str(path)


@pytest.fixture
def session_factory(auth_db_factory):
    """외래키 검사가 켜진 [샘플] DB + 가짜 책 6권 + 가짜 수요 (순서: 도서 → 수요 → 태그)"""
    with auth_db_factory() as s:
        books, errors = parse_books_csv(BOOKS_TEXT, BOOK_VERSION)
        assert errors == []
        load_books(s, books)
        demand, errors = parse_demand_csv(DEMAND_TEXT)
        assert errors == []
        load_demand(s, plan_demand(s, demand))
    return auth_db_factory


def _plan(s: Session, text_value: str = TAGS_TEXT):
    return plan_rows(s, _parsed(text_value), VERSION)


def _table(s: Session) -> list[tuple]:
    return [(r.isbn13, r.tag_id, r.tag_status, r.dataset_version)
            for r in s.scalars(select(BookTag).order_by(BookTag.isbn13, BookTag.tag_id))]


# ---------- 검사 1: 글자 + 태그 사전 ----------


def test_가짜_CSV_9줄_통과_근거_글의_줄바꿈도_CSV로_읽음():
    rows = _parsed()
    assert [(r.isbn13, r.tag_id, r.tag_status) for r in rows] == EXPECTED
    assert [r.line for r in rows] == LINES


def test_BOM이_있어도_같은_결과():
    assert parse_tags_csv(chr(0xFEFF) + TAGS_TEXT) == parse_tags_csv(TAGS_TEXT)


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"tag_id": "G999"}, "사전 200개 안에 없어요"),
        ({"tag_id": "g010"}, "사전 200개 안에 없어요"),  # 대소문자 다름
        ({"tag_id": ""}, "사전 200개 안에 없어요"),
        ({"canonical_tag": "에스에프"}, "canonical_tag가 태그 사전의 이름과 달라요"),
        ({"category": "스토리"}, "category가 태그 사전의 종류"),
        ({"button_id": "GB02"}, "button_id가 태그 사전의 버튼과 달라요"),
        ({"tag_status": "maybe"}, "confirmed 또는 similar"),
        ({"tag_status": "Confirmed"}, "confirmed 또는 similar"),
        ({"tag_status": ""}, "confirmed 또는 similar"),
        ({"isbn13": "990000000001"}, "13자리"),
        ({"isbn13": "9.9E+12"}, "엑셀"),
    ],
)
def test_줄_오류(changes, reason):
    rows, errors = parse_tags_csv(_with(0, **changes))
    assert len(errors) == 1 and errors[0].line == 2
    assert reason in errors[0].reason
    assert len(rows) == 8


def test_쓰지_않는_칸은_값을_보지_않음():
    """근거 · 점수 · 출처 칸은 저장하지 않아서 비어 있거나 이상해도 통과"""
    changes = {name: "" for name in COLUMNS[6:]}
    changes["confidence_score"] = "높음"
    assert len(_parsed(_with(0, **changes))) == 9


def test_같은_isbn과_tag가_두_줄이면_오류():
    _, errors = parse_tags_csv(_with(1, tag_id="G010", canonical_tag="SF", category="장르", button_id="GB03"))
    assert len(errors) == 1 and errors[0].line == 4 and "2번째 줄과 같아요" in errors[0].reason


def test_같은_태그라도_책이_다르면_통과():
    """G010 은 SF_BOOK · TWO_GENRES 두 책에 있음 (가짜 파일 그대로 통과)"""
    assert sum(1 for r in _parsed() if r.tag_id == "G010") == 2


def test_사전_200개_모두_통과():
    """사전의 모든 태그가 검사를 통과하는지 (사전과 검사 규칙이 서로 맞는지)"""
    category = {"G": "장르", "S": "스토리", "M": "소재"}
    rows = [dict(_rows()[0], tag_id=t.id, canonical_tag=t.canonical, category=category[t.id[0]],
                 button_id=t.button_id) for t in STANDARD_TAGS]
    assert len(_parsed(_csv_text(rows))) == 200


@pytest.mark.parametrize(
    "header, reason",
    [
        (",".join(COLUMNS[:-1]), "빠진 칸: enrichment_version"),
        (",".join(COLUMNS) + ",display_hashtag", "모르는 칸: display_hashtag"),
        (",".join(COLUMNS) + ",tag_id", "두 번 나온 칸: tag_id"),
    ],
)
def test_머리줄_오류(header, reason):
    rows, errors = parse_tags_csv(header + "\n")
    assert rows == [] and errors[0].line == 1 and reason in errors[0].reason


def test_빈_파일과_데이터_없는_파일():
    assert "비어 있어요" in parse_tags_csv("")[1][0].reason
    assert "데이터 줄이 없어요" in parse_tags_csv(",".join(COLUMNS) + "\n")[1][0].reason


def test_칸_수가_다른_줄은_오류():
    text_value = TAGS_TEXT + "9900000000011,G004\n"
    _, errors = parse_tags_csv(text_value)
    assert len(errors) == 1 and errors[0].line == 12 and "칸 수" in errors[0].reason


# ---------- 계획: 책 표와 맞춰 넣을 줄 (검사 2) ----------


def test_넣을_줄과_보고_숫자(session_factory):
    with session_factory() as s:
        plan = _plan(s)
    assert plan.errors == []
    assert [(r.isbn13, r.tag_id, r.tag_status) for r in plan.rows] == EXPECTED
    assert all(r.dataset_version == VERSION for r in plan.rows)
    assert plan.per_status == {"confirmed": 3, "similar": 6}
    assert (plan.books, plan.per_group) == (5, {"HIGH": 1, "LOW": 4})
    # 추천 대상 = 수요 점수 있는 LOW 3권(011 · 028 · 035), 그중 confirmed 있는 책 = 011 · 028
    assert (plan.targets, plan.targets_with_confirmed) == (3, 2)


@pytest.mark.parametrize("isbn13", ["9900000000097", SAMPLE_BOOK], ids=["책_표에_없음", "샘플_책"])
def test_책_표에_없는_ISBN은_도서_먼저(session_factory, isbn13):
    with session_factory() as s:
        plan = _plan(s, _with(2, isbn13=isbn13))
    assert len(plan.errors) == 1 and plan.errors[0].line == 5
    assert "책 표에 없는 isbn13" in plan.errors[0].reason and BOOKS_FIRST in plan.errors[0].reason


def test_수요를_아직_안_넣었으면_추천_대상_0(auth_db_factory):
    with auth_db_factory() as s:
        books, _ = parse_books_csv(BOOKS_TEXT, BOOK_VERSION)
        load_books(s, books)
        plan = _plan(s)
    assert plan.errors == [] and (plan.targets, plan.targets_with_confirmed) == (0, 0)


# ---------- 쓰기: 표 전체 교체 ----------


def test_정상_쓰기(session_factory):
    with session_factory() as s:
        assert load_rows(s, _plan(s)) == 9
        assert _table(s) == sorted((i, t, st, VERSION) for i, t, st in EXPECTED)


def test_교체하면_이전_줄은_없음(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        load_rows(s, _plan(s, _csv_text(_rows()[:1])))
        assert _table(s) == [(SF_BOOK, "G010", "confirmed", VERSION)]


def test_다시_돌려도_같은_결과(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        first = _table(s)
        load_rows(s, _plan(s))
        assert _table(s) == first


def test_오류가_있으면_load_rows도_안씀(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
        with pytest.raises(ValueError, match="아무것도 쓰지 않았어요"):
            load_rows(s, _plan(s, _with(0, isbn13="9900000000097")))
        assert _table(s) == before


def test_쓸_줄이_0개면_멈춤(session_factory):
    from scripts.load_book_tags_csv import TagPlan
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
        with pytest.raises(ValueError, match="0개"):
            load_rows(s, TagPlan())
        assert _table(s) == before


def test_dry_run은_쓰지_않음(session_factory):
    with session_factory() as s:
        assert load_rows(s, _plan(s), dry_run=True) == 9
        assert _table(s) == []


def test_쓰다가_실패하면_이전_표_그대로(session_factory, monkeypatch):
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
        plan = _plan(s, _csv_text(_rows()[:1]))

        def broken_commit():
            raise RuntimeError("DB 연결 끊김 흉내")

        monkeypatch.setattr(s, "commit", broken_commit)
        with pytest.raises(RuntimeError):
            load_rows(s, plan)
        monkeypatch.undo()
        s.expire_all()
        assert _table(s) == before


def test_기존_표는_건드리지_않음(session_factory):
    with session_factory() as s:
        before = (s.scalar(select(func.count()).select_from(Book)),
                  s.scalar(select(func.count()).select_from(GenreDemandScore)))
        load_rows(s, _plan(s))
        assert (s.scalar(select(func.count()).select_from(Book)),
                s.scalar(select(func.count()).select_from(GenreDemandScore))) == before


def test_책을_지우면_태그_줄도_지워짐(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        for holding in s.scalars(select(Holding).where(Holding.isbn13 == SF_BOOK)):
            s.delete(holding)  # 소장 줄은 같이 지워지지 않아서 먼저 지움
        s.flush()
        s.delete(s.get(Book, SF_BOOK))
        s.commit()
        s.expire_all()
        assert SF_BOOK not in {r[0] for r in _table(s)} and len(_table(s)) == 6


# ---------- main (명령줄) ----------


def test_main_정상과_출력(tmp_path, session_factory, capsys):
    content = chr(0xFEFF) + TAGS_TEXT
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    assert main([_write(tmp_path, content)], session_factory) == 0
    out = capsys.readouterr().out
    assert sha in out
    assert "검사 1 통과: 9줄" in out
    assert f"태그 판 dataset_version: {make_dataset_version(sha)}" in out
    assert "교체했어요: 9줄" in out
    with session_factory() as s:
        assert {r[3] for r in _table(s)} == {"book-tags-sha256-" + sha[:12]}


def test_main_dry_run_보고(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, TAGS_TEXT), "--dry-run"], session_factory) == 0
    out = capsys.readouterr().out
    assert "[dry-run] 넣을 줄 9줄 — confirmed 3 · similar 6" in out
    assert "[dry-run] 태그가 붙은 책 5권 (HIGH 1 · LOW 4)" in out
    assert "[dry-run] 추천 대상(수요 점수 있는 LOW) 3권 중 confirmed 태그가 있는 책 2권" in out
    assert "[dry-run] 검사 2(책 표 대조)도 통과 — 쓸 줄 9개" in out
    with session_factory() as s:
        assert _table(s) == []


@pytest.mark.parametrize(
    "content, line",
    [
        (_with(3, tag_id="G999"), "6번째 줄"),  # 사전 밖 태그
        (_with(3, button_id="GB07"), "6번째 줄"),  # 버튼이 사전과 다름
        (_with(3, isbn13="9900000000097"), "6번째 줄"),  # 책 표에 없음
    ],
    ids=["사전_밖", "버튼_다름", "책_표에_없음"],
)
def test_main_오류가_하나라도_있으면_이전_표_그대로(tmp_path, session_factory, capsys, content, line):
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
    assert main([_write(tmp_path, content)], session_factory) == 1
    out = capsys.readouterr().out
    assert "아무것도 쓰지 않았어요" in out and line in out
    with session_factory() as s:
        assert _table(s) == before


def test_main_expect_sha256(tmp_path, session_factory, capsys):
    path = _write(tmp_path, TAGS_TEXT)
    assert main([path, "--expect-sha256", "f" * 64], session_factory) == 1
    assert "기대한 값과 달라요" in capsys.readouterr().out
    with session_factory() as s:
        assert _table(s) == []  # SHA 가 다르면 아무것도 안 씀
    sha = hashlib.sha256(TAGS_TEXT.encode("utf-8")).hexdigest()
    assert main([path, "--expect-sha256", sha.upper()], session_factory) == 0


def test_main_UTF8이_아니면_실패(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, TAGS_TEXT.encode("cp949"))], session_factory) == 1
    assert "UTF-8" in capsys.readouterr().out


def test_main_출력에_값이_없다(tmp_path, session_factory, capsys):
    main([_write(tmp_path, _with(0, isbn13="9900000000097", evidence_text="비밀근거"))], session_factory)
    main([_write(tmp_path, _with(1, tag_id="Z123", canonical_tag="비밀태그"))], session_factory)
    main([_write(tmp_path, TAGS_TEXT), "--dry-run"], session_factory)
    out = capsys.readouterr().out
    for value in ["9900000000097", "비밀근거", "Z123", "비밀태그", SF_BOOK, "G010", "우주 정거장"]:
        assert value not in out


# ---------- 표 모양 ----------


def test_표_칸과_복합키_외래키():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)
    columns = {c["name"]: c["nullable"] for c in insp.get_columns("book_tags")}
    assert columns == {"isbn13": False, "tag_id": False, "tag_status": False, "dataset_version": False}
    assert insp.get_pk_constraint("book_tags")["constrained_columns"] == ["isbn13", "tag_id"]
    fk = insp.get_foreign_keys("book_tags")[0]
    assert fk["referred_table"] == "books" and fk["options"].get("ondelete") == "CASCADE"


def test_create_tables가_이미_있는_DB에_태그_표만_추가():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    others = [t for t in BookTag.metadata.sorted_tables if t.name != "book_tags"]
    BookTag.metadata.create_all(engine, tables=others)

    created, existing = create_missing_tables(engine)

    assert created == ["book_tags"]
    assert {"books", "genre_demand_scores", "demand_scores"} <= set(existing)  # 기존 표는 그대로
