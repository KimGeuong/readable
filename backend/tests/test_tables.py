"""로그인 L1 3단계: 새 표 3개(users · sessions · bookshelf)와 표 만들기 스크립트 테스트"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.clock import as_utc, utc_now
from app.models import (
    Book,
    BookshelfItem,
    Holding,
    Library,
    PopularitySnapshot,
    User,
    UserSession,
)
from scripts.create_tables import create_missing_tables
from scripts.seed_sample import seed

OLD_TABLES = ["books", "holdings", "libraries", "popularity_snapshots"]
NEW_TABLES = ["availability_call_counts", "book_availability", "book_tags", "bookshelf", "demand_scores", "genre_demand_scores", "oauth_accounts", "recommendation_feedback", "saved_preferences", "sessions", "users"]  # L2: oauth_accounts 추가 (사용자 허락 11/25) / L4 1단계 허락(11/26): demand_scores 추가 / L6 3단계 허락(작업지시서 2장, 11/29): genre_demand_scores 추가 / L9 1단계 허락(12/01): book_tags 추가 / L10 1단계 허락(12/02): availability_call_counts · book_availability 추가 / L11.2 2단계 허락(12/03): recommendation_feedback 추가 / L11.4 2단계 허락(12/03): saved_preferences 추가
SAMPLE_ISBN = "9790000000001"  # [샘플] 바다로 간 고양이


def _count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def _old_db_engine():
    """로그인 작업 전의 DB 흉내: 기존 표 4개 + [샘플] 데이터만 있는 메모리 DB"""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    old = [Library.__table__, Book.__table__, Holding.__table__, PopularitySnapshot.__table__]
    Library.metadata.create_all(engine, tables=old)
    with Session(engine) as db:
        seed(db)
    return engine


def _row_counts(engine) -> dict[str, int]:
    with Session(engine) as db:
        return {m.__tablename__: _count(db, m) for m in (Library, Book, Holding, PopularitySnapshot)}


# ---------- 표 만들기 스크립트 ----------


def test_create_tables_adds_only_new_tables_and_keeps_old_data():
    engine = _old_db_engine()
    counts_before = _row_counts(engine)

    created, existing = create_missing_tables(engine)

    assert created == NEW_TABLES  # 새 표 3개만 만들어짐
    assert existing == OLD_TABLES  # 기존 표 4개는 "원래 있던 표"
    assert _row_counts(engine) == counts_before  # 기존 데이터 줄 수 그대로
    with Session(engine) as db:
        assert db.get(Book, SAMPLE_ISBN).title == "[샘플] 바다로 간 고양이"  # 내용도 그대로


def test_create_tables_twice_is_safe():
    engine = _old_db_engine()
    create_missing_tables(engine)
    counts = _row_counts(engine)

    created, existing = create_missing_tables(engine)  # 두 번째 실행

    assert created == []
    assert existing == sorted(OLD_TABLES + NEW_TABLES)
    assert _row_counts(engine) == counts


def test_new_tables_columns_match_design():
    """작업지시서 3-2의 칸 이름 · 비워 둘 수 있는지 · 유일 · 기본키"""
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    def nullable(table):
        return {c["name"]: c["nullable"] for c in insp.get_columns(table)}

    users = nullable("users")
    assert set(users) == {
        "id", "login_id", "password_hash", "nickname",
        "failed_login_count", "locked_until", "created_at",
    }
    assert users["login_id"] is True  # L2 구글 계정용
    assert users["password_hash"] is True  # 구글 계정용
    assert users["locked_until"] is True
    assert users["nickname"] is False

    assert set(nullable("sessions")) == {"id", "user_id", "token_hash", "created_at", "expires_at", "remember"}
    assert set(nullable("bookshelf")) == {"user_id", "isbn13", "created_at"}
    assert insp.get_pk_constraint("bookshelf")["constrained_columns"] == ["user_id", "isbn13"]

    # sessions.user_id → users.id 는 "같이 삭제", bookshelf.isbn13 → books 는 삭제 규칙 없음
    session_fk = insp.get_foreign_keys("sessions")[0]
    assert session_fk["referred_table"] == "users"
    assert session_fk["options"].get("ondelete") == "CASCADE"
    shelf_fks = {fk["referred_table"]: fk for fk in insp.get_foreign_keys("bookshelf")}
    assert shelf_fks["users"]["options"].get("ondelete") == "CASCADE"
    assert "ondelete" not in shelf_fks["books"]["options"]


# ---------- 표 규칙 (유일 · 기본키 · 외래키) ----------


def test_user_defaults(db):
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    db.add(user)
    db.commit()

    assert user.id is not None  # 자동 번호
    assert user.failed_login_count == 0
    assert user.locked_until is None
    assert user.created_at is not None


def test_login_id_must_be_unique(db):
    db.add(User(login_id="reader01", password_hash="x", nickname="독자1"))
    db.commit()
    db.add(User(login_id="reader01", password_hash="y", nickname="독자2"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_login_id_can_be_empty_for_many_users(db):
    """구글 계정(L2)은 아이디가 없다: 아이디 없는 사용자가 여러 명이어도 된다"""
    db.add_all([User(nickname="구글1"), User(nickname="구글2")])
    db.commit()
    assert _count(db, User) == 2


def test_same_book_cannot_be_shelved_twice(db):
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    db.add(user)
    db.commit()
    db.add(BookshelfItem(user_id=user.id, isbn13=SAMPLE_ISBN))
    db.commit()

    db.add(BookshelfItem(user_id=user.id, isbn13=SAMPLE_ISBN))
    with pytest.raises(IntegrityError):  # (user_id, isbn13) 기본키가 막음
        db.commit()


def test_bookshelf_rejects_unknown_book(fk_db):
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    fk_db.add(user)
    fk_db.commit()

    fk_db.add(BookshelfItem(user_id=user.id, isbn13="9799999999999"))  # books 에 없는 책
    with pytest.raises(IntegrityError):
        fk_db.commit()


def test_deleting_user_deletes_sessions_and_bookshelf(fk_db):
    keep = User(login_id="keep01", password_hash="x", nickname="남는사람")
    gone = User(login_id="gone01", password_hash="x", nickname="지울사람")
    fk_db.add_all([keep, gone])
    fk_db.commit()
    later = utc_now() + timedelta(days=1)
    for i, user in enumerate([keep, gone]):
        fk_db.add(UserSession(user_id=user.id, token_hash=f"{i:064d}", expires_at=later))
        fk_db.add(BookshelfItem(user_id=user.id, isbn13=SAMPLE_ISBN))
    fk_db.commit()

    fk_db.delete(gone)
    fk_db.commit()
    fk_db.expire_all()

    # 지운 사람의 세션·책장만 없어지고, 다른 사람 것은 그대로
    assert fk_db.scalars(select(UserSession.user_id)).all() == [keep.id]
    assert fk_db.scalars(select(BookshelfItem.user_id)).all() == [keep.id]
    assert fk_db.get(Book, SAMPLE_ISBN) is not None  # 책은 지워지지 않음


# ---------- 시간 (UTC) ----------


def test_as_utc():
    naive = datetime(2026, 11, 24, 12, 0)  # 시간대 없음 → UTC로 간주
    assert as_utc(naive) == datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)

    kst = timezone(timedelta(hours=9))
    assert as_utc(datetime(2026, 11, 24, 9, 0, tzinfo=kst)) == datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    assert as_utc(datetime(2026, 11, 24, 9, 0, tzinfo=kst)).tzinfo == timezone.utc

    assert utc_now().tzinfo == timezone.utc


def test_time_saved_and_compared_correctly(db):
    """SQLite는 시간대를 빼고 돌려준다 → as_utc()를 거치면 넣은 값 그대로, 비교도 정상"""
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    db.add(user)
    db.commit()
    expires = utc_now() + timedelta(days=14)
    db.add(UserSession(user_id=user.id, token_hash="a" * 64, expires_at=expires))
    db.commit()
    db.expire_all()  # DB에서 다시 읽게 함

    saved = db.scalar(select(UserSession.expires_at))
    assert as_utc(saved) == expires  # 마이크로초까지 같은 시각
    assert as_utc(saved) > utc_now()  # 아직 만료 전
    assert as_utc(saved) < utc_now() + timedelta(days=15)
    assert as_utc(db.get(User, user.id).created_at) <= utc_now()
