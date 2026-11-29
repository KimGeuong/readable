"""L6 3단계: 장르별 수요 표(genre_demand_scores) + 수요 로더(scripts.load_genre_demand_csv) 테스트

가짜 데이터
  - 책: tests/fixtures/books_v3_fake.csv (LOW 4 · HIGH 2, 2단계와 같은 파일)
  - 수요: tests/fixtures/genre_demand_v3_fake.csv (4줄 · 3권. 장르 2개 책은 두 줄, 시·희곡 LOW 책은 수요 없음)
"""
import csv
import hashlib
import io
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import Book, DemandScore, GenreDemandScore, Holding
from scripts.create_tables import create_missing_tables
from scripts.load_books_csv import load_rows as load_books
from scripts.load_books_csv import parse_books_csv
from scripts.load_genre_demand_csv import (
    COLUMNS,
    check_against_books,
    load_rows,
    main,
    parse_genre_demand_csv,
)

FIXTURES = Path(__file__).parent / "fixtures"
BOOKS_TEXT = (FIXTURES / "books_v3_fake.csv").read_text(encoding="utf-8")
DEMAND_TEXT = (FIXTURES / "genre_demand_v3_fake.csv").read_text(encoding="utf-8")
SF_BOOK = "9900000000011"  # LOW, SF
TWO_GENRES = "9900000000028"  # LOW, 로맨스 · SF (수요 두 줄)
HEALING = "9900000000035"  # LOW, 일상·힐링
POEM = "9900000000059"  # LOW, 시·희곡 (수요 파일에 없음)
HIGH_BOOK = "9900000000042"  # HIGH, 동화·그림책
SAMPLE_BOOK = "9790000000001"  # [샘플] 책 (source_group 없음)


def _rows():
    return list(csv.DictReader(io.StringIO(DEMAND_TEXT, newline="")))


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


def _parsed(text_value: str = DEMAND_TEXT):
    rows, errors = parse_genre_demand_csv(text_value)
    assert errors == []
    return rows


def _write(tmp_path, content: str | bytes) -> str:
    path = tmp_path / "demand.csv"
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return str(path)


@pytest.fixture
def session_factory(auth_db_factory):
    """외래키 검사가 켜진 [샘플] DB + 가짜 실데이터 책 6권"""
    with auth_db_factory() as s:
        books, errors = parse_books_csv(BOOKS_TEXT)
        assert errors == []
        load_books(s, books)
    return auth_db_factory


def _table(s: Session) -> list[tuple]:
    """표 내용 전체 (loaded_at 빼고), (isbn13, genre) 순"""
    cols = [c.name for c in GenreDemandScore.__table__.columns if c.name != "loaded_at"]
    return [tuple(getattr(r, c) for c in cols)
            for r in s.scalars(select(GenreDemandScore).order_by(GenreDemandScore.isbn13, GenreDemandScore.genre))]


# ---------- 검사 1: 글자만 ----------


def test_가짜_CSV_4줄_통과():
    rows = _parsed()
    assert [(r.isbn13, r.genre, r.demand_percentile_within_genre) for r in rows] == [
        (SF_BOOK, "SF", 0.9), (TWO_GENRES, "로맨스", 0.4), (TWO_GENRES, "SF", 0.75), (HEALING, "일상·힐링", 0.0),
    ]
    assert rows[0].genre_candidate_count == 47 and rows[0].as_of_date == date(2025, 12, 31)
    assert rows[3].score_status == "REVIEW_PENDING"  # 줄마다 다른 상태는 그대로


def test_BOM이_있어도_같은_결과():
    assert parse_genre_demand_csv(chr(0xFEFF) + DEMAND_TEXT) == parse_genre_demand_csv(DEMAND_TEXT)


