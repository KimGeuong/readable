"""[샘플] 문학책 15권 + 가짜 수요 점수를 넣고 지우는 시연용 스크립트 (L4 5단계, 작업지시서 3-9)

실행 (backend 폴더 또는 Docker 안에서) — ⚠️ 따로 실행할 때만 들어간다 (seed_sample 은 넣지 않음)
    넣기:  docker compose exec api python -m scripts.seed_literature_sample
    지우기: docker compose exec api python -m scripts.seed_literature_sample --remove

넣는 것
- [샘플] 문학책 15권: ISBN 9790000000201 ~ 9790000000215 (테스트 픽스처의 101~번과 겹치지 않음)
  한국 소설 4 · 한국 시 2 · 한국 수필 2 · 한국 동화(813.8) 1 · 일본 소설 2 · 영미 소설 2 · 기타 외국 소설 2
  소개 글에 가짜 취향 모델의 키워드 사전(taste_model.MOCK_KEYWORDS) 단어가 골고루 들어 있음
- 소장: SAMPLE001 · SAMPLE002 에 나눠서 (인기 목록에는 넣지 않음)
- 가짜 수요 점수: 이 15권 + 기존 [샘플] 5권에 한 줄씩 (SHA-256 고정값, model_version="sample-fake-0.1")
- 여러 번 실행해도 안전: 이미 있는 줄은 건너뛴다

⚠️ 이 책들이 들어가면 기본 추천기(mock)의 결과도 바뀐다 (DB의 모든 소장 책이 후보라서).
   → 시연 전에 넣고, ui-check 전에는 --remove 로 지운다.

--remove: 이 스크립트가 넣은 것만 지운다
- model_version="sample-fake-0.1" 수요 줄 전부, 201~215번의 소장 줄과 책
- 누군가의 내 책장에 담긴 책은 지우지 않고(책장이 깨지지 않게) 소장 줄만 지운 뒤 개수만 알린다
  (소장이 없으면 추천 후보가 아니므로 기본 추천 결과는 원래대로 돌아온다. 결정기록 11/26 L4 1단계)
"""
import argparse
import hashlib
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import mock_data
from app.models import Book, BookshelfItem, DemandScore, Holding, Library

FAKE_DEMAND_VERSION = "sample-fake-0.1"
SAMPLE_LIBRARIES = ("SAMPLE001", "SAMPLE002")
GENERATED_AT = datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)
PREDICTION_START = date(2026, 12, 1)
PREDICTION_END = date(2026, 12, 31)

