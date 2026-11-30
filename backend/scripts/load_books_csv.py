"""PM v3 책 CSV(books_catalog_db_proposal.csv)를 books 표에 불러오는 스크립트 (L6 2단계)

실행 (backend 폴더 또는 Docker 안에서) — 먼저 scripts.create_tables 로 books 새 칸을 붙여 둔다
    검사만:   python -m scripts.load_books_csv <파일> --dry-run
    불러오기: python -m scripts.load_books_csv <파일>
    SHA 확인: python -m scripts.load_books_csv <파일> --expect-sha256 <64글자>   (다르면 멈춤)

규칙 (결정기록 L6 ②③④⑧)
- UTF-8 (BOM 허용). 머리줄은 정확히 13칸 (순서는 달라도 됨): COLUMNS
- 한 줄이라도 오류가 있으면 아무것도 쓰지 않는다. 줄 번호와 이유만 출력하고 값은 출력하지 않는다
- 통과하면 책을 **추가하거나 갱신**한다. 책은 절대 지우지 않는다 → 내 책장이 가리키는 책이 안전
- 책은 모두 마포중앙도서관(임시 코드 MAPO_CENTRAL) 소장으로 연결한다. 도서관 줄이 없으면 만든다
- 출판사 빈 값은 "" (기존 칸이 NOT NULL), 표지 빈 값은 NULL. 표지 http 는 바꾸지 않는다
- 파일 SHA-256 과 dataset_version 을 항상 출력한다

구조: 검사(parse_books_csv)는 글자만 받고, 쓰기(load_rows)는 DB만 받는다 → 따로 테스트할 수 있다
"""
import argparse
import csv
import hashlib
import io
import json
import sys
from dataclasses import dataclass, fields

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models import Book, Holding, Library
from scripts.load_demand_csv import BOM, ISBN_PATTERN, RowError, _check_isbn

# 책 CSV detailed_genres 의 세부 장르 14개 (L6 설문 v3 장르 이름, 글자 하나까지 같음)
# L8 2단계: 설문은 버튼 30개로 바뀌어 app.preferences 에서 빠졌지만, 책 데이터의 이 칸은 호환용으로 남아 있어서
#   검사 목록을 여기로 옮겼다 (L8 3단계에서 새 도서 마스터 형식으로 로더를 바꿀 때 다시 정리)
GENRES: tuple[str, ...] = (
    "로맨스", "판타지·무협", "SF", "추리·스릴러", "공포·호러", "역사·전쟁", "모험",
    "성장·가족", "일상·힐링", "사회·심리", "동화·그림책", "에세이·기록", "시·희곡", "문학 비평·작법",
)

# PM v3 책 CSV 칸 이름 (C:\dev\v3\01_도서정보\도서정보_스키마.md)
COLUMNS = (
    "isbn13",
    "bookname",
    "authors",
    "publisher",
    "publication_year_raw",
    "book_introduction",
    "cover_image_url",
    "keywords_merged_json",
    "detailed_genres_json",
    "detailed_genres_original_json",
    "source_group",
    "genre_group_status",
    "dataset_version",
)
SOURCE_GROUPS = ("LOW", "HIGH")

# 실데이터 책의 소장 도서관 (임시 코드, 결정기록 L6 ④). 주소·홈페이지는 아직 몰라서 ""
MAPO_LIB_CODE = "MAPO_CENTRAL"
MAPO_LIB_NAME = "마포중앙도서관"

# 칸 길이 = models.Book 칸 길이 (넘으면 DB가 거절하므로 미리 막는다)
MAX_LEN = {
    "bookname": 500,
    "authors": 500,
    "publisher": 200,
    "publication_year_raw": 20,
    "cover_image_url": 500,
    "source_group": 10,
    "genre_group_status": 30,
    "dataset_version": 50,
}
REQUIRED = ("bookname", "authors", "genre_group_status", "dataset_version")
MAX_ERRORS_SHOWN = 50  # 오류가 아주 많을 때 화면이 넘치지 않게 (개수는 전부 셈)