def test_점수_0과_1은_통과():
    assert _parsed(_with(0, demand_percentile_within_genre="1"))[0].demand_percentile_within_genre == 1.0
    assert _parsed(_with(0, demand_percentile_within_genre="0"))[0].demand_percentile_within_genre == 0.0


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"demand_percentile_within_genre": "1.01"}, "0~1 사이"),
        ({"demand_percentile_within_genre": "-0.1"}, "0~1 사이"),
        ({"demand_percentile_within_genre": "nan"}, "숫자여야"),
        ({"demand_percentile_within_genre": "inf"}, "숫자여야"),
        ({"demand_percentile_within_genre": "높음"}, "숫자여야"),
        ({"demand_percentile_within_genre": ""}, "demand_percentile_within_genre이 비어"),
        ({"isbn13": "990000000001"}, "13자리"),
        ({"isbn13": "9.9E+12"}, "엑셀"),
        ({"genre": ""}, "genre이 비어"),
        ({"genre_candidate_count": "0"}, "1 이상의 정수"),
        ({"genre_candidate_count": "47.0"}, "1 이상의 정수"),
        ({"genre_candidate_count": "-3"}, "1 이상의 정수"),
        ({"score_status": ""}, "score_status이 비어"),
        ({"score_status": "S" * 41}, "40자 이하"),
    ],
)
def test_줄_오류(changes, reason):
    rows, errors = parse_genre_demand_csv(_with(0, **changes))
    assert len(errors) == 1 and errors[0].line == 2
    assert reason in errors[0].reason
    assert len(rows) == 3


@pytest.mark.parametrize("bad", ["2025/12/31", "2025-02-30", "어제"])
def test_날짜_형식_오류(bad):
    """모든 줄을 같은 틀린 날짜로 (한 줄만 바꾸면 "한 판" 검사도 같이 걸림)"""
    rows, errors = parse_genre_demand_csv(_csv_text([dict(r, as_of_date=bad) for r in _rows()]))
    assert rows == [] and len(errors) == 4
    assert all(e.reason == "as_of_date는 YYYY-MM-DD 날짜여야 해요" for e in errors)


def test_같은_isbn_genre는_오류_다른_장르는_통과():
    _, errors = parse_genre_demand_csv(_with(2, genre="로맨스"))  # 028 로맨스가 두 번
    assert len(errors) == 1 and "3번째 줄과 같아요" in errors[0].reason
    assert len(_parsed()) == 4  # 원래 파일: 028 은 로맨스 · SF 두 줄이라 통과


@pytest.mark.parametrize(
    "name",
    ["demand_model_version", "ranking_population_id", "dataset_version",
     "normalization_version", "as_of_date", "prediction_period"],
)
def test_한_파일은_한_판(name):
    other = "2025-11-30" if name == "as_of_date" else "other-value"
    _, errors = parse_genre_demand_csv(_with(3, **{name: other}))
    assert len(errors) == 1 and f"{name}이 앞 줄들과 달라요" in errors[0].reason


@pytest.mark.parametrize(
    "header, reason",
    [
        (",".join(COLUMNS[:-1]), "빠진 칸: score_status"),
        (",".join(COLUMNS) + ",demand_score", "모르는 칸: demand_score"),
        (",".join(COLUMNS) + ",genre", "두 번 나온 칸: genre"),
    ],
)
def test_머리줄_오류(header, reason):
    rows, errors = parse_genre_demand_csv(header + "\n")
    assert rows == [] and errors[0].line == 1 and reason in errors[0].reason


def test_옛_수요_CSV_모양은_머리줄_오류():
    old = "isbn13,predicted_demand,demand_score,model_version,generated_at,prediction_start,prediction_end\n"
    _, errors = parse_genre_demand_csv(old)
    assert "빠진 칸" in errors[0].reason and "모르는 칸" in errors[0].reason


def test_빈_파일과_데이터_없는_파일():
    assert "비어 있어요" in parse_genre_demand_csv("")[1][0].reason
    assert "데이터 줄이 없어요" in parse_genre_demand_csv(",".join(COLUMNS) + "\n")[1][0].reason


# ---------- 검사 2: 책 표와 대조 ----------