# (isbn13, kdc, 제목, 소개) — 소개 글에 키워드 사전(성장 · 가족 · 추리 …) 단어가 들어 있음
LITERATURE_SAMPLE_BOOKS = [
    # 한국 소설 4 (813 · 813.6 · 813.7 — 813.8 이 아니므로 소설)
    ("9790000000201", "813.6", "[샘플] 우리 집 마당의 봄",
     "가족과 함께 자라는 소녀의 성장 이야기. 따뜻하고 잔잔한 일상을 담은 소설 (샘플)"),
    ("9790000000202", "813.7", "[샘플] 골목 끝 탐정사무소",
     "작은 동네에서 벌어지는 추리와 미스터리, 끝까지 긴장을 놓을 수 없는 소설 (샘플)"),
    ("9790000000203", "813.6", "[샘플] 다시 걷는 사람들",
     "상처를 안고 사는 사람들이 관계 속에서 회복해 가는 위로의 소설 (샘플)"),
    ("9790000000204", "813.7", "[샘플] 열일곱의 여름",
     "우정과 첫사랑, 그리고 이별을 겪으며 성장하는 청소년 소설 (샘플)"),
    # 한국 시 2 (811)
    ("9790000000205", "811", "[샘플] 바람이 머무는 자리",
     "잔잔한 일상과 바다를 노래한 시 모음. 지친 마음에 위로와 힐링 (샘플)"),
    ("9790000000206", "811", "[샘플] 너에게 보내는 편지",
     "사랑과 이별, 그리고 희망을 담은 짧은 시들 (샘플)"),
    # 한국 수필 2 (814)
    ("9790000000207", "814", "[샘플] 고양이와 보낸 계절",
     "고양이와 함께하는 따뜻한 일상을 기록한 에세이 (샘플)"),
    ("9790000000208", "814", "[샘플] 혼자 떠나는 여행",
     "낯선 도시를 걸으며 꿈과 희망을 다시 찾는 여행 에세이 (샘플)"),
    # 한국 동화 1 (813.8)
    ("9790000000209", "813.8", "[샘플] 별을 찾는 아기 곰",
     "꿈을 찾아 떠나는 아기 곰의 모험과 우정 이야기 (샘플)"),
    # 일본 소설 2 (833)
    ("9790000000210", "833", "[샘플] 교토의 작은 서점",
     "작은 서점에서 만난 사람들의 관계와 위로, 잔잔한 힐링 소설 (샘플)"),
    ("9790000000211", "833", "[샘플] 밤 열차의 수수께끼",
     "밤 열차 안에서 일어난 사건을 쫓는 추리 소설. 마지막까지 긴장 (샘플)"),
    # 영미 소설 2 (843)
    ("9790000000212", "843", "[샘플] 바다 건너 등대지기",
     "바다 위 등대에서 홀로 살아가는 노인의 상처와 회복 이야기 (샘플)"),
    ("9790000000213", "843", "[샘플] 마법 학교의 겨울",
     "마법 학교에 입학한 소년의 판타지 모험과 성장 (샘플)"),
    # 기타 외국 소설 2 (863 프랑스 · 853 독일)
    ("9790000000214", "863", "[샘플] 파리의 오래된 아파트",
     "한 아파트에 사는 이웃들의 유쾌한 일상과 따뜻한 관계 (샘플)"),
    ("9790000000215", "853", "[샘플] 숲속 시계탑의 비밀",
     "오래된 시계탑에 얽힌 역사와 미스터리를 따라가는 소설 (샘플)"),
]
LITERATURE_SAMPLE_ISBNS = [row[0] for row in LITERATURE_SAMPLE_BOOKS]


@dataclass
class SeedResult:
    books_added: int
    holdings_added: int
    demand_added: int


@dataclass
class RemoveResult:
    demand_removed: int
    holdings_removed: int
    books_removed: int
    kept_in_bookshelf: int  # 내 책장에 담겨 있어서 지우지 않은 책 수


def library_for(index: int) -> str:
    """책을 두 도서관에 번갈아 나눈다 (0번째 → SAMPLE001, 1번째 → SAMPLE002, ...)"""
    return SAMPLE_LIBRARIES[index % 2]


def fake_demand_score(isbn13: str) -> float:
    """[가짜] 0~1 수요 점수: isbn13 의 SHA-256 첫 바이트 (같은 책이면 항상 같은 값)"""
    digest = hashlib.sha256(f"demand|{isbn13}".encode("utf-8")).digest()
    return round(digest[0] / 255, 2)


def seed_literature(db: Session) -> SeedResult:
    """문학 샘플 15권 + 소장 + 가짜 수요 점수를 넣는다. 이미 있는 줄은 건너뜀"""
    missing_libs = [code for code in SAMPLE_LIBRARIES if db.get(Library, code) is None]
    if missing_libs:
        raise ValueError("[샘플] 도서관이 없어요. 먼저 scripts.seed_sample 을 실행해 주세요.")

    books_added = holdings_added = demand_added = 0
    for isbn13, kdc, title, description in LITERATURE_SAMPLE_BOOKS:
        if db.get(Book, isbn13) is None:
            db.add(Book(isbn13=isbn13, title=title, authors="샘플 작가", publisher="샘플출판사",
                        kdc=kdc, description=description))
            books_added += 1
    db.flush()  # 책을 먼저 저장해야 소장 · 수요 줄의 외래키 검사를 통과한다

    for index, isbn13 in enumerate(LITERATURE_SAMPLE_ISBNS):
        lib_code = library_for(index)
        if db.get(Holding, (lib_code, isbn13)) is None:
            db.add(Holding(lib_code=lib_code, isbn13=isbn13, shelf="[샘플] 문학 시연"))
            holdings_added += 1

    # 수요 점수: 문학 샘플 15권 + 기존 [샘플] 5권 (DB에 있는 책만, 이미 줄이 있으면 그대로 둠)
    targets = LITERATURE_SAMPLE_ISBNS + [row["isbn13"] for row in mock_data.BOOKS]
    existing_books = set(db.scalars(select(Book.isbn13).where(Book.isbn13.in_(targets))))
    for isbn13 in targets:
        if isbn13 not in existing_books or db.get(DemandScore, isbn13) is not None:
            continue
        score = fake_demand_score(isbn13)
        db.add(DemandScore(
            isbn13=isbn13, predicted_demand=round(score * 20, 1), demand_score=score,
            model_version=FAKE_DEMAND_VERSION, generated_at=GENERATED_AT,
            prediction_start=PREDICTION_START, prediction_end=PREDICTION_END,
        ))
        demand_added += 1

    db.commit()
    return SeedResult(books_added, holdings_added, demand_added)


