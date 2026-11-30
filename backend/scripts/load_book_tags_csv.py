"""PM 도서-태그 CSV(book_standard_tags.csv, 11/30)로 book_tags 표를 교체하는 스크립트 (L9 2단계, 결정기록 L9 ③)

실행 (backend 폴더 또는 Docker 안에서) — **먼저 도서 마스터를 불러 둔다** (scripts.load_books_csv)
    검사만:   python -m scripts.load_book_tags_csv <파일> --dry-run
    불러오기: python -m scripts.load_book_tags_csv <파일>
    SHA 확인: python -m scripts.load_book_tags_csv <파일> --expect-sha256 <64글자>   (다르면 멈춤)
순서: create_tables → 도서(scripts.load_books_csv) → 수요(scripts.load_genre_demand_csv) → **태그(이 스크립트)**

무엇을 넣나
- 줄 = 책 하나 × 태그 하나 (confirmed 와 similar 모두. 화면에 몇 개를 보일지는 3단계 추천 응답에서 정함)
- 칸: isbn13 · tag_id · tag_status · dataset_version(= book-tags-sha256-<파일 SHA 앞 12글자>)
- 태그 이름(canonical_tag) · 종류(category) · 버튼(button_id)은 태그 사전과 **같은지 검사만** 하고 저장하지 않음
- 근거 글 · 출처 주소 · 점수 등 나머지 칸은 읽지 않음 (화면에 쓰지 않음)

규칙
- UTF-8 (BOM 허용). 머리줄은 정확히 17칸 (순서는 달라도 됨): COLUMNS
- 검사 1 (글자 + 태그 사전): ISBN 13자리 · tag_id 가 사전 200개 안 · tag_status 는 confirmed/similar ·
  canonical_tag · category · button_id 가 사전과 같음 · 같은 isbn13 + tag_id 두 줄 금지
- 검사 2 (책 표와): 책 표(실데이터 책)에 없는 ISBN → 줄 오류 ("도서 마스터를 먼저 적재해 주세요")
- 한 줄이라도 오류가 있으면 아무것도 쓰지 않는다. 줄 번호와 이유만 출력하고 값은 출력하지 않는다
- 통과하면 **표 전체를 교체**한다 (한 거래, 실패하면 이전 표 그대로). 쓸 줄이 0개면 멈춘다

구조: 검사 1(parse_tags_csv) · 계획(plan_rows: 책 표와 맞춰 넣을 줄 만들기) · 쓰기(load_rows)를 나눠 따로 테스트
(L8 수요 로더 scripts/load_genre_demand_csv.py 와 같은 틀)
"""
import argparse
import csv
import hashlib
import io
import sys
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Book, BookTag, GenreDemandScore
from app.standard_tags import TAGS_BY_ID
from scripts.load_demand_csv import BOM, RowError, _check_isbn

# PM 도서-태그 파일 칸 (C:\dev\v5\README.md, 작업지시서 L9 앞부분)
COLUMNS = (
    "isbn13",
    "tag_id",
    "canonical_tag",
    "category",
    "button_id",
    "tag_status",
    "review_status",
    "evidence_kind",
    "evidence_source",
    "evidence_text",
    "matched_phrase",
    "confidence_score",
    "source_url",
    "source_match",
    "source_verified_on",
    "tag_version",
    "enrichment_version",
)
TAG_STATUSES = ("confirmed", "similar")  # confirmed = 근거로 확인됨 / similar = 비슷하다고 계산됨
# 태그 ID 첫 글자 → 종류 (G001~ 장르 · S001~ 스토리 · M001~ 소재, 원본 category 와 100% 같음을 1단계에서 확인)
CATEGORY_BY_PREFIX = {"G": "장르", "S": "스토리", "M": "소재"}
DATASET_VERSION_PREFIX = "book-tags-sha256-"
MAX_ERRORS_SHOWN = 50

BOOKS_FIRST = "도서 마스터를 먼저 적재해 주세요 (python -m scripts.load_books_csv <book_db_master.csv>)"


def make_dataset_version(sha256: str) -> str:
    """태그 파일 판 이름 = 파일 SHA-256 앞 12글자 (도서 마스터 판 이름과 같은 방식)"""
    return DATASET_VERSION_PREFIX + sha256[:12]


@dataclass
class TagRow:
    """검사 1을 통과한 한 줄 (line = 파일의 줄 번호, 검사 2의 오류 안내용)"""
    line: int
    isbn13: str
    tag_id: str
    tag_status: str


