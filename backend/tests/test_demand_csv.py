"""L4 2단계: 수요 점수 표(demand_scores)와 CSV 불러오기(scripts/load_demand_csv.py) 테스트

- 검사 함수(parse_demand_csv)는 파일·DB 없이 글자만으로 시험한다
- 쓰기(load_rows)·실행(main)은 메모리 DB([샘플] 책 5권)로 시험한다
"""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Book, BookshelfItem, DemandScore, Holding, Library, OAuthAccount, PopularitySnapshot, User, UserSession
from scripts.create_tables import create_missing_tables
from scripts.load_demand_csv import COLUMNS, load_rows, main, parse_demand_csv
from scripts.seed_sample import seed

B1, B2, B3 = "9790000000001", "9790000000002", "9790000000003"  # [샘플] DB에 있는 책
NOT_IN_DB = "9791111111111"
HEADER = ",".join(COLUMNS)


def line(isbn13=B1, predicted="12.5", score="0.8", version="demand-v1",
         generated="2026-11-25T09:00:00+09:00", start="2026-12-01", end="2026-12-31") -> str:
    return ",".join([isbn13, predicted, score, version, generated, start, end])


def csv_text(*lines: str, header: str = HEADER) -> str:
    return "\n".join([header, *lines]) + "\n"


def only_error(text: str):
    """오류가 딱 하나인지 보고 그 오류를 돌려준다"""
    rows, errors = parse_demand_csv(text)
    assert len(errors) == 1, errors
    return errors[0]


def count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(DemandScore))


# ---------- 검사: 정상 ----------


def test_정상_두줄():
    rows, errors = parse_demand_csv(csv_text(line(B1), line(B2, score="0.25")))
    assert errors == []
    assert [r.isbn13 for r in rows] == [B1, B2]
    first = rows[0]
    assert first.predicted_demand == 12.5
    assert first.demand_score == 0.8
    assert first.model_version == "demand-v1"
    assert first.generated_at == datetime(2026, 11, 25, 0, 0, tzinfo=timezone.utc)  # +09:00 → UTC
    assert (first.prediction_start, first.prediction_end) == (date(2026, 12, 1), date(2026, 12, 31))


def test_BOM_있어도_통과():
    rows, errors = parse_demand_csv(chr(0xFEFF) + csv_text(line()))
    assert errors == [] and len(rows) == 1


def test_머리줄_순서가_달라도_통과():
    header = ",".join(reversed(COLUMNS))
    values = ",".join(reversed(line().split(",")))
    rows, errors = parse_demand_csv(csv_text(values, header=header))
    assert errors == []
    assert rows[0].isbn13 == B1 and rows[0].demand_score == 0.8


def test_시간대_없는_시각은_UTC로():
    rows, _ = parse_demand_csv(csv_text(line(generated="2026-11-25T09:00:00")))
    assert rows[0].generated_at == datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc)


def test_윈도우_줄바꿈과_빈줄():
    text = "\r\n".join([HEADER, line(B1), "", line(B2)]) + "\r\n"
    rows, errors = parse_demand_csv(text)
    assert errors == [] and [r.isbn13 for r in rows] == [B1, B2]


@pytest.mark.parametrize("score", ["0", "1", "0.0", "1.0"])
def test_점수_경계값은_통과(score):
    _, errors = parse_demand_csv(csv_text(line(score=score)))
    assert errors == []


# ---------- 검사: 머리줄 ----------


def test_머리줄_칸이_빠지면_오류():
    header = ",".join(COLUMNS[:-1])
    error = only_error(csv_text(",".join(line().split(",")[:-1]), header=header))
    assert error.line == 1
    assert "빠진 칸: prediction_end" in error.reason


def test_모르는_칸이_있으면_오류():
    error = only_error(csv_text(line() + ",x", header=HEADER + ",note"))
    assert error.line == 1
    assert "모르는 칸: note" in error.reason


def test_같은_칸이_두번이면_오류():
    error = only_error(csv_text(line() + ",0.1", header=HEADER + ",demand_score"))
    assert "두 번 나온 칸: demand_score" in error.reason


def test_빈_파일과_데이터_없는_파일():
    assert only_error("").reason == "파일이 비어 있어요"
    assert "데이터 줄이 없어요" in only_error(csv_text()).reason


# ---------- 검사: 줄마다 ----------


@pytest.mark.parametrize("isbn13", ["9.79E+12", "9.79e+12", "9790000000001.0"])
def test_엑셀로_바뀐_isbn(isbn13):
    error = only_error(csv_text(line(isbn13=isbn13)))
    assert error.line == 2
    assert "엑셀로 저장하면서 바뀐 것 같아요" in error.reason


@pytest.mark.parametrize("isbn13", ["979000000001", "97900000000011", "979000000000A", " 9790000000001", ""])
def test_13자리_숫자가_아닌_isbn(isbn13):
    assert "13자리 숫자" in only_error(csv_text(line(isbn13=isbn13))).reason