def test_책_표와_대조_통과(session_factory):
    with session_factory() as s:
        assert check_against_books(s, _parsed()) == []


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"isbn13": "9900000000097"}, "책 표에 없는"),
        ({"isbn13": HIGH_BOOK, "genre": "동화·그림책"}, "LOW 책이 아니에요"),
        ({"isbn13": SAMPLE_BOOK}, "LOW 책이 아니에요"),
        ({"genre": "로맨스"}, "그 책의 장르"),  # SF 책에 로맨스 점수
        ({"genre": "판타지"}, "그 책의 장르"),  # 14개 밖 장르
        ({"isbn13": POEM, "genre": "SF"}, "그 책의 장르"),
    ],
)
def test_책_표와_안_맞는_줄은_오류(session_factory, changes, reason):
    rows = _parsed(_with(0, **changes))
    with session_factory() as s:
        errors = check_against_books(s, rows)
    assert len(errors) == 1 and errors[0].line == 2 and reason in errors[0].reason


def test_dataset_version이_책과_다르면_오류(session_factory):
    rows = _parsed(_csv_text([dict(r, dataset_version="other-version") for r in _rows()]))  # 파일 안은 한 판
    with session_factory() as s:
        errors = check_against_books(s, rows)
    assert len(errors) == 4 and all("dataset_version이 책 표의 값과 달라요" in e.reason for e in errors)


# ---------- 쓰기: 표 전체 교체 ----------


def test_정상_쓰기와_칸_보존(session_factory):
    with session_factory() as s:
        assert load_rows(s, _parsed()) == 4
        table = {(r.isbn13, r.genre): r for r in s.scalars(select(GenreDemandScore))}
        assert set(table) == {(SF_BOOK, "SF"), (TWO_GENRES, "로맨스"), (TWO_GENRES, "SF"), (HEALING, "일상·힐링")}
        row = table[(TWO_GENRES, "SF")]
        assert row.demand_percentile_within_genre == 0.75 and row.genre_candidate_count == 47
        assert (row.demand_model_version, row.ranking_population_id, row.normalization_version) == (
            "fake_demand_model", "fake-population-001", "method-A-midrank-v1")
        assert (row.dataset_version, row.as_of_date, row.prediction_period) == (
            "fake-v3-test", date(2025, 12, 31), "2026-01_to_2026-10")
        assert table[(HEALING, "일상·힐링")].score_status == "REVIEW_PENDING"
        assert row.loaded_at is not None


