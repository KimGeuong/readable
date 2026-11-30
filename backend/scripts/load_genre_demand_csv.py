"""PM 통합 수요 CSV(book_demand_integrated_rank_2026.csv, 11/30)로 genre_demand_scores 표를 교체하는 스크립트
(L6 3단계 → L8 3단계, 결정기록 L8 ⑤ ⑥)

실행 (backend 폴더 또는 Docker 안에서) — **먼저 도서 마스터를 불러 둔다** (scripts.load_books_csv)
    검사만:   python -m scripts.load_genre_demand_csv <파일> --dry-run
    불러오기: python -m scripts.load_genre_demand_csv <파일>
    SHA 확인: python -m scripts.load_genre_demand_csv <파일> --expect-sha256 <64글자>   (다르면 멈춤)
순서: create_tables → 도서(scripts.load_books_csv) → **수요(이 스크립트)**

무엇을 넣나
- 통합 파일 = 책 하나에 점수 하나 (predicted_monthly_demand_selected = 월간 대출량 예측, 0~1 확률 아님)
- 장르 = 책 표의 major_genre_ids_json (도서 마스터 major_1~3, GB01~GB07). 장르별 파일(detail · G 계열 섞임)은 읽지 않음
- 줄 = **점수 있는 LOW 책 × 그 책의 장르 버튼마다** 한 줄 (같은 점수). HIGH 줄은 넣지 않는다
- **점수가 없는 LOW 책은 줄을 만들지 않는다** (0으로 채우지 않음, 작업지시서 0-3)
- 칸 (표는 그대로, 결정기록 L8 ⑤):
    genre = 장르 버튼 ID / demand_percentile_within_genre = 이름은 percentile이지만 값은 월간 대출량 예측(0 이상 실수)
    genre_candidate_count = 넣는 줄 중 그 장르 권수 / demand_model_version = selected_ranking_model
    ranking_population_id = "LOW-major" / dataset_version = 책 표의 값 / normalization_version = "none-monthly-demand"
    as_of_date = prediction_cutoff / prediction_period = "target_start~target_end" / score_status = score_source

규칙
- UTF-8 (BOM 허용). 머리줄은 정확히 11칸 (순서는 달라도 됨): COLUMNS. 옛(L6) 수요 CSV · 장르별 파일이면 안내하고 멈춤
- 검사 1 (글자만): ISBN · LOW/HIGH · 점수(빈 값 · 숫자 아님 · NaN · inf · 음수 거부) · 날짜 · 기간 순서 · 길이 ·
  isbn 중복 · 한 파일 = 한 판 (모델 · 기준일 · 기간은 모든 줄이 같은 값)
- 검사 2 (책 표와): 책 표에 없는 ISBN · LOW/HIGH 가 책 표와 다름 → 줄 오류.
  책 표가 새 도서 마스터 판이 아니거나(dataset_version), 점수 있는 LOW 책에 장르 버튼이 없으면
  → "도서 마스터를 먼저 적재해 주세요"로 멈춤
- 한 줄이라도 오류가 있으면 아무것도 쓰지 않는다. 줄 번호와 이유만 출력하고 값은 출력하지 않는다
- 통과하면 **표 전체를 교체**한다 (한 거래, 실패하면 이전 표 그대로). 쓸 줄이 0개면 멈춘다

구조: 검사 1(parse_demand_csv) · 계획(plan_rows: 책 표와 맞춰 넣을 줄 만들기) · 쓰기(load_rows)를 나눠 따로 테스트
"""
import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Book, GenreDemandScore
from app.preferences import GENRE_IDS
from scripts.load_books_csv import DATASET_VERSION_PREFIX
from scripts.load_demand_csv import BOM, ISBN_PATTERN, RowError, _check_isbn, _to_date, _to_number

# PM 통합 수요 파일 칸 (C:\dev\v5\README.md)
COLUMNS = (
    "isbn13",
    "source_group",
    "prediction_year",
    "prediction_cutoff",
    "target_start",
    "target_end",
    "selected_ranking_model",
    "predicted_monthly_demand_selected",
    "predicted_monthly_demand_weighted",
    "integrated_rank_selected_model",
    "score_source",
)
SCORE_COLUMN = "predicted_monthly_demand_selected"  # 쓰는 점수 (weighted 는 비교용이라 쓰지 않음, 작업지시서 0-3)
# 한 파일 = 한 판: 이 칸들은 모든 줄이 같은 값이어야 한다 (score_source 는 줄마다 달라도 됨)
SAME_IN_FILE = ("selected_ranking_model", "prediction_cutoff", "target_start", "target_end")
SOURCE_GROUPS = ("LOW", "HIGH")
# 칸 길이 = models.GenreDemandScore 칸 길이 (CSV 칸 이름 → 들어갈 표 칸의 길이)
MAX_LEN = {"selected_ranking_model": 60, "score_source": 40}

