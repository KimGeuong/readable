"""추천 결과 카드의 해시태그 고르기 (L9 3단계, 결정기록 L9 ① ②)

책마다 붙은 표준 태그(book_tags 표)에서 카드에 보일 해시태그를 최대 3개 고른다.
  - confirmed(근거로 확인된 태그)를 먼저, 모자라면 similar(비슷하다고 계산된 태그)로 채운다
  - 같은 상태 안의 순서: 장르 → 스토리 → 소재 → 태그 사전 순서
    (confidence_score 는 쓰지 않음 — confirmed 일부는 빈 값이고, similar 는 근거마다 크기가 달라 비교할 수 없음)
  - 글자는 DB 가 아니라 **태그 사전(standard_tags.py)에서 꺼낸 고정 글자** (예: "#본격 추리")
  - 태그가 없는 책([샘플] 책 포함)은 빈 목록

mock · ml_mock 추천기 모두 라우터(routers/recommend.py)에서 이 함수 하나로 채운다.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BookTag
from app.standard_tags import STANDARD_TAGS, TAGS_BY_ID

# ★ 스위치: similar 태그로 빈자리를 채울지 (결정기록 L9 ①)
#   True  = 안 A: confirmed 먼저, 3개가 안 되면 similar 로 채움 (기본, 김경 12/01 허락)
#   False = 안 B: confirmed 만 (confirmed 가 없는 책은 해시태그 없음)
#   PM 이 confirmed 만 원하면 이 값만 False 로 바꾸면 된다
HASHTAG_FILL_WITH_SIMILAR = True

MAX_HASHTAGS = 3  # 카드 하나에 보일 해시태그 최대 개수

CONFIRMED = "confirmed"
CATEGORY_ORDER = {"G": 0, "S": 1, "M": 2}  # 태그 ID 첫 글자: 장르 → 스토리 → 소재
DICTIONARY_ORDER = {tag.id: i for i, tag in enumerate(STANDARD_TAGS)}  # 태그 사전 순서 (= 버튼 순서)


def _sort_key(tag_id: str, status: str) -> tuple[int, int, int]:
    """작을수록 앞: (confirmed 이면 0 · 아니면 1, 장르 0 · 스토리 1 · 소재 2, 사전 순서)"""
    return (0 if status == CONFIRMED else 1, CATEGORY_ORDER[tag_id[0]], DICTIONARY_ORDER[tag_id])


def pick_hashtags(tags: list[tuple[str, str]]) -> list[str]:
    """한 책의 (tag_id, tag_status) 목록 → 카드에 보일 해시태그 글자 (최대 MAX_HASHTAGS 개)"""
    usable = [(tag_id, status) for tag_id, status in tags
              if tag_id in TAGS_BY_ID  # 사전에 없는 태그는 보이지 않음 (로더가 이미 막지만 한 번 더)
              and (HASHTAG_FILL_WITH_SIMILAR or status == CONFIRMED)]  # 안 B 면 confirmed 만
    usable.sort(key=lambda t: _sort_key(*t))
    return [TAGS_BY_ID[tag_id].hashtag for tag_id, _ in usable[:MAX_HASHTAGS]]


def get_book_tags(db: Session, isbns: list[str]) -> dict[str, list[tuple[str, str]]]:
    """여러 책의 태그를 한 번에 조회 → {isbn13: [(tag_id, tag_status), …]} (태그 없는 책은 빈 목록)

    L9.3: 해시태그와 추천 이유(reasons.py)가 같은 조회 결과를 쓴다 (book_tags 표를 두 번 읽지 않게)
    """
    tags: dict[str, list[tuple[str, str]]] = {isbn: [] for isbn in isbns}
    if not isbns:
        return {}
    rows = db.execute(select(BookTag.isbn13, BookTag.tag_id, BookTag.tag_status).where(BookTag.isbn13.in_(isbns)))
    for isbn13, tag_id, status in rows:
        tags[isbn13].append((tag_id, status))
    return tags


def hashtags_from(tags: dict[str, list[tuple[str, str]]]) -> dict[str, list[str]]:
    """get_book_tags 결과 → {isbn13: ["#…", …]}"""
    return {isbn: pick_hashtags(book_tags) for isbn, book_tags in tags.items()}


def get_hashtags(db: Session, isbns: list[str]) -> dict[str, list[str]]:
    """여러 책의 해시태그를 한 번에 조회 → {isbn13: ["#…", …]} (태그 없는 책은 빈 목록)"""
    return hashtags_from(get_book_tags(db, isbns))