def remove_literature(db: Session) -> RemoveResult:
    """이 스크립트가 넣은 것만 지운다 (다른 수요 줄 · 다른 책은 그대로)"""
    shelved = set(db.scalars(
        select(BookshelfItem.isbn13).where(BookshelfItem.isbn13.in_(LITERATURE_SAMPLE_ISBNS)).distinct()
    ))
    removable = [i for i in LITERATURE_SAMPLE_ISBNS if i not in shelved]

    demand_removed = db.execute(
        delete(DemandScore).where(DemandScore.model_version == FAKE_DEMAND_VERSION)
    ).rowcount
    holdings_removed = db.execute(
        delete(Holding).where(Holding.isbn13.in_(LITERATURE_SAMPLE_ISBNS))
    ).rowcount
    # 지울 책에 남은 다른 수요 줄도 지운다 (PostgreSQL 은 책을 지우면 같이 지우지만, 순서를 분명히 하려고 먼저)
    db.execute(delete(DemandScore).where(DemandScore.isbn13.in_(removable)))
    books_removed = db.execute(delete(Book).where(Book.isbn13.in_(removable))).rowcount if removable else 0
    db.commit()
    return RemoveResult(demand_removed, holdings_removed, books_removed, len(shelved))


def count_literature_books(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Book).where(Book.isbn13.in_(LITERATURE_SAMPLE_ISBNS)))


def main(argv: list[str] | None = None, session_factory=None) -> int:
    """명령줄 실행. 성공 0, 실패 1. session_factory 는 테스트에서 메모리 DB를 넘길 때만 쓴다"""
    parser = argparse.ArgumentParser(description="[샘플] 문학책 15권 + 가짜 수요 점수 넣기/지우기 (시연용)")
    parser.add_argument("--remove", action="store_true", help="이 스크립트가 넣은 것만 지움")
    args = parser.parse_args(argv)

    if session_factory is None:
        from app.db import Base, SessionLocal, engine

        Base.metadata.create_all(engine)  # demand_scores 표가 없으면 만든다 (이미 있는 표는 그대로)
        session_factory = SessionLocal

    with session_factory() as db:
        if args.remove:
            r = remove_literature(db)
            print(f"[샘플] 문학 샘플 지우기 완료: 책 {r.books_removed}권, 소장 {r.holdings_removed}줄, "
                  f"가짜 수요 {r.demand_removed}줄")
            if r.kept_in_bookshelf:
                print(f"내 책장에 담긴 책 {r.kept_in_bookshelf}권은 지우지 않았어요 (소장 줄만 지워서 추천에는 나오지 않음).")
            return 0
        try:
            r = seed_literature(db)
        except ValueError as e:
            print(e)
            return 1
        print(f"[샘플] 문학 샘플 넣기 완료: 책 {r.books_added}권, 소장 {r.holdings_added}줄, "
              f"가짜 수요 {r.demand_added}줄 (이미 있던 줄은 건너뜀)")
        print("⚠️ 기본 추천기(mock)의 결과도 바뀝니다. ui-check 전에는 --remove 로 지워 주세요.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