RANKING_POPULATION_ID = "LOW-major"  # 모집단: LOW 책, 장르 = major(장르 버튼)
NORMALIZATION_VERSION = "none-monthly-demand"  # 0~1 로 바꾸지 않은 월간 대출량 그대로
MAX_ERRORS_SHOWN = 50


@dataclass
class ScoreRow:
    """검사 1을 통과한 한 줄 (line = 파일의 줄 번호, 검사 2의 오류 안내용)"""
    line: int
    isbn13: str
    source_group: str
    score: float  # 월간 대출량 예측 (0 이상)
    model: str
    as_of_date: date
    prediction_period: str  # "2026-01-01~2026-10-31"
    score_source: str


@dataclass
class DemandPlan:
    """책 표와 맞춰 만든 "넣을 줄" + 보고용 숫자 (값은 담지 않음)"""
    rows: list[GenreDemandScore] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)  # 줄 오류 (줄 번호 + 이유)
    stop_reason: str | None = None  # 줄이 아니라 순서 문제로 멈출 때 (도서 먼저)
    dataset_version: str | None = None
    low_scored_books: int = 0  # 줄을 만든 LOW 책 (점수 있음)
    high_skipped: int = 0  # 파일의 HIGH 줄 (넣지 않음)
    low_without_score: int = 0  # 책 표의 LOW 책 중 점수가 없는 책 (줄을 만들지 않음)
    low_without_genre: int = 0  # 점수 있는 LOW 인데 장르 버튼이 없는 책 (0이어야 정상)
    per_genre: dict[str, int] = field(default_factory=dict)  # 장르 버튼별 줄 수


# ---------------------------------------------------------------------------
# 1) 검사 1: 글자 → (통과한 줄, 오류 목록)
# ---------------------------------------------------------------------------


def _check_row(line: int, row: dict[str, str]) -> tuple[ScoreRow | None, list[str]]:
    reasons: list[str] = []
    value = {name: row[name].strip() for name in COLUMNS}

    if (reason := _check_isbn(value["isbn13"])) is not None:
        reasons.append(reason)
    if value["source_group"] not in SOURCE_GROUPS:
        reasons.append("source_group은 LOW 또는 HIGH여야 해요")
    for name in (SCORE_COLUMN, *SAME_IN_FILE, "score_source"):
        if not value[name]:
            reasons.append(f"{name}이 비어 있어요")
    for name, limit in MAX_LEN.items():
        if len(value[name]) > limit:
            reasons.append(f"{name}은 {limit}자 이하여야 해요")

    # 점수: 빈 값(위) · 숫자 아님 · NaN · inf(_to_number 가 None) · 음수는 거부 (결정기록 L8 ⑤)
    score = _to_number(value[SCORE_COLUMN])
    if value[SCORE_COLUMN] and score is None:
        reasons.append(f"{SCORE_COLUMN}는 숫자여야 해요 (NaN · inf 안 됨)")
    elif score is not None and score < 0:
        reasons.append(f"{SCORE_COLUMN}는 0 이상이어야 해요")

    dates = {}
    for name in ("prediction_cutoff", "target_start", "target_end"):
        dates[name] = _to_date(value[name])
        if value[name] and dates[name] is None:
            reasons.append(f"{name}는 YYYY-MM-DD 날짜여야 해요")
    if dates["target_start"] and dates["target_end"] and dates["target_start"] > dates["target_end"]:
        reasons.append("target_start가 target_end보다 늦어요")

    if reasons:
        return None, reasons
    return ScoreRow(
        line=line,
        isbn13=value["isbn13"],
        source_group=value["source_group"],
        score=score,
        model=value["selected_ranking_model"],
        as_of_date=dates["prediction_cutoff"],
        prediction_period=f"{value['target_start']}~{value['target_end']}",
        score_source=value["score_source"],
    ), []


def _header_error(names: list[str]) -> RowError | None:
    """머리줄 검사. 옛(L6) 수요 CSV · 장르별 파일이면 알아듣기 쉬운 안내"""
    if "genre_level" in names:
        return RowError(1, "장르별 수요 파일이에요. 통합 파일(book_demand_integrated_rank_2026.csv)을 주세요")
    if "demand_percentile_within_genre" in names:
        return RowError(1, "옛(L6) 수요 CSV 형식이에요. 통합 파일(book_demand_integrated_rank_2026.csv)을 주세요")
    missing = [c for c in COLUMNS if c not in names]
    unknown = [n for n in names if n not in COLUMNS]
    doubled = sorted({n for n in names if names.count(n) > 1})
    reasons = []
    if missing:
        reasons.append(f"빠진 칸: {', '.join(missing)}")
    if unknown:
        reasons.append(f"모르는 칸: {', '.join(unknown)}")
    if doubled:
        reasons.append(f"두 번 나온 칸: {', '.join(doubled)}")
    if reasons:
        return RowError(1, f"머리줄은 정확히 {len(COLUMNS)}칸이어야 해요. " + " / ".join(reasons))
    return None