def test_교체하면_이전_줄은_없음(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        load_rows(s, _parsed(_csv_text([dict(_rows()[0], demand_percentile_within_genre="0.1")])))
        assert _table(s) == [(SF_BOOK, "SF", 0.1, 47, "fake_demand_model", "fake-population-001",
                              "fake-v3-test", "method-A-midrank-v1", date(2025, 12, 31),
                              "2026-01_to_2026-10", "VERIFIED_RETROSPECTIVE")]


def test_다시_돌려도_같은_결과(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        first = _table(s)
        load_rows(s, _parsed())
        assert _table(s) == first


def test_쓸_줄이_0개면_멈추고_표_그대로(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        before = _table(s)
        with pytest.raises(ValueError, match="0개"):
            load_rows(s, [])
        assert _table(s) == before


def test_책_표와_안_맞으면_load_rows도_안씀(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        before = _table(s)
        with pytest.raises(ValueError, match="책 표와 안 맞는 줄이 1개"):
            load_rows(s, _parsed(_with(1, genre="SF", isbn13=HEALING)))
        assert _table(s) == before


def test_dry_run은_쓰지_않음(session_factory):
    with session_factory() as s:
        assert load_rows(s, _parsed(), dry_run=True) == 4
        assert _table(s) == []


def test_쓰다가_실패하면_이전_표_그대로(session_factory, monkeypatch):
    with session_factory() as s:
        load_rows(s, _parsed())
        before = _table(s)

        def broken_commit():
            raise RuntimeError("DB 연결 끊김 흉내")

        monkeypatch.setattr(s, "commit", broken_commit)
        with pytest.raises(RuntimeError):
            load_rows(s, _parsed(_csv_text(_rows()[:1])))
        monkeypatch.undo()
        s.expire_all()
        assert _table(s) == before


def test_기존_demand_scores는_건드리지_않음(session_factory):
    with session_factory() as s:
        before = s.scalar(select(func.count()).select_from(DemandScore))
        load_rows(s, _parsed())
        assert s.scalar(select(func.count()).select_from(DemandScore)) == before


def test_책을_지우면_수요_줄도_지워짐(session_factory):
    with session_factory() as s:
        load_rows(s, _parsed())
        for holding in s.scalars(select(Holding).where(Holding.isbn13 == TWO_GENRES)):
            s.delete(holding)  # 소장 줄은 같이 지워지지 않아서 먼저 지움
        s.flush()
        s.delete(s.get(Book, TWO_GENRES))
        s.commit()
        s.expire_all()
        assert sorted(s.scalars(select(GenreDemandScore.isbn13)).all()) == [SF_BOOK, HEALING]  # 011 · 035


# ---------- main (명령줄) ----------


def test_main_정상과_출력(tmp_path, session_factory, capsys):
    path = _write(tmp_path, chr(0xFEFF) + DEMAND_TEXT)
    assert main([path], session_factory) == 0
    out = capsys.readouterr().out
    assert hashlib.sha256((chr(0xFEFF) + DEMAND_TEXT).encode("utf-8")).hexdigest() in out
    assert "4줄 · 책 3권" in out and "dataset_version: fake-v3-test" in out
    assert "교체했어요: 4줄" in out
    with session_factory() as s:
        assert len(_table(s)) == 4


def test_main_dry_run(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, DEMAND_TEXT), "--dry-run"], session_factory) == 0
    assert "[dry-run] 검사 2(책 표 대조)도 통과" in capsys.readouterr().out
    with session_factory() as s:
        assert _table(s) == []


@pytest.mark.parametrize(
    "content",
    [
        _with(1, demand_percentile_within_genre="2"),  # 검사 1 오류
        _with(1, isbn13="9900000000097"),  # 검사 2 오류 (책 표에 없음)
    ],
)
def test_main_오류가_하나라도_있으면_이전_표_그대로(tmp_path, session_factory, capsys, content):
    with session_factory() as s:
        load_rows(s, _parsed())
        before = _table(s)
    assert main([_write(tmp_path, content)], session_factory) == 1
    out = capsys.readouterr().out
    assert "아무것도 쓰지 않았어요" in out and "3번째 줄" in out
    with session_factory() as s:
        assert _table(s) == before


def test_main_expect_sha256(tmp_path, session_factory, capsys):
    path = _write(tmp_path, DEMAND_TEXT)
    assert main([path, "--expect-sha256", "f" * 64], session_factory) == 1
    assert "기대한 값과 달라요" in capsys.readouterr().out
    sha = hashlib.sha256(DEMAND_TEXT.encode("utf-8")).hexdigest()
    assert main([path, "--expect-sha256", sha], session_factory) == 0


def test_main_UTF8이_아니면_실패(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, DEMAND_TEXT.encode("cp949"))], session_factory) == 1
    assert "UTF-8" in capsys.readouterr().out


def test_main_출력에_값이_없다(tmp_path, session_factory, capsys):
    main([_write(tmp_path, _with(0, demand_percentile_within_genre="0.777", isbn13="9900000000097"))], session_factory)
    main([_write(tmp_path, _with(1, genre="비밀장르"))], session_factory)
    out = capsys.readouterr().out
    for value in ["0.777", "9900000000097", "비밀장르", SF_BOOK, TWO_GENRES]:
        assert value not in out


# ---------- 표 모양 ----------


def test_표_칸과_복합키_외래키():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    columns = {c["name"]: c["nullable"] for c in insp.get_columns("genre_demand_scores")}
    assert set(columns) == set(COLUMNS) | {"loaded_at"}  # CSV 11칸 + 불러온 시각
    assert not any(columns.values())  # 모두 비워 둘 수 없음
    assert insp.get_pk_constraint("genre_demand_scores")["constrained_columns"] == ["isbn13", "genre"]
    fk = insp.get_foreign_keys("genre_demand_scores")[0]
    assert fk["referred_table"] == "books" and fk["options"].get("ondelete") == "CASCADE"


def test_create_tables가_이미_있는_DB에_새_수요_표만_추가():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    others = [t for t in GenreDemandScore.metadata.sorted_tables if t.name != "genre_demand_scores"]
    GenreDemandScore.metadata.create_all(engine, tables=others)

    created, existing = create_missing_tables(engine)

    assert created == ["genre_demand_scores"]
    assert "demand_scores" in existing  # 기존 수요 표는 그대로 남음 (결정기록 L6 ⑥)