@dataclass
class TagPlan:
    """책 표와 맞춰 만든 "넣을 줄" + 보고용 숫자 (값은 담지 않음)"""
    rows: list[BookTag] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)  # 줄 오류 (줄 번호 + 이유)
    per_status: dict[str, int] = field(default_factory=dict)  # confirmed / similar 줄 수
    books: int = 0  # 태그가 붙은 책 수
    per_group: dict[str, int] = field(default_factory=dict)  # 태그가 붙은 책의 LOW / HIGH 권수
    targets: int = 0  # 추천 대상 = 수요 점수가 있는 LOW 책 (수요 표 기준)
    targets_with_confirmed: int = 0  # 추천 대상 중 confirmed 태그가 하나라도 있는 책


# ---------------------------------------------------------------------------
# 1) 검사 1: 글자 + 태그 사전 → (통과한 줄, 오류 목록)
# ---------------------------------------------------------------------------


def _check_row(row: dict[str, str]) -> list[str]:
    """한 줄 검사. 틀린 이유 목록 (값은 넣지 않음)"""
    reasons: list[str] = []
    value = {name: row[name].strip() for name in ("isbn13", "tag_id", "canonical_tag", "category",
                                                    "button_id", "tag_status")}

    if (reason := _check_isbn(value["isbn13"])) is not None:
        reasons.append(reason)
    if value["tag_status"] not in TAG_STATUSES:
        reasons.append("tag_status는 confirmed 또는 similar여야 해요")

    tag = TAGS_BY_ID.get(value["tag_id"])
    if tag is None:
        reasons.append("tag_id가 표준 태그 사전 200개 안에 없어요")
        return reasons  # 사전에 없으면 아래 대조는 할 수 없음
    # 사전과 대조: 저장하지 않는 칸도 사전과 다르면 파일이 바뀐 것이라 멈춤
    if value["canonical_tag"] != tag.canonical:
        reasons.append("canonical_tag가 태그 사전의 이름과 달라요")
    if value["category"] != CATEGORY_BY_PREFIX[tag.id[0]]:
        reasons.append("category가 태그 사전의 종류(장르/스토리/소재)와 달라요")
    if value["button_id"] != tag.button_id:
        reasons.append("button_id가 태그 사전의 버튼과 달라요")
    return reasons


def _header_error(names: list[str]) -> RowError | None:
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


def parse_tags_csv(text: str) -> tuple[list[TagRow], list[RowError]]:
    """CSV 글자 전체를 검사한다 (DB 없이). 돌려준 오류 목록이 비어야 통과"""
    if text.startswith(BOM):
        text = text[1:]

    reader = csv.reader(io.StringIO(text, newline=""))  # 근거 글 안의 줄바꿈도 CSV 규칙대로 읽음
    header = next(reader, None)
    if header is None:
        return [], [RowError(1, "파일이 비어 있어요")]

    names = [name.strip() for name in header]
    if (error := _header_error(names)) is not None:
        return [], [error]

    rows: list[TagRow] = []
    errors: list[RowError] = []
    first_line_of: dict[tuple[str, str], int] = {}  # (isbn13, tag_id) → 처음 나온 줄 번호
    data_lines = 0

    for values in reader:
        line = reader.line_num  # 근거 글에 줄바꿈이 있으면 그 줄의 "끝" 줄 번호
        if not values or all(not v.strip() for v in values):
            continue
        data_lines += 1
        if len(values) != len(names):
            errors.append(RowError(line, f"칸 수가 머리줄({len(names)}칸)과 달라요"))
            continue

        row = dict(zip(names, values))
        reasons = _check_row(row)

        key = (row["isbn13"].strip(), row["tag_id"].strip())
        if key in first_line_of:
            reasons.append(f"isbn13 + tag_id가 {first_line_of[key]}번째 줄과 같아요 (책 하나에 같은 태그는 한 줄만)")
        else:
            first_line_of[key] = line

        if reasons:
            errors.append(RowError(line, " / ".join(reasons)))
        else:
            rows.append(TagRow(line=line, isbn13=key[0], tag_id=key[1], tag_status=row["tag_status"].strip()))

    if data_lines == 0:
        errors.append(RowError(1, "머리줄 아래에 데이터 줄이 없어요"))
    return rows, errors


# ---------------------------------------------------------------------------
# 2) 계획: 책 표와 맞춰 넣을 줄 만들기 (검사 2 포함)
# ---------------------------------------------------------------------------