def parse_demand_csv(text: str) -> tuple[list[ScoreRow], list[RowError]]:
    """CSV 글자 전체를 검사한다 (DB 없이). 돌려준 오류 목록이 비어야 통과"""
    if text.startswith(BOM):
        text = text[1:]

    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, None)
    if header is None:
        return [], [RowError(1, "파일이 비어 있어요")]

    names = [name.strip() for name in header]
    if (error := _header_error(names)) is not None:
        return [], [error]

    rows: list[ScoreRow] = []
    errors: list[RowError] = []
    first_line_of: dict[str, int] = {}  # isbn13 → 처음 나온 줄 번호 (책 하나에 점수 하나)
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

        isbn13 = row["isbn13"].strip()
        if ISBN_PATTERN.fullmatch(isbn13):
            if isbn13 in first_line_of:
                reasons.append(f"isbn13이 {first_line_of[isbn13]}번째 줄과 같아요 (책 하나에 점수는 한 줄만)")
            else:
                first_line_of[isbn13] = line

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
# 2) 계획: 책 표와 맞춰 넣을 줄 만들기 (검사 2 포함)
# ---------------------------------------------------------------------------

BOOKS_FIRST = "도서 마스터를 먼저 적재해 주세요 (python -m scripts.load_books_csv <book_db_master.csv>)"


def _genre_ids(value: str | None) -> list[str]:
    """books.major_genre_ids_json → 목록 (NULL · 빈 글자면 빈 목록)"""
    return json.loads(value) if value else []


def plan_rows(db: Session, score_rows: list[ScoreRow]) -> DemandPlan:
    """검사 1을 통과한 줄과 책 표로 넣을 줄을 만든다 (DB에 쓰지 않음)

    plan.errors 나 plan.stop_reason 이 있으면 쓰면 안 된다 (load_rows 가 거절)
    """
    plan = DemandPlan()
    books = {
        isbn13: (source_group, majors_json, version)
        for isbn13, source_group, majors_json, version in db.execute(
            select(Book.isbn13, Book.source_group, Book.major_genre_ids_json, Book.dataset_version)
            .where(Book.source_group.is_not(None))  # 실데이터 책만 (샘플 책은 source_group 없음)
        )
    }

    # 검사 2-1: 줄마다 책 표와 대조
    scores: dict[str, ScoreRow] = {}
    for r in score_rows:
        if r.isbn13 not in books:
            plan.errors.append(RowError(r.line, "책 표에 없는 isbn13이에요 (도서 마스터를 먼저 불러왔는지 확인해 주세요)"))
            continue
        if books[r.isbn13][0] != r.source_group:
            plan.errors.append(RowError(r.line, "source_group(LOW/HIGH)이 책 표의 값과 달라요"))
            continue
        if r.source_group == "HIGH":
            plan.high_skipped += 1  # HIGH 는 추천 후보가 아니라 넣지 않음
            continue
        scores[r.isbn13] = r

    # 검사 2-2: 책 표가 새 도서 마스터 판인지 (LOW 책이 모두 같은 새 판)
    versions = {version for group, _, version in books.values() if group == "LOW"}
    if len(versions) != 1 or not next(iter(versions)).startswith(DATASET_VERSION_PREFIX):
        plan.stop_reason = "책 표가 새 도서 마스터 판이 아니에요 (dataset_version). " + BOOKS_FIRST
        return plan
    plan.dataset_version = next(iter(versions))

    # 줄 만들기: 책 표의 LOW 책마다 (isbn 순)
    for isbn13 in sorted(i for i, (group, _, _) in books.items() if group == "LOW"):
        score = scores.get(isbn13)
        if score is None:
            plan.low_without_score += 1
            continue  # 점수 없는 책은 줄을 만들지 않는다 (0으로 채우지 않음, 작업지시서 0-3)
        genres = _genre_ids(books[isbn13][1])  # 장르 = major 장르 버튼만 (detail · 세부 장르 14개는 쓰지 않음)
        if not genres:
            plan.low_without_genre += 1
            continue
        plan.low_scored_books += 1
        for genre in genres:
            plan.rows.append(GenreDemandScore(
                isbn13=isbn13,
                genre=genre,
                demand_percentile_within_genre=score.score,  # 이름은 percentile이지만 값은 월간 대출량 예측
                genre_candidate_count=0,  # 아래에서 장르별 줄 수로 채움
                demand_model_version=score.model,
                ranking_population_id=RANKING_POPULATION_ID,
                dataset_version=plan.dataset_version,
                normalization_version=NORMALIZATION_VERSION,
                as_of_date=score.as_of_date,
                prediction_period=score.prediction_period,
                score_status=score.score_source,
            ))

    if plan.low_without_genre:
        plan.stop_reason = f"점수 있는 LOW 책 {plan.low_without_genre}권에 장르 버튼이 없어요. " + BOOKS_FIRST
    if bad := sum(1 for row in plan.rows if row.genre not in GENRE_IDS):
        plan.stop_reason = f"장르 버튼(GB01~GB07) 밖의 장르가 {bad}줄 있어요. " + BOOKS_FIRST

    per_genre = Counter(row.genre for row in plan.rows)
    for row in plan.rows:
        row.genre_candidate_count = per_genre[row.genre]
    plan.per_genre = {g: per_genre[g] for g in GENRE_IDS if per_genre[g]}
    return plan


