"""ML팀 수요 예측 CSV를 demand_scores 표에 불러오는 스크립트 (L4 2단계, 작업지시서 3-3)

실행 (backend 폴더 또는 Docker 안에서)
    검사만:   python -m scripts.load_demand_csv <파일> --dry-run
    불러오기: python -m scripts.load_demand_csv <파일>
    Docker:   docker compose exec api python -m scripts.load_demand_csv <파일> --dry-run

규칙
- UTF-8 (엑셀 "CSV UTF-8"이 붙이는 BOM도 허용)
- 머리줄은 정확히 7칸 (순서는 달라도 됨): COLUMNS
- 한 줄이라도 오류가 있으면 아무것도 쓰지 않는다. 줄 번호와 이유만 출력하고 값은 출력하지 않는다
- 우리 DB(books)에 없는 책은 건너뛰고 개수만 출력한다
- 통과하면 표 전체를 새 파일 내용으로 교체한다 (결정기록 11/26 L4 1단계)
- 단, 쓸 줄(우리 DB에 있는 책)이 0개면 표가 통째로 비지 않게 아무것도 쓰지 않고 멈춘다

구조: 검사(parse_demand_csv)는 글자만 받고, 쓰기(load_rows)는 DB만 받는다 → 파일·DB 없이 따로 테스트할 수 있다
"""
import argparse
import csv
import io
import math
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.clock import as_utc
from app.models import Book, DemandScore

# ML팀 CSV 칸 이름 (docs/AI연동규약.md 9장)
COLUMNS = (
    "isbn13",
    "predicted_demand",
    "demand_score",
    "model_version",
    "generated_at",
    "prediction_start",
    "prediction_end",
)
MODEL_VERSION_MAX = 50  # models.DemandScore.model_version 칸 길이
BOM = chr(0xFEFF)  # 엑셀 "CSV UTF-8"이 파일 맨 앞에 붙이는 보이지 않는 표시
ISBN_PATTERN = re.compile(r"[0-9]{13}")
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass
class DemandRow:
    """검사를 통과한 한 줄"""
    isbn13: str
    predicted_demand: float
    demand_score: float
    model_version: str
    generated_at: datetime
    prediction_start: date
    prediction_end: date


@dataclass
class RowError:
    """오류 한 건: 몇 번째 줄(머리줄 = 1)이 왜 틀렸는지. ⚠️ 입력 값은 넣지 않는다"""
    line: int
    reason: str

    def __str__(self) -> str:
        return f"{self.line}번째 줄: {self.reason}"


@dataclass
class LoadResult:
    """불러오기 결과 (개수만)"""
    written: int  # 표에 쓴(dry-run이면 쓸) 줄 수
    skipped_missing: int  # 우리 DB에 없는 책이라 건너뛴 줄 수


# ---------------------------------------------------------------------------
# 1) 검사: 글자 → (통과한 줄, 오류 목록)
# ---------------------------------------------------------------------------


def _check_isbn(value: str) -> str | None:
    """isbn13 검사. 틀리면 이유, 맞으면 None"""
    if ISBN_PATTERN.fullmatch(value):
        return None
    if "E" in value or "e" in value or "." in value:
        # 예: 9791234567890 → 9.79E+12 (엑셀이 큰 숫자를 지수로 바꿈)
        return "isbn13이 숫자로 바뀌었어요. 엑셀로 저장하면서 바뀐 것 같아요 (isbn13 칸을 '텍스트'로 저장해 주세요)"
    return "isbn13은 13자리 숫자여야 해요"


def _to_number(value: str) -> float | None:
    """숫자로 바꾸기. 숫자가 아니거나 nan·inf 면 None"""
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _to_date(value: str) -> date | None:
    """YYYY-MM-DD 날짜만 받기 (그 밖의 모양이면 None)"""
    if not DATE_PATTERN.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:  # 예: 2026-02-30
        return None