def plan_rows(db: Session, tag_rows: list[TagRow], dataset_version: str) -> TagPlan:
    """검사 1을 통과한 줄과 책 표로 넣을 줄을 만든다 (DB에 쓰지 않음)

    plan.errors 가 있으면 쓰면 안 된다 (load_rows 가 거절)
    """
    plan = TagPlan()
    groups = dict(db.execute(
        select(Book.isbn13, Book.source_group).where(Book.source_group.is_not(None))  # 실데이터 책만 (샘플 책 제외)
    ).all())

    for r in tag_rows:
        if r.isbn13 not in groups:
            plan.errors.append(RowError(r.line, "책 표에 없는 isbn13이에요. " + BOOKS_FIRST))
            continue
        plan.rows.append(BookTag(isbn13=r.isbn13, tag_id=r.tag_id, tag_status=r.tag_status,
                                 dataset_version=dataset_version))

    # 보고용 숫자 (값은 담지 않음)
    plan.per_status = {s: n for s in TAG_STATUSES if (n := sum(1 for r in plan.rows if r.tag_status == s))}
    tagged = {r.isbn13 for r in plan.rows}
    plan.books = len(tagged)
    plan.per_group = dict(sorted(Counter(groups[i] for i in tagged).items()))
    # 추천 대상 = 수요 점수가 있는 LOW 책 (수요 표에 줄이 있는 책. 수요를 아직 안 넣었으면 0)
    scored = set(db.scalars(select(GenreDemandScore.isbn13).distinct()))
    targets = {i for i in scored if groups.get(i) == "LOW"}
    confirmed = {r.isbn13 for r in plan.rows if r.tag_status == "confirmed"}
    plan.targets = len(targets)
    plan.targets_with_confirmed = len(targets & confirmed)
    return plan


# ---------------------------------------------------------------------------
# 3) 쓰기: 표 전체 교체
# ---------------------------------------------------------------------------


def load_rows(db: Session, plan: TagPlan, *, dry_run: bool = False) -> int:
    """계획대로 표 전체를 교체하고 쓴 줄 수를 돌려준다 (dry_run 이면 세기만)

    - 오류가 있으면 ValueError (main 을 거치지 않고 불러도 안전하게)
    - 쓸 줄이 0개면 ValueError (전체 교체라서 표가 통째로 비는 실수를 막음)
    """
    if plan.errors:
        raise ValueError(f"책 표와 안 맞는 줄이 {len(plan.errors)}개 있어서 아무것도 쓰지 않았어요.")
    if not plan.rows:
        raise ValueError("쓸 줄이 0개라서 아무것도 쓰지 않았어요 (표가 통째로 비지 않게 멈춤).")
    if dry_run:
        return len(plan.rows)

    try:
        db.execute(delete(BookTag))  # 예전 줄 모두 지우고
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
    parser = argparse.ArgumentParser(description="PM 도서-태그 CSV로 book_tags 표를 교체한다 (도서 먼저)")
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

    tag_rows, errors = parse_tags_csv(text)
    if errors:
        _print_errors(errors)
        return 1
    print(f"검사 1 통과: {len(tag_rows)}줄 (태그 사전 200개 · 버튼 · 종류 대조 포함)")

    if session_factory is None:
        from app.db import SessionLocal  # 실제 DB는 여기서만 연결 (책 표와 대조해야 해서 dry-run 도 DB 필요)
        session_factory = SessionLocal

    version = make_dataset_version(sha256)
    with session_factory() as db:
        plan = plan_rows(db, tag_rows, version)
        if plan.errors:
            _print_errors(plan.errors)
            return 1
        prefix = "[dry-run] " if args.dry_run else ""
        print(f"{prefix}태그 판 dataset_version: {version}")
        print(f"{prefix}넣을 줄 {len(plan.rows)}줄 — " + " · ".join(f"{s} {n}" for s, n in plan.per_status.items()))
        print(f"{prefix}태그가 붙은 책 {plan.books}권 (" + " · ".join(f"{g} {n}" for g, n in plan.per_group.items()) + ")")
        print(f"{prefix}추천 대상(수요 점수 있는 LOW) {plan.targets}권 중 confirmed 태그가 있는 책 {plan.targets_with_confirmed}권")
        try:
            written = load_rows(db, plan, dry_run=args.dry_run)
        except ValueError as e:
            print(e)
            return 1

    if args.dry_run:
        print(f"[dry-run] 검사 2(책 표 대조)도 통과 — 쓸 줄 {written}개, 실제로는 쓰지 않았어요.")
    else:
        print(f"book_tags 표를 새 파일로 교체했어요: {written}줄")
    return 0


if __name__ == "__main__":
    sys.exit(main())