# ---------------------------------------------------------------------------
# 3) 쓰기: 표 전체 교체
# ---------------------------------------------------------------------------


def load_rows(db: Session, plan: DemandPlan, *, dry_run: bool = False) -> int:
    """계획대로 표 전체를 교체하고 쓴 줄 수를 돌려준다 (dry_run 이면 세기만)

    - 오류 · 멈춤 이유가 있으면 ValueError (main 을 거치지 않고 불러도 안전하게)
    - 쓸 줄이 0개면 ValueError (전체 교체라서 표가 통째로 비는 실수를 막음)
    """
    if plan.errors:
        raise ValueError(f"책 표와 안 맞는 줄이 {len(plan.errors)}개 있어서 아무것도 쓰지 않았어요.")
    if plan.stop_reason:
        raise ValueError(plan.stop_reason + " 아무것도 쓰지 않았어요.")
    if not plan.rows:
        raise ValueError("쓸 줄이 0개라서 아무것도 쓰지 않았어요 (표가 통째로 비지 않게 멈춤).")
    if dry_run:
        return len(plan.rows)

    try:
        db.execute(delete(GenreDemandScore))  # 예전 줄 모두 지우고
        db.add_all(plan.rows)  # 새 줄을 넣는다
        db.commit()  # 한 번에 확정 (중간에 실패하면 예전 표 그대로)
    except Exception:
        db.rollback()
        raise
    return len(plan.rows)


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
    parser = argparse.ArgumentParser(description="PM 통합 수요 CSV로 genre_demand_scores 표를 교체한다 (도서 먼저)")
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

    score_rows, errors = parse_demand_csv(text)
    if errors:
        _print_errors(errors)
        return 1

    first = score_rows[0]
    groups = Counter(r.source_group for r in score_rows)
    print(f"검사 1 통과: {len(score_rows)}줄 (LOW {groups['LOW']} · HIGH {groups['HIGH']})")
    print(f"  모델 {first.model} · 기준일 {first.as_of_date} · 기간 {first.prediction_period}")

    if session_factory is None:
        from app.db import SessionLocal  # 실제 DB는 여기서만 연결 (책 표와 대조해야 해서 dry-run 도 DB 필요)
        session_factory = SessionLocal

    with session_factory() as db:
        plan = plan_rows(db, score_rows)
        if plan.errors:
            _print_errors(plan.errors)
            return 1
        prefix = "[dry-run] " if args.dry_run else ""
        if plan.dataset_version:
            print(f"{prefix}책 표 dataset_version: {plan.dataset_version}")
            print(f"{prefix}점수 있는 LOW 책 {plan.low_scored_books}권 → 넣을 줄 {len(plan.rows)}줄")
            print(f"{prefix}  장르 버튼별 줄 수: " + " · ".join(f"{g} {n}" for g, n in plan.per_genre.items()))
            print(f"{prefix}HIGH 줄 {plan.high_skipped}개는 넣지 않음 (추천 후보 아님)")
            print(f"{prefix}점수 없는 LOW 책 {plan.low_without_score}권은 줄을 만들지 않음 (0으로 채우지 않음)")
            print(f"{prefix}점수 있는 LOW 인데 장르 버튼(GB)이 없는 책: {plan.low_without_genre}권 (0이어야 정상)")
        try:
            written = load_rows(db, plan, dry_run=args.dry_run)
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
