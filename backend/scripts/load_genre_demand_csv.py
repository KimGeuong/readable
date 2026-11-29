"""PM v3 장르별 수요 CSV를 genre_demand_scores 표에 불러오는 스크립트 (L6 3단계)

실행 (backend 폴더 또는 Docker 안에서) — 먼저 책을 불러 둔다 (scripts.load_books_csv)
    검사만:   python -m scripts.load_genre_demand_csv <파일> --dry-run
    불러오기: python -m scripts.load_genre_demand_csv <파일>
    SHA 확인: python -m scripts.load_genre_demand_csv <파일> --expect-sha256 <64글자>   (다르면 멈춤)

규칙 (결정기록 L6 ⑥ ⑧)
- UTF-8 (BOM 허용). 머리줄은 정확히 11칸 (순서는 달라도 됨): COLUMNS
- 검사 1 (글자만): ISBN 13자리 · 점수 0~1 · 후보 수 양의 정수 · 날짜 · 빈 칸 · 길이 · (isbn13, genre) 중복 ·
  한 파일 = 한 판 (dataset_version 등 버전 칸 5개는 모든 줄이 같은 값)
- 검사 2 (책 표와 대조): 책 표에 없는 ISBN · LOW 가 아닌 책 · 그 책의 장르가 아닌 genre · 책과 다른 dataset_version
  → 기존 load_demand_csv 와 달리 "건너뛰기"가 아니라 오류 (데이터 실수를 놓치지 않으려고)
- 한 줄이라도 오류가 있으면 아무것도 쓰지 않는다. 줄 번호와 이유만 출력하고 값은 출력하지 않는다
- 통과하면 **표 전체를 교체**한다 (한 거래, 실패하면 이전 표 그대로). 쓸 줄이 0개면 멈춘다
- score_status · 버전 칸은 파일 값 그대로 보존한다

구조: 검사(parse_genre_demand_csv · check_against_books)와 쓰기(load_rows)를 나눠 따로 테스트할 수 있다
"""
import argparse
import hashlib
import io
import csv
import json
import sys
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Book, GenreDemandScore
from scripts.load_demand_csv import BOM, ISBN_PATTERN, RowError, _check_isbn, _to_date, _to_number

# PM v3 수요 CSV 칸 이름 (C:\dev\v3\02_수요예측\수요예측_적재_검토.md)
COLUMNS = (
    "isbn13",
    "genre",
    "demand_percentile_within_genre",
    "genre_candidate_count",
    "demand_model_version",
    "ranking_population_id",
    "dataset_version",
    "normalization_version",
    "as_of_date",
    "prediction_period",
    "score_status",
)
# 한 파일 = 한 판: 이 칸들은 모든 줄이 같은 값이어야 한다 (score_status 는 줄마다 달라도 됨)
SAME_IN_FILE = (
    "demand_model_version",
    "ranking_population_id",
    "dataset_version",
    "normalization_version",
    "as_of_date",
    "prediction_period",
)
# 칸 길이 = models.GenreDemandScore 칸 길이
MAX_LEN = {
    "genre": 20,
    "demand_model_version": 60,
    "ranking_population_id": 80,
    "dataset_version": 50,
    "normalization_version": 40,
    "prediction_period": 30,
    "score_status": 40,
}
MAX_ERRORS_SHOWN = 50


@dataclass
class GenreDemandRow:
    """검사 1을 통과한 한 줄 (line = 파일의 줄 번호, 검사 2의 오류 안내용)"""
    line: int
    isbn13: str
    genre: str
    demand_percentile_within_genre: float
    genre_candidate_count: int
    demand_model_version: str
    ranking_population_id: str
    dataset_version: str
    normalization_version: str
    as_of_date: object  # datetime.date
    prediction_period: str
    score_status: str


# ---------------------------------------------------------------------------
# 1) 검사 1: 글자 → (통과한 줄, 오류 목록)
# ---------------------------------------------------------------------------


def _to_positive_int(value: str) -> int | None:
    """양의 정수 글자만 (예: 47). 1.0 · -3 · 0 · abc 는 None"""
    return int(value) if value.isascii() and value.isdigit() and int(value) > 0 else None