@dataclass
class BookRow:
    """검사를 통과한 한 줄 (books 표 칸 이름으로)"""
    isbn13: str
    title: str
    authors: str
    publisher: str
    description: str
    publication_year_raw: str | None
    cover_image_url: str | None
    keywords_merged_json: str
    detailed_genres_json: str
    detailed_genres_original_json: str
    source_group: str
    genre_group_status: str
    dataset_version: str


# books 표에 쓰는 칸 (isbn13 빼고). kdc 는 실데이터에 없어서 건드리지 않는다
BOOK_FIELDS = tuple(f.name for f in fields(BookRow) if f.name != "isbn13")


@dataclass
class LoadResult:
    """불러오기 결과 (개수만)"""
    inserted: int  # 새로 넣은 책
    updated: int  # 내용이 바뀐 책
    unchanged: int  # 이미 같은 내용이라 그대로인 책
    holdings_added: int  # 새로 연결한 소장 줄
    library_added: bool  # 마포중앙도서관 줄을 새로 만들었는지
    kept_not_in_file: int  # DB에는 있지만 이번 파일에 없는 실데이터 책 (지우지 않고 둠)


# ---------------------------------------------------------------------------
# 1) 검사: 글자 → (통과한 줄, 오류 목록)
# ---------------------------------------------------------------------------


def _json_text_list(value: str, name: str, reasons: list[str], *, allow_empty: bool) -> list[str] | None:
    """JSON 배열 글자인지 검사 (예: ["SF","모험"]). 틀리면 이유를 넣고 None"""
    try:
        parsed = json.loads(value)
    except ValueError:
        reasons.append(f"{name}이 JSON 배열 글자가 아니에요")
        return None
    if not isinstance(parsed, list) or not all(isinstance(v, str) for v in parsed):
        reasons.append(f"{name}은 글자 목록(JSON 배열)이어야 해요")
        return None
    if not allow_empty and not parsed:
        reasons.append(f"{name}이 빈 목록이에요")
        return None
    return parsed


def _check_row(row: dict[str, str]) -> tuple[BookRow | None, list[str]]:
    """한 줄 검사. (통과한 줄 또는 None, 이유 목록)"""
    reasons: list[str] = []
    value = {name: row[name].strip() for name in COLUMNS}

    if (reason := _check_isbn(value["isbn13"])) is not None:
        reasons.append(reason)
    for name in REQUIRED:
        if not value[name]:
            reasons.append(f"{name}이 비어 있어요")
    for name, limit in MAX_LEN.items():
        if len(value[name]) > limit:
            reasons.append(f"{name}은 {limit}자 이하여야 해요")

    if value["source_group"] not in SOURCE_GROUPS:
        reasons.append("source_group은 LOW 또는 HIGH여야 해요")

    cover = value["cover_image_url"]
    if cover and not cover.startswith(("http://", "https://")):
        reasons.append("cover_image_url은 http:// 또는 https:// 로 시작해야 해요")

    _json_text_list(value["keywords_merged_json"], "keywords_merged_json", reasons, allow_empty=True)
    _json_text_list(value["detailed_genres_original_json"], "detailed_genres_original_json", reasons, allow_empty=True)
    genres = _json_text_list(value["detailed_genres_json"], "detailed_genres_json", reasons, allow_empty=False)
    if genres is not None:
        if any(g not in GENRES for g in genres):
            reasons.append("detailed_genres_json에 세부 장르 14개 밖의 값이 있어요")
        if len(set(genres)) != len(genres):
            reasons.append("detailed_genres_json에 같은 장르가 두 번 있어요")

    if reasons:
        return None, reasons
    return BookRow(
        isbn13=value["isbn13"],
        title=value["bookname"],
        authors=value["authors"],
        publisher=value["publisher"],  # 빈 값이면 "" (결정기록 L6 ③)
        description=row["book_introduction"].strip(),
        publication_year_raw=value["publication_year_raw"] or None,
        cover_image_url=cover or None,  # 빈 값이면 NULL, http 는 그대로 (결정기록 L6 ⑩)
        keywords_merged_json=value["keywords_merged_json"],
        detailed_genres_json=value["detailed_genres_json"],
        detailed_genres_original_json=value["detailed_genres_original_json"],
        source_group=value["source_group"],
        genre_group_status=value["genre_group_status"],
        dataset_version=value["dataset_version"],
    ), []


