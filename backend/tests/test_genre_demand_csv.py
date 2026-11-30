"""장르별 수요 표(genre_demand_scores) + 수요 로더(scripts.load_genre_demand_csv) 테스트
(L6 3단계 → L8 3단계: PM 통합 수요 파일 + 책 표의 장르 버튼, 결정기록 L8 ⑤ ⑥)

가짜 데이터
  - 책: tests/fixtures/book_master_fake.csv (LOW 4 · HIGH 2, test_books_csv 와 같은 파일)
  - 수요: tests/fixtures/demand_integrated_fake.csv (5줄 = LOW 3 · HIGH 2. 시·희곡 LOW 책 059 는 점수 없음)
  - 옛 형식 확인용: tests/fixtures/genre_demand_v3_fake.csv (L6 수요 CSV 11칸)
"""
import csv
import hashlib
import io
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import Book, DemandScore, GenreDemandScore, Holding
from scripts.create_tables import create_missing_tables
from scripts.load_books_csv import load_rows as load_books
from scripts.load_books_csv import parse_books_csv
from scripts.load_genre_demand_csv import (
    BOOKS_FIRST,
    COLUMNS,
    load_rows,
    main,
    parse_demand_csv,
    plan_rows,
)

FIXTURES = Path(__file__).parent / "fixtures"
BOOKS_TEXT = (FIXTURES / "book_master_fake.csv").read_text(encoding="utf-8")
DEMAND_TEXT = (FIXTURES / "demand_integrated_fake.csv").read_text(encoding="utf-8")
OLD_DEMAND_TEXT = (FIXTURES / "genre_demand_v3_fake.csv").read_text(encoding="utf-8")
BOOK_VERSION = "book-master-sha256-fake00000000"
SF_BOOK = "9900000000011"  # LOW, GB03 (세부 장르 SF), 점수 0.9
TWO_GENRES = "9900000000028"  # LOW, GB01 · GB03, 점수 2.5 (1보다 큼 = 월간 대출량)
HEALING = "9900000000035"  # LOW, GB05, 점수 0
POEM = "9900000000059"  # LOW, GB07 · GB05 · GB06, 수요 파일에 없음 (점수 없음)
HIGH_BOOK = "9900000000042"  # HIGH, 점수 3.1 (넣지 않음)
SAMPLE_BOOK = "9790000000001"  # [샘플] 책 (source_group 없음)
EXPECTED = [  # (isbn13, genre, 점수) — 점수 있는 LOW 책 × 그 책의 장르 버튼
    (SF_BOOK, "GB03", 0.9), (TWO_GENRES, "GB01", 2.5), (TWO_GENRES, "GB03", 2.5), (HEALING, "GB05", 0.0),
]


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


def _all(**changes) -> str:
    """모든 줄의 칸을 같은 값으로 (한 판 검사에 걸리지 않게)"""
    return _csv_text([dict(r, **changes) for r in _rows()])


def _parsed(text_value: str = DEMAND_TEXT):
    rows, errors = parse_demand_csv(text_value)
    assert errors == []
    return rows


def _write(tmp_path, content: str | bytes) -> str:
    path = tmp_path / "demand.csv"
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return str(path)


@pytest.fixture
def session_factory(auth_db_factory):
    """외래키 검사가 켜진 [샘플] DB + 새 도서 마스터 형식의 가짜 책 6권 (도서 먼저)"""
    with auth_db_factory() as s:
        books, errors = parse_books_csv(BOOKS_TEXT, BOOK_VERSION)
        assert errors == []
        load_books(s, books)
    return auth_db_factory


def _plan(s: Session, text_value: str = DEMAND_TEXT):
    return plan_rows(s, _parsed(text_value))


def _table(s: Session) -> list[tuple]:
    """표 내용 전체 (loaded_at 빼고), (isbn13, genre) 순"""
    cols = [c.name for c in GenreDemandScore.__table__.columns if c.name != "loaded_at"]
    return [tuple(getattr(r, c) for c in cols)
            for r in s.scalars(select(GenreDemandScore).order_by(GenreDemandScore.isbn13, GenreDemandScore.genre))]