def _check_row(line: int, row: dict[str, str]) -> tuple[GenreDemandRow | None, list[str]]:
    reasons: list[str] = []
    value = {name: row[name].strip() for name in COLUMNS}

    if (reason := _check_isbn(value["isbn13"])) is not None:
        reasons.append(reason)
    for name in COLUMNS:
        if not value[name]:
            reasons.append(f"{name}이 비어 있어요")
    for name, limit in MAX_LEN.items():
        if len(value[name]) > limit:
            reasons.append(f"{name}은 {limit}자 이하여야 해요")

    score = _to_number(value["demand_percentile_within_genre"])
    if value["demand_percentile_within_genre"] and score is None:
        reasons.append("demand_percentile_within_genre는 숫자여야 해요")
    elif score is not None and not 0 <= score <= 1:
        reasons.append("demand_percentile_within_genre는 0~1 사이여야 해요")

    count = _to_positive_int(value["genre_candidate_count"])
    if value["genre_candidate_count"] and count is None:
        reasons.append("genre_candidate_count는 1 이상의 정수여야 해요")

    as_of = _to_date(value["as_of_date"])
    if value["as_of_date"] and as_of is None:
        reasons.append("as_of_date는 YYYY-MM-DD 날짜여야 해요")

    if reasons:
        return None, reasons
    return GenreDemandRow(
        line=line,
        isbn13=value["isbn13"],
        genre=value["genre"],
        demand_percentile_within_genre=score,
        genre_candidate_count=count,
        demand_model_version=value["demand_model_version"],
        ranking_population_id=value["ranking_population_id"],
        dataset_version=value["dataset_version"],
        normalization_version=value["normalization_version"],
        as_of_date=as_of,
        prediction_period=value["prediction_period"],
        score_status=value["score_status"],
    ), []


def parse_genre_demand_csv(text: str) -> tuple[list[GenreDemandRow], list[RowError]]:
    """CSV 글자 전체를 검사한다 (DB 없이). 돌려준 오류 목록이 비어야 통과"""
    if text.startswith(BOM):
        text = text[1:]

    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, None)
    if header is None:
        return [], [RowError(1, "파일이 비어 있어요")]

    names = [name.strip() for name in header]
    missing = [c for c in COLUMNS if c not in names]
    unknown = [n for n in names if n not in COLUMNS]
    doubled = sorted({n for n in names if names.count(n) > 1})
    header_reasons = []
    if missing:
        header_reasons.append(f"빠진 칸: {', '.join(missing)}")
    if unknown:
        header_reasons.append(f"모르는 칸: {', '.join(unknown)}")
    if doubled:
        header_reasons.append(f"두 번 나온 칸: {', '.join(doubled)}")
    if header_reasons:
        return [], [RowError(1, f"머리줄은 정확히 {len(COLUMNS)}칸이어야 해요. " + " / ".join(header_reasons))]

    rows: list[GenreDemandRow] = []
    errors: list[RowError] = []
    first_line_of: dict[tuple[str, str], int] = {}  # (isbn13, genre) → 처음 나온 줄 번호
    first_value: dict[str, str] = {}  # 한 판 검사: 칸 이름 → 처음 나온 값
    data_lines = 0

    for values in reader:
        line = reader.line_num
        if not values or all(not v.strip() for v in values):
            continue
        data_lines += 1
        if len(values) != len(names):
            errors.append(RowError(line, f"칸 수가 머리줄({len(names)}칸)과 달라요"))
            continue

        row = dict(zip(names, values))
        checked, reasons = _check_row(line, row)

        key = (row["isbn13"].strip(), row["genre"].strip())
        if ISBN_PATTERN.fullmatch(key[0]) and key[1]:
            if key in first_line_of:
                reasons.append(f"(isbn13, genre)가 {first_line_of[key]}번째 줄과 같아요 (한 책 · 한 장르는 한 줄만)")
            else:
                first_line_of[key] = line

        for name in SAME_IN_FILE:
            v = row[name].strip()
            if not v:
                continue
            if name not in first_value:
                first_value[name] = v
            elif v != first_value[name]:
                reasons.append(f"{name}이 앞 줄들과 달라요 (한 파일은 한 판이어야 해요)")

        if reasons:
            errors.append(RowError(line, " / ".join(reasons)))
        else:
            rows.append(checked)

    if data_lines == 0:
        errors.append(RowError(1, "머리줄 아래에 데이터 줄이 없어요"))
    return rows, errors


# ---------------------------------------------------------------------------
# 2) 검사 2: 책 표와 대조
# ---------------------------------------------------------------------------


def check_against_books(db: Session, rows: list[GenreDemandRow]) -> list[RowError]:
    """책 표와 맞춰 본다. 오류 목록 (비어야 통과)"""
    isbns = {r.isbn13 for r in rows}
    books = {
        isbn13: (source_group, genres_json, version)
        for isbn13, source_group, genres_json, version in db.execute(
            select(Book.isbn13, Book.source_group, Book.detailed_genres_json, Book.dataset_version)
            .where(Book.isbn13.in_(isbns))
        )
    } if isbns else {}

    errors: list[RowError] = []
    for r in rows:
        if r.isbn13 not in books:
            errors.append(RowError(r.line, "책 표에 없는 isbn13이에요 (책 CSV를 먼저 불러왔는지 확인해 주세요)"))
            continue
        source_group, genres_json, version = books[r.isbn13]
        reasons = []
        if source_group != "LOW":
            reasons.append("LOW 책이 아니에요 (수요 점수는 추천 후보인 LOW 책에만)")
        genres = json.loads(genres_json) if genres_json else []  # 책 로더가 검사해 둔 JSON 배열
        if r.genre not in genres:
            reasons.append("그 책의 장르(detailed_genres_json)가 아닌 genre예요")
        if version != r.dataset_version:
            reasons.append("dataset_version이 책 표의 값과 달라요")
        if reasons:
            errors.append(RowError(r.line, " / ".join(reasons)))
    return errors