def parse_books_csv(text: str) -> tuple[list[BookRow], list[RowError]]:
    """CSV 글자 전체를 검사한다. 돌려준 오류 목록이 비어야 통과 (하나라도 있으면 쓰지 않음)"""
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

    rows: list[BookRow] = []
    errors: list[RowError] = []
    first_line_of: dict[str, int] = {}  # isbn13 → 처음 나온 줄 번호 (파일 안 중복 찾기)
    first_version: str | None = None  # 파일 안 dataset_version 은 한 값이어야 함
    data_lines = 0

    for values in reader:
        line = reader.line_num  # 파일의 실제 줄 번호 (소개에 줄바꿈이 있으면 그 줄의 끝 번호)
        if not values or all(not v.strip() for v in values):
            continue
        data_lines += 1
        if len(values) != len(names):
            errors.append(RowError(line, f"칸 수가 머리줄({len(names)}칸)과 달라요"))
            continue

        row = dict(zip(names, values))
        checked, reasons = _check_row(row)

        isbn13 = row["isbn13"].strip()
        if ISBN_PATTERN.fullmatch(isbn13):
            if isbn13 in first_line_of:
                reasons.append(f"isbn13이 {first_line_of[isbn13]}번째 줄과 같아요 (한 파일에 같은 책은 한 번만)")
            else:
                first_line_of[isbn13] = line

        version = row["dataset_version"].strip()
        if version:
            if first_version is None:
                first_version = version
            elif version != first_version:
                reasons.append("dataset_version이 앞 줄들과 달라요 (한 파일은 한 판이어야 해요)")

        if reasons:
            errors.append(RowError(line, " / ".join(reasons)))
        else:
            rows.append(checked)

    if data_lines == 0:
        errors.append(RowError(1, "머리줄 아래에 데이터 줄이 없어요"))
    return rows, errors


# ---------------------------------------------------------------------------
# 2) 쓰기: 검사를 통과한 줄 → books (추가/갱신) + holdings (마포중앙도서관)
# ---------------------------------------------------------------------------


def missing_book_columns(db: Session) -> list[str]:
    """DB의 books 표에 아직 없는 새 칸 (있으면 create_tables 를 먼저 돌려야 함)"""
    have = {c["name"] for c in inspect(db.get_bind()).get_columns("books")}
    return [name for name in BOOK_FIELDS if name not in have]