# ---------- 검사 1: 글자만 ----------


def test_가짜_CSV_5줄_통과():
    rows = _parsed()
    assert [(r.isbn13, r.source_group, r.score) for r in rows] == [
        (SF_BOOK, "LOW", 0.9), (TWO_GENRES, "LOW", 2.5), (HEALING, "LOW", 0.0),
        (HIGH_BOOK, "HIGH", 3.1), ("9900000000066", "HIGH", 1.2),
    ]
    assert rows[0].as_of_date == date(2025, 12, 31) and rows[0].prediction_period == "2026-01-01~2026-10-31"
    assert rows[0].model == "fake_holdings_only"
    assert rows[2].score_source == "genre_rank_recovered"  # 줄마다 다른 출처는 그대로


def test_BOM이_있어도_같은_결과():
    assert parse_demand_csv(chr(0xFEFF) + DEMAND_TEXT) == parse_demand_csv(DEMAND_TEXT)


@pytest.mark.parametrize("value, expected", [("0", 0.0), ("1", 1.0), ("6.207982798414009", 6.207982798414009), ("12", 12.0)])
def test_점수는_0_이상_실수면_1보다_커도_통과(value, expected):
    """월간 대출량 예측이라 0~1 이 아님 (L6 의 0~1 검사를 바꿈, 결정기록 L8 ⑤)"""
    assert _parsed(_with(0, predicted_monthly_demand_selected=value))[0].score == expected


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"predicted_monthly_demand_selected": "-0.1"}, "0 이상이어야"),
        ({"predicted_monthly_demand_selected": "-0"}, None),  # -0 은 0 (통과) → 아래에서 따로 확인
        ({"predicted_monthly_demand_selected": "nan"}, "숫자여야"),
        ({"predicted_monthly_demand_selected": "NaN"}, "숫자여야"),
        ({"predicted_monthly_demand_selected": "inf"}, "숫자여야"),
        ({"predicted_monthly_demand_selected": "-inf"}, "숫자여야"),
        ({"predicted_monthly_demand_selected": "높음"}, "숫자여야"),
        ({"predicted_monthly_demand_selected": ""}, "predicted_monthly_demand_selected이 비어"),
        ({"predicted_monthly_demand_selected": "   "}, "predicted_monthly_demand_selected이 비어"),
        ({"isbn13": "990000000001"}, "13자리"),
        ({"isbn13": "9.9E+12"}, "엑셀"),
        ({"source_group": "MID"}, "LOW 또는 HIGH"),
        ({"source_group": ""}, "LOW 또는 HIGH"),
        ({"score_source": ""}, "score_source이 비어"),
        ({"score_source": "s" * 41}, "40자 이하"),
    ],
)
def test_줄_오류(changes, reason):
    rows, errors = parse_demand_csv(_with(0, **changes))
    if reason is None:
        assert errors == [] and rows[0].score == 0.0
        return
    assert len(errors) == 1 and errors[0].line == 2
    assert reason in errors[0].reason
    assert len(rows) == 4


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"prediction_cutoff": "2025/12/31"}, "prediction_cutoff는 YYYY-MM-DD"),
        ({"target_start": "2026-02-30"}, "target_start는 YYYY-MM-DD"),
        ({"target_end": "어제"}, "target_end는 YYYY-MM-DD"),
        ({"target_start": "2026-11-01"}, "target_start가 target_end보다 늦어요"),
        ({"selected_ranking_model": "m" * 61}, "60자 이하"),
        ({"selected_ranking_model": ""}, "selected_ranking_model이 비어"),
    ],
)
def test_모든_줄에_같은_틀린_값(changes, reason):
    """한 판 칸은 모든 줄을 같은 틀린 값으로 (한 줄만 바꾸면 "한 판" 검사도 같이 걸림)"""
    rows, errors = parse_demand_csv(_all(**changes))
    assert rows == [] and len(errors) == 5
    assert all(reason in e.reason for e in errors)