# ---------------------------------------------------------------------------
# 3) 쓰기: 표 전체 교체
# ---------------------------------------------------------------------------


def load_rows(db: Session, rows: list[GenreDemandRow], *, dry_run: bool = False) -> int:
    """검사를 통과한 줄로 표 전체를 교체하고 쓴 줄 수를 돌려준다 (dry_run 이면 세기만)

    - 쓸 줄이 0개면 ValueError (전체 교체라서 표가 통째로 비는 실수를 막음)
    - 책 표와 안 맞는 줄이 있으면 ValueError (main 을 거치지 않고 불러도 안전하게)
    """
    if not rows:
        raise ValueError("쓸 줄이 0개라서 아무것도 쓰지 않았어요 (표가 통째로 비지 않게 멈춤).")
    if errors := check_against_books(db, rows):
        raise ValueError(f"책 표와 안 맞는 줄이 {len(errors)}개 있어서 아무것도 쓰지 않았어요.")
    if dry_run:
        return len(rows)

    try:
        db.execute(delete(GenreDemandScore))  # 예전 줄 모두 지우고
        db.add_all(
            GenreDemandScore(
                isbn13=r.isbn13,
                genre=r.genre,
                demand_percentile_within_genre=r.demand_percentile_within_genre,
                genre_candidate_count=r.genre_candidate_count,
                demand_model_version=r.demand_model_version,
                ranking_population_id=r.ranking_population_id,
                dataset_version=r.dataset_version,
                normalization_version=r.normalization_version,
                as_of_date=r.as_of_date,
                prediction_period=r.prediction_period,
                score_status=r.score_status,
            )
            for r in rows
        )  # 새 줄을 넣는다
        db.commit()  # 한 번에 확정 (중간에 실패하면 예전 표 그대로)
    except Exception:
        db.rollback()
        raise
    return len(rows)


# ---------------------------------------------------------------------------
# 4) 실행
# ---------------------------------------------------------------------------


def _print_errors(errors: list[RowError]) -> None:
    print(f"오류 {len(errors)}개 — 아무것도 쓰지 않았어요.")
    for error in errors[:MAX_ERRORS_SHOWN]:
        print(" ", error)
    if len(errors) > MAX_ERRORS_SHOWN:
        print(f"  … 외 {len(errors) - MAX_ERRORS_SHOWN}개")


def main(argv: list[str] | None = None, session_factory=None) -> int:
    """명령줄 실행. 성공 0, 실패 1. session_factory 는 테스트에서 메모리 DB를 넘길 때만 쓴다"""
    parser = argparse.ArgumentParser(description="PM v3 장르별 수요 CSV로 genre_demand_scores 표를 교체한다")
    parser.add_argument("path", help="CSV 파일 경로 (UTF-8)")
    parser.add_argument("--dry-run", action="store_true", help="검사만 하고 쓰지 않음")
    parser.add_argument("--expect-sha256", help="파일 SHA-256 (주면 다를 때 멈춤)")
    args = parser.parse_args(argv)

    try:
        with open(args.path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        print("파일을 찾을 수 없어요.")
        return 1
    sha256 = hashlib.sha256(raw).hexdigest()
    print(f"파일 SHA-256: {sha256}")
    if args.expect_sha256 and args.expect_sha256.strip().lower() != sha256:
        print("SHA-256이 기대한 값과 달라요 — 다른 판의 파일인지 확인해 주세요. 아무것도 쓰지 않았어요.")
        return 1
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        print("UTF-8로 저장된 파일이 아니에요.")
        return 1

    rows, errors = parse_genre_demand_csv(text)
    if errors:
        _print_errors(errors)
        return 1

    first = rows[0]
    print(f"검사 1 통과: {len(rows)}줄 · 책 {len({r.isbn13 for r in rows})}권, dataset_version: {first.dataset_version}")
    print(f"  모델 {first.demand_model_version} · 기준일 {first.as_of_date} · 기간 {first.prediction_period}")

    if session_factory is None:
        from app.db import SessionLocal  # 실제 DB는 여기서만 연결 (책 표와 대조해야 해서 dry-run 도 DB 필요)
        session_factory = SessionLocal

    with session_factory() as db:
        if errors := check_against_books(db, rows):
            _print_errors(errors)
            return 1
        try:
            written = load_rows(db, rows, dry_run=args.dry_run)
        except ValueError as e:
            print(e)
            return 1

    if args.dry_run:
        print(f"[dry-run] 검사 2(책 표 대조)도 통과 — 쓸 줄 {written}개, 실제로는 쓰지 않았어요.")
    else:
        print(f"genre_demand_scores 표를 새 파일로 교체했어요: {written}줄")
    return 0


if __name__ == "__main__":
    sys.exit(main())
