"""L4 5단계: 문학 샘플 스크립트(scripts/seed_literature_sample.py) 테스트 — 모두 메모리 DB

- 넣기: 15권 · kdc 분포 · 키워드 사전 단어 · 두 도서관 소장 · 가짜 수요 20줄 · 두 번 실행해도 안전
- 지우기(--remove): 이 스크립트가 넣은 것만, 내 책장에 담긴 책은 남기고 소장만 지움
- --remove 뒤 기본 추천기(mock) 결과가 원래대로 돌아옴
- 시연: ml_mock 으로 여러 권 · [샘플] 키워드 이유 · 언어권 거르기
"""
from collections import Counter
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import func, select

from app.literature_rules import form_of, region_of
from app.ml_mock_recommender import MlMockRecommender
from app.models import Book, BookshelfItem, DemandScore, Holding, Library, PopularitySnapshot, User
from app.recommender import MockRecommender, RecommendContext
from app.taste_model import MOCK_KEYWORDS, MockTasteModel
from scripts.seed_literature_sample import (
    FAKE_DEMAND_VERSION,
    LITERATURE_SAMPLE_BOOKS,
    LITERATURE_SAMPLE_ISBNS,
    count_literature_books,
    main,
    remove_literature,
    seed_literature,
)

SAMPLE_ISBNS = [f"979000000000{i}" for i in range(1, 6)]
QUERIES = ["모험", "아무거나", "소설", "가족 이야기가 있는 따뜻한 성장 소설"]


def count(db, model, *where) -> int:
    stmt = select(func.count()).select_from(model)
    for w in where:
        stmt = stmt.where(w)
    return db.scalar(stmt)


def mock_results(db) -> dict:
    """기본 추천기(mock)의 결과: 질문 몇 개 × (전체 · 문학 · 도서관)"""
    rec = MockRecommender()
    return {
        (q, genre, libs): [(r.isbn13, r.score) for r in rec.recommend(db, q, genre, list(libs) if libs else None, 5)]
        for q in QUERIES for genre, libs in [(None, None), ("문학", None), (None, ("SAMPLE002",))]
    }


# ---------- 넣기 ----------


def test_책_15권_번호와_분포():
    assert LITERATURE_SAMPLE_ISBNS == [f"9790000000{n}" for n in range(201, 216)]
    kinds = Counter((region_of(kdc), form_of(kdc)) for _, kdc, _, _ in LITERATURE_SAMPLE_BOOKS)
    assert kinds == {
        ("한국문학", "소설"): 4, ("한국문학", "시"): 2, ("한국문학", "수필·에세이"): 2, ("한국문학", "동화"): 1,
        ("일본문학", "소설"): 2, ("영미문학", "소설"): 2, ("기타 외국문학", "소설"): 2,
    }
    assert all(title.startswith("[샘플]") for _, _, title, _ in LITERATURE_SAMPLE_BOOKS)


def test_키워드_사전_단어가_골고루_들어_있음():
    texts = [f"{title} {desc}" for _, _, title, desc in LITERATURE_SAMPLE_BOOKS]
    assert all(any(k in t for k in MOCK_KEYWORDS) for t in texts)  # 모든 책에 하나 이상
    assert all(any(k in t for t in texts) for k in MOCK_KEYWORDS)  # 사전 25개 모두 어딘가에


def test_넣기(db):
    result = seed_literature(db)

    assert (result.books_added, result.holdings_added, result.demand_added) == (15, 15, 20)
    assert count_literature_books(db) == 15
    libs = Counter(db.scalars(select(Holding.lib_code).where(Holding.isbn13.in_(LITERATURE_SAMPLE_ISBNS))))
    assert libs == {"SAMPLE001": 8, "SAMPLE002": 7}  # 두 도서관에 나눔
    assert count(db, PopularitySnapshot, PopularitySnapshot.isbn13.in_(LITERATURE_SAMPLE_ISBNS)) == 0

    demand = db.scalars(select(DemandScore)).all()
    assert sorted(d.isbn13 for d in demand) == sorted(LITERATURE_SAMPLE_ISBNS + SAMPLE_ISBNS)
    assert {d.model_version for d in demand} == {FAKE_DEMAND_VERSION}
    assert all(0 <= d.demand_score <= 1 and d.prediction_start <= d.prediction_end for d in demand)


def test_두_번_넣어도_안전(db):
    seed_literature(db)
    before = (count(db, Book), count(db, Holding), count(db, DemandScore))
    again = seed_literature(db)
    assert (again.books_added, again.holdings_added, again.demand_added) == (0, 0, 0)
    assert (count(db, Book), count(db, Holding), count(db, DemandScore)) == before


def test_가짜_수요는_고정값(db):
    seed_literature(db)
    first = {d.isbn13: d.demand_score for d in db.scalars(select(DemandScore))}
    remove_literature(db)
    seed_literature(db)
    assert {d.isbn13: d.demand_score for d in db.scalars(select(DemandScore))} == first


def test_이미_있는_수요_줄은_건너뜀(db):
    """ML팀 CSV로 넣은 줄이 있으면 덮어쓰지 않는다"""
    db.add(DemandScore(isbn13=SAMPLE_ISBNS[0], predicted_demand=3, demand_score=0.11, model_version="ml-v1",
                       generated_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
                       prediction_start=date(2026, 12, 1), prediction_end=date(2026, 12, 31)))
    db.commit()
    assert seed_literature(db).demand_added == 19
    assert db.get(DemandScore, SAMPLE_ISBNS[0]).model_version == "ml-v1"