def test_같은_isbn이_두_줄이면_오류():
    _, errors = parse_demand_csv(_with(1, isbn13=SF_BOOK))
    assert len(errors) == 1 and "2번째 줄과 같아요" in errors[0].reason


@pytest.mark.parametrize("name", ["selected_ranking_model", "prediction_cutoff", "target_start", "target_end"])
def test_한_파일은_한_판(name):
    other = {"prediction_cutoff": "2025-11-30", "target_start": "2025-12-01", "target_end": "2026-11-30"}.get(
        name, "other-model")
    _, errors = parse_demand_csv(_with(3, **{name: other}))
    assert len(errors) == 1 and f"{name}이 앞 줄들과 달라요" in errors[0].reason


def test_쓰지_않는_칸은_값을_보지_않음():
    """weighted 점수 · 순위 · 연도는 비교용이라 읽지 않음 (작업지시서 0-3: weighted 모델은 쓰지 않음)"""
    assert len(_parsed(_with(0, predicted_monthly_demand_weighted="", integrated_rank_selected_model="x",
                             prediction_year=""))) == 5


@pytest.mark.parametrize(
    "header, reason",
    [
        (",".join(COLUMNS[:-1]), "빠진 칸: score_source"),
        (",".join(COLUMNS) + ",demand_score", "모르는 칸: demand_score"),
        (",".join(COLUMNS) + ",isbn13", "두 번 나온 칸: isbn13"),
    ],
)
def test_머리줄_오류(header, reason):
    rows, errors = parse_demand_csv(header + "\n")
    assert rows == [] and errors[0].line == 1 and reason in errors[0].reason


def test_옛_L6_수요_CSV는_알아듣는_오류로_멈춤():
    rows, errors = parse_demand_csv(OLD_DEMAND_TEXT)
    assert rows == [] and len(errors) == 1
    assert errors[0].reason.startswith("옛(L6) 수요 CSV 형식이에요")


def test_장르별_수요_파일은_통합_파일을_달라고_안내():
    header = ("isbn13,bookname,authors,genre_level,genre_id,genre_label,genre_match_weight,"
              "predicted_monthly_demand_weighted_model,predicted_monthly_demand_selected_model,"
              "actual_monthly_loan_rate_2026,integrated_rank_selected_model,rank_within_genre,"
              "rank_within_genre_weighted_model,rank_within_genre_selected_model\n")
    _, errors = parse_demand_csv(header)
    assert errors[0].reason.startswith("장르별 수요 파일이에요")


def test_옛_L4_수요_CSV_모양은_머리줄_오류():
    old = "isbn13,predicted_demand,demand_score,model_version,generated_at,prediction_start,prediction_end\n"
    _, errors = parse_demand_csv(old)
    assert "빠진 칸" in errors[0].reason and "모르는 칸" in errors[0].reason


def test_빈_파일과_데이터_없는_파일():
    assert "비어 있어요" in parse_demand_csv("")[1][0].reason
    assert "데이터 줄이 없어요" in parse_demand_csv(",".join(COLUMNS) + "\n")[1][0].reason


# ---------- 계획: 책 표와 맞춰 넣을 줄 (검사 2) ----------


def test_점수_있는_LOW_책_곱하기_장르_버튼(session_factory):
    with session_factory() as s:
        plan = _plan(s)
    assert plan.errors == [] and plan.stop_reason is None
    assert [(r.isbn13, r.genre, r.demand_percentile_within_genre) for r in plan.rows] == EXPECTED
    assert (plan.low_scored_books, plan.high_skipped, plan.low_without_score, plan.low_without_genre) == (3, 2, 1, 0)
    assert plan.per_genre == {"GB01": 1, "GB03": 2, "GB05": 1}
    assert plan.dataset_version == BOOK_VERSION


def test_점수_없는_책은_줄을_만들지_않음_0으로_채우지_않음(session_factory):
    """작업지시서 0-3. POEM(LOW, 장르 버튼 3개)은 점수가 없어서 줄이 하나도 없다"""
    with session_factory() as s:
        plan = _plan(s)
    assert POEM not in {r.isbn13 for r in plan.rows}
    assert all(r.demand_percentile_within_genre is not None for r in plan.rows)
    assert plan.low_without_score == 1


