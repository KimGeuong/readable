"""L11.2 4단계: 추천 반응 집계 스크립트 (scripts.feedback_summary) — 읽기만 · 숫자만"""
from sqlalchemy import select

from app.models import RecommendationFeedback, User
from scripts.feedback_summary import format_summary, main, summarize

CAT = "9790000000001"
SECOND = "9790000000002"
THIRD = "9790000000003"


def _add(factory, rows):
    """rows = [(아이디, 책, 반응, recommender)] → 회원을 만들고 반응을 넣는다"""
    with factory() as db:
        users = {}
        for login_id, isbn13, reaction, recommender in rows:
            if login_id not in users:
                users[login_id] = User(login_id=login_id, password_hash="x", nickname=f"닉_{login_id}")
                db.add(users[login_id])
                db.flush()
            db.add(RecommendationFeedback(
                user_id=users[login_id].id, isbn13=isbn13, reaction=reaction, recommender=recommender,
            ))
        db.commit()


def _snapshot(factory):
    with factory() as db:
        return [
            (r.id, r.user_id, r.isbn13, r.reaction, r.recommender)
            for r in db.scalars(select(RecommendationFeedback).order_by(RecommendationFeedback.id))
        ]


SAMPLE_ROWS = [
    ("secretreader1", CAT, "positive", "ml_mock"),
    ("secretreader1", SECOND, "positive", "ml_mock"),
    ("secretreader2", CAT, "neutral", "ml_mock"),
    ("secretreader2", THIRD, "negative", "mock"),
]


def test_empty_says_no_reactions(auth_db_factory, capsys):
    assert main([], auth_db_factory) == 0
    assert capsys.readouterr().out.splitlines() == ["추천 반응 집계 (읽기 전용)", "아직 반응이 없어요"]


def test_counts_ratios_and_recommenders(auth_db_factory, capsys):
    _add(auth_db_factory, SAMPLE_ROWS)
    assert main([], auth_db_factory) == 0
    assert capsys.readouterr().out.splitlines() == [
        "추천 반응 집계 (읽기 전용)",
        "전체 4건",
        "  좋아요(positive) 2건 50.0%",
        "  보통이에요(neutral) 1건 25.0%",
        "  별로예요(negative) 1건 25.0%",
        "recommender 별",
        "  ml_mock 전체 3 · 좋아요 2 · 보통이에요 1 · 별로예요 0",  # 많은 순
        "  mock 전체 1 · 좋아요 0 · 보통이에요 0 · 별로예요 1",
    ]


def test_output_has_no_member_or_book_info(auth_db_factory, capsys):
    """회원 아이디 · 닉네임 · 책 번호 · 책 제목은 출력하지 않는다"""
    _add(auth_db_factory, SAMPLE_ROWS)
    main([], auth_db_factory)
    out = capsys.readouterr().out
    for secret in ["secretreader", "닉_", CAT, SECOND, THIRD, "샘플", "login_id", "user_id", "isbn"]:
        assert secret not in out


def test_summary_has_numbers_only(auth_db_factory):
    """집계 결과 자체에 회원 · 책 정보 칸이 없다 (출력 전에 이미 숫자만)"""
    _add(auth_db_factory, SAMPLE_ROWS)
    with auth_db_factory() as db:
        summary = summarize(db)
    assert set(summary) == {"total", "by_reaction", "by_recommender"}
    assert summary["by_reaction"] == {"positive": 2, "neutral": 1, "negative": 1}
    assert summary["by_recommender"] == {
        "ml_mock": {"positive": 2, "neutral": 1, "negative": 0},
        "mock": {"positive": 0, "neutral": 0, "negative": 1},
    }


def test_read_only_db_unchanged(auth_db_factory, capsys):
    _add(auth_db_factory, SAMPLE_ROWS)
    before = _snapshot(auth_db_factory)
    main([], auth_db_factory)
    main([], auth_db_factory)
    assert _snapshot(auth_db_factory) == before


def test_ratio_rounding():
    summary = {"total": 3, "by_reaction": {"positive": 1, "neutral": 1, "negative": 1}, "by_recommender": {"ai": {"positive": 1, "neutral": 1, "negative": 1}}}
    lines = format_summary(summary)
    assert "  좋아요(positive) 1건 33.3%" in lines
    assert "  ai 전체 3 · 좋아요 1 · 보통이에요 1 · 별로예요 1" in lines