def test_샘플_도서관이_없으면_오류(empty_db):
    with pytest.raises(ValueError, match="seed_sample"):
        seed_literature(empty_db)
    assert count(empty_db, Book) == 0


@pytest.fixture
def empty_db():
    from tests.conftest import _make_session_factory

    with _make_session_factory(with_sample=False)() as session:
        yield session


# ---------- 지우기 ----------


def test_지우기는_이_스크립트가_넣은_것만(db):
    seed_literature(db)
    # 이 스크립트가 넣지 않은 수요 줄 (다른 model_version) 은 남아야 한다
    db.get(DemandScore, SAMPLE_ISBNS[0]).model_version = "ml-v1"
    db.commit()

    r = remove_literature(db)

    assert (r.books_removed, r.holdings_removed, r.demand_removed, r.kept_in_bookshelf) == (15, 15, 19, 0)
    assert count_literature_books(db) == 0
    assert db.scalars(select(DemandScore.model_version)).all() == ["ml-v1"]
    assert count(db, Book) == 5 and count(db, Library) == 2  # 기존 [샘플] 그대로
    assert count(db, Holding) == 6


def test_지우기_두_번_해도_안전(db):
    seed_literature(db)
    remove_literature(db)
    r = remove_literature(db)
    assert (r.books_removed, r.holdings_removed, r.demand_removed) == (0, 0, 0)


def test_내_책장에_담긴_책은_남기고_소장만_지움(fk_db):
    seed_literature(fk_db)
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    fk_db.add(user)
    fk_db.commit()
    kept = LITERATURE_SAMPLE_ISBNS[0]
    fk_db.add(BookshelfItem(user_id=user.id, isbn13=kept))
    fk_db.commit()

    r = remove_literature(fk_db)  # 외래키 검사가 켜진 DB: 책장에 담긴 책을 지우려 하면 여기서 오류가 남

    assert r.kept_in_bookshelf == 1 and r.books_removed == 14
    assert fk_db.get(Book, kept) is not None  # 책장이 깨지지 않음
    assert count(fk_db, Holding, Holding.isbn13 == kept) == 0  # 소장은 지움 → 추천 후보 아님
    assert count(fk_db, BookshelfItem) == 1
    assert count(fk_db, DemandScore) == 0


# ---------- 기본 추천기(mock) 결과 ----------


def test_넣으면_mock_결과가_바뀌고_지우면_원래대로(db):
    original = mock_results(db)
    seed_literature(db)
    assert mock_results(db) != original  # ⚠️ 그래서 ui-check 전에는 --remove
    remove_literature(db)
    assert mock_results(db) == original
    assert [s for _, s in original[("모험", None, None)]] == [0.90, 0.82, 0.58]


def test_책장에_담긴_책이_남아도_mock_결과는_원래대로(fk_db):
    original = mock_results(fk_db)
    seed_literature(fk_db)
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    fk_db.add(user)
    fk_db.commit()
    fk_db.add(BookshelfItem(user_id=user.id, isbn13=LITERATURE_SAMPLE_ISBNS[3]))
    fk_db.commit()

    remove_literature(fk_db)
    assert mock_results(fk_db) == original


# ---------- 시연 (ml_mock) ----------


def test_ml_mock_시연_문장은_여러_권과_키워드_이유(db):
    seed_literature(db)
    query = "가족 이야기가 있는 따뜻한 성장 소설"
    recs = MlMockRecommender(MockTasteModel(), 0.8, 0.2).recommend(
        db, query, None, None, 5, context=RecommendContext(query=query))

    assert len(recs) == 5
    with_reason = [r for r in recs if r.reason]
    assert len(with_reason) >= 3
    assert all(r.reason.startswith("[샘플] 취향 키워드 '") for r in with_reason)
    assert "9790000000201" in {r.isbn13 for r in recs}  # 가족 · 성장 · 따뜻 셋 다 있는 책


def test_ml_mock_API_언어권_형식(ml_mock_client, ml_mock_db_factory):
    with ml_mock_db_factory() as db:
        seed_literature(db)

    def isbns(prefs):
        r = ml_mock_client.post("/api/recommend", json={"query": "취향 선택", "preferences": prefs})
        assert r.status_code == 200
        return {b["isbn13"] for b in r.json()["books"]}

    korean_novels = isbns({"regions": ["한국문학"], "forms": ["소설"]})
    assert len(korean_novels) >= 3
    assert korean_novels <= {"9790000000001", "9790000000201", "9790000000202", "9790000000203", "9790000000204"}
    assert isbns({"regions": ["일본문학"]}) == {"9790000000210", "9790000000211"}


# ---------- 실행 main ----------


def test_main_넣기와_지우기(ml_mock_db_factory, capsys):
    assert main([], ml_mock_db_factory) == 0
    assert "책 15권, 소장 15줄, 가짜 수요 20줄" in capsys.readouterr().out
    assert main([], ml_mock_db_factory) == 0
    assert "책 0권, 소장 0줄, 가짜 수요 0줄" in capsys.readouterr().out
    assert main(["--remove"], ml_mock_db_factory) == 0
    assert "책 15권, 소장 15줄, 가짜 수요 20줄" in capsys.readouterr().out
    with ml_mock_db_factory() as db:
        assert count_literature_books(db) == 0


def test_main_샘플_도서관이_없으면_실패(capsys):
    from tests.conftest import _make_session_factory

    assert main([], _make_session_factory(with_sample=False)) == 1
    assert "seed_sample" in capsys.readouterr().out