def test_장르는_major_장르_버튼만_세부_장르는_쓰지_않음(session_factory):
    """책의 세부 장르(detailed_genres_json: SF · 로맨스 …)는 줄이 되지 않고, major(GB) 만"""
    with session_factory() as s:
        plan = _plan(s)
    assert {r.genre for r in plan.rows} <= {"GB01", "GB02", "GB03", "GB04", "GB05", "GB06", "GB07"}
    assert "SF" not in {r.genre for r in plan.rows} and "로맨스" not in {r.genre for r in plan.rows}


def test_HIGH_줄은_넣지_않음(session_factory):
    with session_factory() as s:
        plan = _plan(s)
    assert HIGH_BOOK not in {r.isbn13 for r in plan.rows} and plan.high_skipped == 2


def test_장르별_후보_수와_버전_칸(session_factory):
    with session_factory() as s:
        plan = _plan(s)
    row = {(r.isbn13, r.genre): r for r in plan.rows}[(TWO_GENRES, "GB03")]
    assert row.genre_candidate_count == 2  # GB03 줄 = 011 · 028
    assert (row.demand_model_version, row.ranking_population_id, row.normalization_version) == (
        "fake_holdings_only", "LOW-major", "none-monthly-demand")
    assert (row.dataset_version, row.as_of_date, row.prediction_period, row.score_status) == (
        BOOK_VERSION, date(2025, 12, 31), "2026-01-01~2026-10-31", "genre_rank_crosschecked")


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"isbn13": "9900000000097"}, "책 표에 없는"),
        ({"isbn13": SAMPLE_BOOK}, "책 표에 없는"),  # 샘플 책은 실데이터가 아님
        ({"source_group": "HIGH"}, "책 표의 값과 달라요"),  # SF_BOOK 은 책 표에서 LOW
    ],
)
def test_책_표와_안_맞는_줄은_오류(session_factory, changes, reason):
    with session_factory() as s:
        plan = _plan(s, _with(0, **changes))
    assert len(plan.errors) == 1 and plan.errors[0].line == 2 and reason in plan.errors[0].reason


def test_HIGH_책을_LOW로_적으면_오류(session_factory):
    with session_factory() as s:
        plan = _plan(s, _with(3, source_group="LOW"))
    assert len(plan.errors) == 1 and plan.errors[0].line == 5


def test_장르_버튼이_없는_LOW_책이_있으면_도서_먼저(session_factory):
    """김경 추가 지시 2: 점수 있는 LOW 인데 GB 가 없으면 멈추고 "도서 마스터를 먼저 적재" (L6 판 책 흉내)"""
    with session_factory() as s:
        s.execute(update(Book).where(Book.isbn13 == SF_BOOK).values(major_genre_ids_json=None))
        s.commit()
        plan = _plan(s)
    assert plan.low_without_genre == 1
    assert plan.stop_reason and BOOKS_FIRST in plan.stop_reason


@pytest.mark.parametrize("versions", [
    {SF_BOOK: "nlp-master-sha256-5eba60ce8f49"},  # 한 권만 L6 판
    {i: "nlp-master-sha256-5eba60ce8f49" for i in (SF_BOOK, TWO_GENRES, HEALING, POEM)},  # LOW 모두 L6 판
])
def test_책_표가_새_도서_마스터_판이_아니면_도서_먼저(session_factory, versions):
    with session_factory() as s:
        for isbn13, version in versions.items():
            s.execute(update(Book).where(Book.isbn13 == isbn13).values(dataset_version=version))
        s.commit()
        plan = _plan(s)
    assert plan.stop_reason and "dataset_version" in plan.stop_reason and BOOKS_FIRST in plan.stop_reason
    assert plan.rows == []


# ---------- 쓰기: 표 전체 교체 ----------