@pytest.mark.parametrize("score", ["1.1", "-0.1", "abc", "nan", "inf", ""])
def test_점수가_0에서_1_밖이거나_숫자가_아니면_오류(score):
    assert "demand_score" in only_error(csv_text(line(score=score))).reason


@pytest.mark.parametrize("predicted", ["-1", "abc", "nan"])
def test_수요_예측이_음수거나_숫자가_아니면_오류(predicted):
    assert "predicted_demand" in only_error(csv_text(line(predicted=predicted))).reason


def test_수요_예측_0은_통과():
    assert parse_demand_csv(csv_text(line(predicted="0")))[1] == []


@pytest.mark.parametrize("field,value", [
    ("start", "2026/12/01"), ("start", "20261201"), ("end", "2026-02-30"), ("end", ""),
    ("generated", "어제"), ("generated", "2026-13-01T00:00:00"),
])
def test_날짜_형식이_틀리면_오류(field, value):
    error = only_error(csv_text(line(**{field: value})))
    assert {"start": "prediction_start", "end": "prediction_end", "generated": "generated_at"}[field] in error.reason


def test_시작이_끝보다_늦으면_오류():
    error = only_error(csv_text(line(start="2026-12-31", end="2026-12-01")))
    assert "prediction_start가 prediction_end보다 늦어요" in error.reason


def test_같은_날_시작과_끝은_통과():
    assert parse_demand_csv(csv_text(line(start="2026-12-01", end="2026-12-01")))[1] == []


@pytest.mark.parametrize("version", ["", "   ", "v" * 51])
def test_model_version이_비거나_너무_길면_오류(version):
    assert "model_version" in only_error(csv_text(line(version=version))).reason


def test_파일_안_같은_isbn은_오류():
    error = only_error(csv_text(line(B1), line(B2), line(B1)))
    assert error.line == 4
    assert "2번째 줄과 같아요" in error.reason


def test_칸_수가_다르면_오류():
    assert "칸 수" in only_error(csv_text(line() + ",남는칸")).reason


def test_오류는_모든_줄을_모아서_알려준다():
    rows, errors = parse_demand_csv(csv_text(line(B1), line(B2, score="2"), line(B3, start="x")))
    assert [e.line for e in errors] == [3, 4]
    assert [r.isbn13 for r in rows] == [B1]  # 통과한 줄이 있어도 오류가 있으면 쓰지 않아야 함 (main이 막음)


def test_오류_메시지에_입력_값이_없다():
    secret_version = "비밀버전-xyz"
    _, errors = parse_demand_csv(csv_text(
        line(isbn13="9.79E+12", predicted="-77.7", score="3.1415", version=secret_version,
             generated="엉뚱한시각", start="2099-09-09", end="2000-01-01"),
    ))
    message = " ".join(str(e) for e in errors)
    for value in ["9.79E+12", "-77.7", "3.1415", "엉뚱한시각", "2099-09-09", "2000-01-01"]:
        assert value not in message


# ---------- 쓰기 (메모리 DB) ----------


def rows_of(*lines: str):
    rows, errors = parse_demand_csv(csv_text(*lines))
    assert errors == []
    return rows


def test_정상_불러오기(db):
    result = load_rows(db, rows_of(line(B1), line(B2, score="0.3")))

    assert (result.written, result.skipped_missing) == (2, 0)
    saved = db.get(DemandScore, B2)
    assert saved.demand_score == 0.3 and saved.model_version == "demand-v1"
    assert saved.prediction_start == date(2026, 12, 1)
    assert saved.loaded_at is not None  # 서버가 넣는 칸


def test_DB에_없는_책은_건너뛰고_개수만(db):
    result = load_rows(db, rows_of(line(B1), line(NOT_IN_DB)))
    assert (result.written, result.skipped_missing) == (1, 1)
    assert db.scalars(select(DemandScore.isbn13)).all() == [B1]


def test_전체_교체_예전_줄은_사라짐(db):
    load_rows(db, rows_of(line(B1, version="old"), line(B2, version="old")))
    load_rows(db, rows_of(line(B2, version="new"), line(B3, version="new")))
    db.expire_all()

    assert sorted(db.scalars(select(DemandScore.isbn13))) == [B2, B3]  # B1(예전 파일에만 있음) 사라짐
    assert set(db.scalars(select(DemandScore.model_version))) == {"new"}  # 버전이 섞이지 않음


def test_쓸_줄이_0개면_오류_기존_표_그대로(db):
    load_rows(db, rows_of(line(B1, version="old")))

    with pytest.raises(ValueError, match="한 권도 없어서"):
        load_rows(db, rows_of(line(NOT_IN_DB), line("9792222222222")))
    db.expire_all()
    assert db.scalars(select(DemandScore.model_version)).all() == ["old"]  # 표가 비지 않음


def test_쓸_줄이_0개면_dry_run도_오류(db):
    with pytest.raises(ValueError):
        load_rows(db, rows_of(line(NOT_IN_DB)), dry_run=True)


def test_dry_run은_쓰지_않음(db):
    load_rows(db, rows_of(line(B1, version="old")))
    result = load_rows(db, rows_of(line(B2), line(B3)), dry_run=True)
    db.expire_all()

    assert result.written == 2
    assert db.scalars(select(DemandScore.isbn13)).all() == [B1]