def _to_datetime(value: str) -> datetime | None:
    """ISO 시각 (예: 2026-11-25T09:00:00+09:00). 시간대가 없으면 UTC로 본다"""
    if not DATE_PATTERN.match(value):  # 앞이 YYYY-MM-DD 모양이어야 함
        return None
    try:
        return as_utc(datetime.fromisoformat(value))
    except ValueError:
        return None


def _check_row(row: dict[str, str]) -> tuple[DemandRow | None, list[str]]:
    """한 줄 검사. (통과한 줄 또는 None, 이유 목록)"""
    reasons = []

    isbn13 = row["isbn13"]
    if (reason := _check_isbn(isbn13)) is not None:
        reasons.append(reason)

    predicted = _to_number(row["predicted_demand"])
    if predicted is None:
        reasons.append("predicted_demand는 숫자여야 해요")
    elif predicted < 0:
        reasons.append("predicted_demand는 0 이상이어야 해요")

    score = _to_number(row["demand_score"])
    if score is None:
        reasons.append("demand_score는 숫자여야 해요")
    elif not 0 <= score <= 1:
        reasons.append("demand_score는 0~1 사이여야 해요")

    model_version = row["model_version"].strip()
    if not model_version:
        reasons.append("model_version이 비어 있어요")
    elif len(model_version) > MODEL_VERSION_MAX:
        reasons.append(f"model_version은 {MODEL_VERSION_MAX}자 이하여야 해요")

    generated_at = _to_datetime(row["generated_at"].strip())
    if generated_at is None:
        reasons.append("generated_at은 ISO 시각(예: 2026-11-25T09:00:00+09:00)이어야 해요")

    start = _to_date(row["prediction_start"].strip())
    end = _to_date(row["prediction_end"].strip())
    if start is None:
        reasons.append("prediction_start는 YYYY-MM-DD 날짜여야 해요")
    if end is None:
        reasons.append("prediction_end는 YYYY-MM-DD 날짜여야 해요")
    if start is not None and end is not None and start > end:
        reasons.append("prediction_start가 prediction_end보다 늦어요")

    if reasons:
        return None, reasons
    return DemandRow(isbn13, predicted, score, model_version, generated_at, start, end), []


def parse_demand_csv(text: str) -> tuple[list[DemandRow], list[RowError]]:
    """CSV 글자 전체를 검사한다. 오류가 하나라도 있으면 쓰지 말아야 한다 (돌려준 오류 목록이 비어야 통과)"""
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
        # 머리줄이 틀리면 줄 검사를 할 수 없으므로 여기서 끝
        expected = ", ".join(COLUMNS)
        return [], [RowError(1, f"머리줄은 정확히 7칸({expected})이어야 해요. " + " / ".join(header_reasons))]

    rows: list[DemandRow] = []
    errors: list[RowError] = []
    first_line_of: dict[str, int] = {}  # isbn13 → 처음 나온 줄 번호 (파일 안 중복 찾기)
    data_lines = 0

    for values in reader:
        line = reader.line_num  # 파일의 실제 줄 번호 (머리줄 = 1)
        if not values or all(not v.strip() for v in values):
            continue  # 빈 줄은 건너뜀
        data_lines += 1
        if len(values) != len(names):
            errors.append(RowError(line, f"칸 수가 머리줄({len(names)}칸)과 달라요"))
            continue

        row = dict(zip(names, values))
        checked, reasons = _check_row(row)
        isbn13 = row["isbn13"]
        if ISBN_PATTERN.fullmatch(isbn13):
            if isbn13 in first_line_of:
                reasons.append(f"isbn13이 {first_line_of[isbn13]}번째 줄과 같아요 (한 파일에 같은 책은 한 번만)")
                checked = None
            else:
                first_line_of[isbn13] = line

        if reasons:
            errors.append(RowError(line, " / ".join(reasons)))
        else:
            rows.append(checked)

    if data_lines == 0:
        errors.append(RowError(1, "머리줄 아래에 데이터 줄이 없어요"))
    return rows, errors