def test_정상_쓰기와_칸_값(session_factory):
    with session_factory() as s:
        assert load_rows(s, _plan(s)) == 4
        table = _table(s)
    assert [(r[0], r[1], r[2]) for r in table] == sorted(EXPECTED)
    assert table[0][3:] == (2, "fake_holdings_only", "LOW-major", BOOK_VERSION, "none-monthly-demand",
                            date(2025, 12, 31), "2026-01-01~2026-10-31", "genre_rank_crosschecked")


def test_교체하면_이전_줄은_없음(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        only_one = _csv_text([dict(_rows()[0], predicted_monthly_demand_selected="0.1"), *_rows()[3:]])
        load_rows(s, _plan(s, only_one))
        assert [(r[0], r[1], r[2], r[3]) for r in _table(s)] == [(SF_BOOK, "GB03", 0.1, 1)]


def test_다시_돌려도_같은_결과(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        first = _table(s)
        load_rows(s, _plan(s))
        assert _table(s) == first


def test_쓸_줄이_0개면_멈추고_표_그대로(session_factory):
    """HIGH 줄만 있는 파일 → 넣을 줄 0개 → 표가 통째로 비지 않게 멈춤"""
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
        with pytest.raises(ValueError, match="0개"):
            load_rows(s, _plan(s, _csv_text(_rows()[3:])))
        assert _table(s) == before


@pytest.mark.parametrize("bad", ["error", "stop"])
def test_오류나_멈춤이_있으면_load_rows도_안씀(session_factory, bad):
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
        if bad == "error":
            plan = _plan(s, _with(0, isbn13="9900000000097"))
        else:
            s.execute(update(Book).where(Book.isbn13 == SF_BOOK).values(major_genre_ids_json="[]"))
            s.commit()
            plan = _plan(s)
        with pytest.raises(ValueError, match="아무것도 쓰지 않았어요"):
            load_rows(s, plan)
        assert _table(s) == before


def test_dry_run은_쓰지_않음(session_factory):
    with session_factory() as s:
        assert load_rows(s, _plan(s), dry_run=True) == 4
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


def test_기존_demand_scores는_건드리지_않음(session_factory):
    with session_factory() as s:
        before = s.scalar(select(func.count()).select_from(DemandScore))
        load_rows(s, _plan(s))
        assert s.scalar(select(func.count()).select_from(DemandScore)) == before


def test_책을_지우면_수요_줄도_지워짐(session_factory):
    with session_factory() as s:
        load_rows(s, _plan(s))
        for holding in s.scalars(select(Holding).where(Holding.isbn13 == TWO_GENRES)):
            s.delete(holding)  # 소장 줄은 같이 지워지지 않아서 먼저 지움
        s.flush()
        s.delete(s.get(Book, TWO_GENRES))
        s.commit()
        s.expire_all()
        assert sorted(s.scalars(select(GenreDemandScore.isbn13)).all()) == [SF_BOOK, HEALING]


# ---------- main (명령줄) ----------


def test_main_정상과_출력(tmp_path, session_factory, capsys):
    path = _write(tmp_path, chr(0xFEFF) + DEMAND_TEXT)
    assert main([path], session_factory) == 0
    out = capsys.readouterr().out
    assert hashlib.sha256((chr(0xFEFF) + DEMAND_TEXT).encode("utf-8")).hexdigest() in out
    assert "검사 1 통과: 5줄 (LOW 3 · HIGH 2)" in out
    assert "모델 fake_holdings_only · 기준일 2025-12-31 · 기간 2026-01-01~2026-10-31" in out
    assert f"책 표 dataset_version: {BOOK_VERSION}" in out
    assert "교체했어요: 4줄" in out
    with session_factory() as s:
        assert len(_table(s)) == 4


def test_main_dry_run_보고(tmp_path, session_factory, capsys):
    """김경 추가 지시 2: dry-run 보고에 "점수 있는 LOW 인데 GB 가 없는 책 수" (0이어야 정상)"""
    assert main([_write(tmp_path, DEMAND_TEXT), "--dry-run"], session_factory) == 0
    out = capsys.readouterr().out
    assert "[dry-run] 점수 있는 LOW 책 3권 → 넣을 줄 4줄" in out
    assert "장르 버튼별 줄 수: GB01 1 · GB03 2 · GB05 1" in out
    assert "HIGH 줄 2개는 넣지 않음" in out
    assert "점수 없는 LOW 책 1권은 줄을 만들지 않음 (0으로 채우지 않음)" in out
    assert "점수 있는 LOW 인데 장르 버튼(GB)이 없는 책: 0권 (0이어야 정상)" in out
    assert "[dry-run] 검사 2(책 표 대조)도 통과 — 쓸 줄 4개" in out
    with session_factory() as s:
        assert _table(s) == []


def test_main_도서를_먼저_안_불렀으면_안내하고_표_그대로(tmp_path, session_factory, capsys):
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
        s.execute(update(Book).where(Book.isbn13 == HEALING).values(major_genre_ids_json=None))
        s.commit()
    assert main([_write(tmp_path, DEMAND_TEXT), "--dry-run"], session_factory) == 1
    out = capsys.readouterr().out
    assert "장르 버튼(GB)이 없는 책: 1권 (0이어야 정상)" in out
    assert "도서 마스터를 먼저 적재해 주세요" in out
    with session_factory() as s:
        assert _table(s) == before


@pytest.mark.parametrize(
    "content, line",
    [
        (_with(1, predicted_monthly_demand_selected="-2"), "3번째 줄"),  # 검사 1 오류 (음수)
        (_with(1, predicted_monthly_demand_selected="nan"), "3번째 줄"),  # 검사 1 오류 (NaN)
        (_with(1, isbn13="9900000000097"), "3번째 줄"),  # 검사 2 오류 (책 표에 없음)
    ],
    ids=["음수", "NaN", "책_표에_없음"],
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


def test_main_옛_형식_파일은_안내하고_표_그대로(tmp_path, session_factory, capsys):
    with session_factory() as s:
        load_rows(s, _plan(s))
        before = _table(s)
    assert main([_write(tmp_path, OLD_DEMAND_TEXT)], session_factory) == 1
    assert "옛(L6) 수요 CSV 형식이에요" in capsys.readouterr().out
    with session_factory() as s:
        assert _table(s) == before


def test_main_expect_sha256(tmp_path, session_factory, capsys):
    path = _write(tmp_path, DEMAND_TEXT)
    assert main([path, "--expect-sha256", "f" * 64], session_factory) == 1
    assert "기대한 값과 달라요" in capsys.readouterr().out
    with session_factory() as s:
        assert _table(s) == []  # SHA 가 다르면 아무것도 안 씀
    sha = hashlib.sha256(DEMAND_TEXT.encode("utf-8")).hexdigest()
    assert main([path, "--expect-sha256", sha], session_factory) == 0


def test_main_UTF8이_아니면_실패(tmp_path, session_factory, capsys):
    assert main([_write(tmp_path, ("가" + DEMAND_TEXT).encode("cp949"))], session_factory) == 1
    assert "UTF-8" in capsys.readouterr().out


def test_main_출력에_값이_없다(tmp_path, session_factory, capsys):
    main([_write(tmp_path, _with(0, predicted_monthly_demand_selected="0.777", isbn13="9900000000097"))],
         session_factory)
    main([_write(tmp_path, _with(1, score_source="비밀출처"))], session_factory)
    main([_write(tmp_path, DEMAND_TEXT), "--dry-run"], session_factory)
    out = capsys.readouterr().out
    for value in ["0.777", "2.5", "9900000000097", "비밀출처", SF_BOOK, TWO_GENRES]:
        assert value not in out


# ---------- 표 모양 (바꾸지 않음) ----------


def test_표_칸과_복합키_외래키는_L6_그대로():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    columns = {c["name"]: c["nullable"] for c in insp.get_columns("genre_demand_scores")}
    assert set(columns) == {
        "isbn13", "genre", "demand_percentile_within_genre", "genre_candidate_count", "demand_model_version",
        "ranking_population_id", "dataset_version", "normalization_version", "as_of_date", "prediction_period",
        "score_status", "loaded_at",
    }  # L6 의 11칸 + 불러온 시각 (결정기록 L8 ⑤: 표 변경 없음)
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