# ---------- 실행 main (파일 + 메모리 DB) ----------


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    from app.db import Base

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as s:
        seed(s)
    return factory


def write(tmp_path, text: str, encoding="utf-8"):
    path = tmp_path / "demand.csv"
    path.write_bytes(text.encode(encoding))
    return str(path)


def test_main_정상(tmp_path, session_factory, capsys):
    path = write(tmp_path, chr(0xFEFF) + csv_text(line(B1), line(NOT_IN_DB)))
    assert main([path], session_factory) == 0
    out = capsys.readouterr().out
    assert "1줄" in out and "건너뛴 줄: 1개" in out
    with session_factory() as s:
        assert count(s) == 1


def test_main_오류가_하나라도_있으면_아무것도_안씀(tmp_path, session_factory, capsys):
    with session_factory() as s:
        load_rows(s, rows_of(line(B1, version="old")))

    path = write(tmp_path, csv_text(line(B2), line(B3, score="9")))
    assert main([path], session_factory) == 1

    out = capsys.readouterr().out
    assert "아무것도 쓰지 않았어요" in out and "3번째 줄" in out
    with session_factory() as s:
        assert s.scalars(select(DemandScore.isbn13)).all() == [B1]  # 예전 표 그대로


def test_main_쓸_줄이_0개면_실패(tmp_path, session_factory, capsys):
    path = write(tmp_path, csv_text(line(NOT_IN_DB)))
    assert main([path], session_factory) == 1
    assert "한 권도 없어서" in capsys.readouterr().out


def test_main_dry_run(tmp_path, session_factory, capsys):
    path = write(tmp_path, csv_text(line(B1)))
    assert main([path, "--dry-run"], session_factory) == 0
    assert "[dry-run]" in capsys.readouterr().out
    with session_factory() as s:
        assert count(s) == 0


def test_main_UTF8이_아니면_실패(tmp_path, session_factory, capsys):
    path = write(tmp_path, csv_text(line(version="수요모델")), encoding="cp949")
    assert main([path], session_factory) == 1
    assert "UTF-8" in capsys.readouterr().out


def test_main_출력에_값이_없다(tmp_path, session_factory, capsys):
    path = write(tmp_path, csv_text(line(B1, score="0.777", version="비밀버전"), line(B2, predicted="-5")))
    main([path], session_factory)
    out = capsys.readouterr().out
    for value in [B1, B2, "0.777", "비밀버전", "-5"]:
        assert value not in out


# ---------- 표 모양 ----------


def test_표_칸과_기본키_외래키():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    columns = {c["name"]: c["nullable"] for c in insp.get_columns("demand_scores")}
    assert set(columns) == {
        "isbn13", "predicted_demand", "demand_score", "model_version",
        "generated_at", "prediction_start", "prediction_end", "loaded_at",
    }
    assert not any(columns.values())  # 모두 비워 둘 수 없음
    assert insp.get_pk_constraint("demand_scores")["constrained_columns"] == ["isbn13"]
    fk = insp.get_foreign_keys("demand_scores")[0]
    assert fk["referred_table"] == "books"
    assert fk["options"].get("ondelete") == "CASCADE"


def test_책을_지우면_수요_줄도_지워짐(fk_db):
    no_holding = "9790000000005"  # [샘플] 숲의 과학: 소장 줄이 없어서 바로 지울 수 있는 책
    load_rows(fk_db, rows_of(line(no_holding), line(B3)))
    fk_db.delete(fk_db.get(Book, no_holding))
    fk_db.commit()
    fk_db.expire_all()

    assert fk_db.scalars(select(DemandScore.isbn13)).all() == [B3]


def test_create_tables는_demand_scores만_추가():
    """L3까지의 표 8개가 있는 DB에 create_tables를 다시 돌리면 demand_scores만 새로 생긴다"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    old = [m.__table__ for m in (Library, Book, Holding, PopularitySnapshot, User, UserSession, BookshelfItem, OAuthAccount)]
    Library.metadata.create_all(engine, tables=old)
    with Session(engine) as s:
        seed(s)

    created, existing = create_missing_tables(engine)

    # L6 3단계 허락(작업지시서 2장, 11/29): 그 뒤에 생긴 새 수요 표 genre_demand_scores 도 같이 생김
    # L9 1단계 허락(12/01): 도서별 태그 표 book_tags 도 같이 생김
    # L10 2단계 허락(12/02): 대출 가능 여부 표 availability_call_counts · book_availability 도 같이 생김
    # L11.2 2단계 허락(12/03): 추천 반응 표 recommendation_feedback 도 같이 생김
    # L11.4 2단계 허락(12/03): 저장한 취향 표 saved_preferences 도 같이 생김
    assert created == ["availability_call_counts", "book_availability", "book_tags", "demand_scores", "genre_demand_scores", "recommendation_feedback", "saved_preferences"]
    assert len(existing) == 8
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(Book)) == 5  # 기존 데이터 그대로