# ---------------------------------------------------------------------------
# 2) 쓰기: 검사를 통과한 줄 → demand_scores 표 (전체 교체)
# ---------------------------------------------------------------------------


def load_rows(db: Session, rows: list[DemandRow], *, dry_run: bool = False) -> LoadResult:
    """검사를 통과한 줄을 표에 쓴다 (표 전체 교체, 한 거래 안에서)

    - 우리 DB(books)에 없는 책은 건너뛴다 (ML팀 결과에 우리 DB에 없는 책이 있을 수 있음)
    - 쓸 줄이 0개면 ValueError (전체 교체라서 표가 통째로 비는 실수를 막음). dry-run에서도 같은 오류
    - dry_run=True 면 세어 보기만 하고 쓰지 않는다
    """
    isbns = [r.isbn13 for r in rows]
    known = set(db.scalars(select(Book.isbn13).where(Book.isbn13.in_(isbns)))) if isbns else set()
    to_write = [r for r in rows if r.isbn13 in known]
    result = LoadResult(written=len(to_write), skipped_missing=len(rows) - len(to_write))

    if not to_write:
        raise ValueError(
            "우리 DB에 있는 책이 한 권도 없어서 아무것도 쓰지 않았어요 "
            f"(건너뛴 줄 {result.skipped_missing}개). 다른 파일이 아닌지 확인해 주세요."
        )
    if dry_run:
        return result

    try:
        db.execute(delete(DemandScore))  # 예전 줄 모두 지우고
        db.add_all(
            DemandScore(
                isbn13=r.isbn13,
                predicted_demand=r.predicted_demand,
                demand_score=r.demand_score,
                model_version=r.model_version,
                generated_at=r.generated_at,
                prediction_start=r.prediction_start,
                prediction_end=r.prediction_end,
            )
            for r in to_write
        )  # 새 줄을 넣는다
        db.commit()  # 여기서 한 번에 확정 (중간에 실패하면 예전 표 그대로)
    except Exception:
        db.rollback()
        raise
    return result


# ---------------------------------------------------------------------------
# 3) 실행
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None, session_factory=None) -> int:
    """명령줄 실행. 성공 0, 실패 1. session_factory 는 테스트에서 메모리 DB를 넘길 때만 쓴다"""
    parser = argparse.ArgumentParser(description="ML팀 수요 예측 CSV를 demand_scores 표에 불러온다")
    parser.add_argument("path", help="CSV 파일 경로 (UTF-8)")
    parser.add_argument("--dry-run", action="store_true", help="검사만 하고 쓰지 않음")
    args = parser.parse_args(argv)

    try:
        with open(args.path, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        print("파일을 찾을 수 없어요.")
        return 1
    except UnicodeDecodeError:
        print("UTF-8로 저장된 파일이 아니에요. 엑셀에서는 'CSV UTF-8(쉼표로 분리)'로 저장해 주세요.")
        return 1

    rows, errors = parse_demand_csv(text)
    if errors:
        print(f"오류 {len(errors)}개 — 아무것도 쓰지 않았어요.")
        for error in errors:
            print(" ", error)
        return 1

    if session_factory is None:
        from app.db import SessionLocal  # 실제 DB는 여기서만 연결 (검사만 할 때도 DB의 책 목록은 필요)
        session_factory = SessionLocal

    with session_factory() as db:
        try:
            result = load_rows(db, rows, dry_run=args.dry_run)
        except ValueError as e:
            print(e)
            return 1

    print(f"검사 통과: {len(rows)}줄")
    print(f"우리 DB에 없는 책이라 건너뛴 줄: {result.skipped_missing}개")
    if args.dry_run:
        print(f"[dry-run] 쓸 줄 {result.written}개 — 실제로는 쓰지 않았어요.")
    else:
        print(f"demand_scores 표를 새 파일로 교체했어요: {result.written}줄")
    return 0


if __name__ == "__main__":
    sys.exit(main())