def load_rows(db: Session, rows: list[BookRow], *, dry_run: bool = False) -> LoadResult:
    """검사를 통과한 줄을 쓴다 (한 거래 안에서, 실패하면 아무것도 안 바뀜)

    - 같은 isbn13 이 이미 있으면 칸 값을 새 값으로 갱신, 없으면 새로 넣음. **지우는 일은 없음**
    - dry_run=True 면 세어 보기만 하고 쓰지 않는다
    """
    if not rows:
        raise ValueError("쓸 책이 한 권도 없어요.")

    file_isbns = {r.isbn13 for r in rows}
    existing = {b.isbn13: b for b in db.scalars(select(Book).where(Book.isbn13.in_(file_isbns)))}
    held = set(db.scalars(select(Holding.isbn13).where(Holding.lib_code == MAPO_LIB_CODE)))
    library_added = db.get(Library, MAPO_LIB_CODE) is None
    # DB에 있는 실데이터 책(source_group 있음) 중 이번 파일에 없는 것: 지우지 않고 개수만 알림
    real_in_db = set(db.scalars(select(Book.isbn13).where(Book.source_group.is_not(None))))
    kept = len(real_in_db - file_isbns)

    inserted = updated = unchanged = 0
    try:
        if library_added and not dry_run:
            db.add(Library(lib_code=MAPO_LIB_CODE, name=MAPO_LIB_NAME, address="", homepage=""))
        for r in rows:
            book = existing.get(r.isbn13)
            new_values = {name: getattr(r, name) for name in BOOK_FIELDS}
            if book is None:
                inserted += 1
                if not dry_run:
                    db.add(Book(isbn13=r.isbn13, **new_values))
            elif any(getattr(book, k) != v for k, v in new_values.items()):
                updated += 1
                if not dry_run:
                    for k, v in new_values.items():
                        setattr(book, k, v)
            else:
                unchanged += 1
        if not dry_run:
            db.flush()  # 도서관 · 책을 먼저 저장해야 소장 줄의 외래키 검사를 통과한다
        new_holdings = sorted(file_isbns - held)
        if not dry_run:
            db.add_all(Holding(lib_code=MAPO_LIB_CODE, isbn13=isbn13) for isbn13 in new_holdings)
            db.commit()  # 여기서 한 번에 확정
    except Exception:
        db.rollback()
        raise
    return LoadResult(inserted, updated, unchanged, len(new_holdings), library_added, kept)


# ---------------------------------------------------------------------------
# 3) 실행
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None, session_factory=None) -> int:
    """명령줄 실행. 성공 0, 실패 1. session_factory 는 테스트에서 메모리 DB를 넘길 때만 쓴다"""
    parser = argparse.ArgumentParser(description="PM v3 책 CSV를 books 표에 불러온다 (추가/갱신, 지우지 않음)")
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

    rows, errors = parse_books_csv(text)
    if errors:
        print(f"오류 {len(errors)}개 — 아무것도 쓰지 않았어요.")
        for error in errors[:MAX_ERRORS_SHOWN]:
            print(" ", error)
        if len(errors) > MAX_ERRORS_SHOWN:
            print(f"  … 외 {len(errors) - MAX_ERRORS_SHOWN}개")
        return 1

    print(f"검사 통과: {len(rows)}권, dataset_version: {rows[0].dataset_version}")
    for group in SOURCE_GROUPS:
        print(f"  {group}: {sum(r.source_group == group for r in rows)}권")

    if session_factory is None:
        from app.db import SessionLocal  # 실제 DB는 여기서만 연결
        session_factory = SessionLocal

    with session_factory() as db:
        if missing := missing_book_columns(db):
            print(f"books 표에 새 칸 {len(missing)}개가 아직 없어요. 먼저 python -m scripts.create_tables 를 실행해 주세요.")
            return 1
        try:
            result = load_rows(db, rows, dry_run=args.dry_run)
        except ValueError as e:
            print(e)
            return 1

    prefix = "[dry-run] " if args.dry_run else ""
    print(f"{prefix}새로 넣을 책 {result.inserted} · 바뀔 책 {result.updated} · 그대로 {result.unchanged}")
    print(f"{prefix}{MAPO_LIB_NAME}({MAPO_LIB_CODE}) 소장 새 연결 {result.holdings_added}줄"
          + (" · 도서관 줄 새로 만듦" if result.library_added else ""))
    if result.kept_not_in_file:
        print(f"이번 파일에 없는 실데이터 책 {result.kept_not_in_file}권은 지우지 않고 그대로 뒀어요.")
    if args.dry_run:
        print("[dry-run] 실제로는 쓰지 않았어요.")
    else:
        print("books 표에 불러오기를 마쳤어요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
