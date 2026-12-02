"""L11.2 2단계: 추천 반응 표(recommendation_feedback)와 API (GET · PUT · DELETE /api/feedback/{isbn13})"""
import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.exc import IntegrityError

from app import auth_crud
from app.models import Book, RecommendationFeedback, User
from scripts.create_tables import create_missing_tables

URL = "/api/feedback"
CAT = "9790000000001"  # [샘플] 바다로 간 고양이
SECOND = "9790000000002"
POPULAR_ONLY = "9790000000099"  # 인기 목록에만 있고 books 표에는 없는 번호
PASSWORD = "correct-horse"
LOGIN_REQUIRED = {"detail": "로그인이 필요해요"}
NOT_FOUND = {"detail": "책을 찾을 수 없습니다"}
INVALID = {"detail": "입력한 내용을 확인해 주세요"}
FORBIDDEN = {"detail": "허용되지 않은 요청이에요"}
EVIL = {"Origin": "https://evil.example.com"}


def _signup(client, login_id="reader01"):
    """가입하면 바로 로그인 상태가 된다"""
    client.cookies.clear()
    r = client.post("/api/auth/signup", json={"login_id": login_id, "password": PASSWORD, "nickname": "책벌레"})
    assert r.status_code == 201


def _put(client, isbn13=CAT, headers=None, **body):
    return client.put(f"{URL}/{isbn13}", json=body, headers=headers)


def _get(client, isbn13=CAT):
    return client.get(f"{URL}/{isbn13}")


def _rows(factory) -> list[RecommendationFeedback]:
    with factory() as db:
        return list(db.scalars(select(RecommendationFeedback).order_by(RecommendationFeedback.id)))


def _count(factory) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(RecommendationFeedback))


# ---------- 표 모양 (작업지시서 1장) ----------


def test_table_columns_and_rules():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    columns = {c["name"]: c["nullable"] for c in insp.get_columns("recommendation_feedback")}
    # 검색 문장 · 취향 · IP · 브라우저 정보 칸은 없음
    assert set(columns) == {
        "id", "user_id", "isbn13", "reaction", "displayed_rank",
        "recommender", "dataset_version", "created_at", "updated_at",
    }
    assert columns["displayed_rank"] is True  # 내 서재에서 연 상세는 순위 없음
    assert columns["dataset_version"] is True
    assert columns["reaction"] is False
    assert columns["user_id"] is False
    assert columns["isbn13"] is False

    uniques = insp.get_unique_constraints("recommendation_feedback")
    assert [u["column_names"] for u in uniques] == [["user_id", "isbn13"]]

    fks = {fk["referred_table"]: fk for fk in insp.get_foreign_keys("recommendation_feedback")}
    assert fks["users"]["options"].get("ondelete") == "CASCADE"  # 탈퇴하면 같이 삭제
    assert "ondelete" not in fks["books"]["options"]  # bookshelf 와 같음


def _user(db, login_id="reader01") -> User:
    user = User(login_id=login_id, password_hash="x", nickname="독자")
    db.add(user)
    db.commit()
    return user


def _row(user_id, isbn13=CAT, reaction="positive", rank=None) -> RecommendationFeedback:
    return RecommendationFeedback(user_id=user_id, isbn13=isbn13, reaction=reaction, displayed_rank=rank, recommender="mock")


def test_db_unique_key_blocks_second_row(fk_db):
    user = _user(fk_db)
    fk_db.add(_row(user.id))
    fk_db.commit()
    fk_db.add(_row(user.id, reaction="negative"))
    with pytest.raises(IntegrityError):
        fk_db.commit()


@pytest.mark.parametrize("reaction, rank", [("like", None), ("", None), ("POSITIVE", None), ("positive", 0), ("positive", 6)])
def test_db_check_rejects_bad_values(fk_db, reaction, rank):
    """화면 · API 검사를 건너뛰어도 DB 가 막는다"""
    user = _user(fk_db)
    fk_db.add(_row(user.id, reaction=reaction, rank=rank))
    with pytest.raises(IntegrityError):
        fk_db.commit()


def test_db_rejects_unknown_book(fk_db):
    user = _user(fk_db)
    fk_db.add(_row(user.id, isbn13="9799999999999"))
    with pytest.raises(IntegrityError):
        fk_db.commit()


# ---------- 로그인 안 함 → 401 ----------


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("get", f"{URL}/{CAT}", None),
        ("put", f"{URL}/{CAT}", {"reaction": "positive"}),
        ("put", f"{URL}/{CAT}", {"reaction": "like"}),  # 값이 틀려도 로그인 검사가 먼저
        ("put", f"{URL}/abc", {"reaction": "positive"}),  # 형식이 틀려도 로그인 검사가 먼저
        ("delete", f"{URL}/{CAT}", None),
    ],
)
def test_without_login_401(auth_client, auth_db_factory, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    r = getattr(auth_client, method)(path, **kwargs)
    assert r.status_code == 401
    assert r.json() == LOGIN_REQUIRED
    assert _count(auth_db_factory) == 0  # 비회원은 저장하지 않음


# ---------- 저장 · 조회 ----------


def test_get_before_any_reaction_is_null(auth_client):
    _signup(auth_client)
    r = _get(auth_client)
    assert r.status_code == 200
    assert r.json() == {"isbn13": CAT, "reaction": None, "displayed_rank": None}


def test_put_saves_and_get_returns_it(auth_client, auth_db_factory):
    _signup(auth_client)
    r = _put(auth_client, reaction="positive", displayed_rank=2)
    assert r.status_code == 200
    assert r.json() == {"isbn13": CAT, "reaction": "positive", "displayed_rank": 2}
    assert _get(auth_client).json() == r.json()

    [row] = _rows(auth_db_factory)
    assert row.reaction == "positive"
    assert row.displayed_rank == 2
    assert row.recommender == "mock"  # 테스트 서버의 RECOMMENDER (conftest)
    assert row.dataset_version is None  # [샘플] 책은 데이터 판 이름이 없음
    assert row.created_at is not None and row.updated_at is not None


def test_put_without_rank_saves_null(auth_client):
    """내 서재에서 연 상세: 순위를 보내지 않음"""
    _signup(auth_client)
    assert _put(auth_client, reaction="neutral").json() == {"isbn13": CAT, "reaction": "neutral", "displayed_rank": None}


def test_put_copies_book_dataset_version(auth_client, auth_db_factory):
    with auth_db_factory() as db:
        db.get(Book, CAT).dataset_version = "book-master-sha256-abc123def456"
        db.commit()
    _signup(auth_client)
    _put(auth_client, reaction="negative")
    assert _rows(auth_db_factory)[0].dataset_version == "book-master-sha256-abc123def456"


def test_change_reaction_keeps_one_row_and_overwrites(auth_client, auth_db_factory):
    """다른 버튼을 누르면 바꿈. 순위 등도 마지막으로 누른 때 값으로 (결정기록 L11.2 ①)"""
    _signup(auth_client)
    _put(auth_client, reaction="positive", displayed_rank=3)
    created_at = _rows(auth_db_factory)[0].created_at

    r = _put(auth_client, reaction="negative")  # 내 서재에서 다시 열어 바꿈
    assert r.status_code == 200
    assert r.json() == {"isbn13": CAT, "reaction": "negative", "displayed_rank": None}

    [row] = _rows(auth_db_factory)
    assert row.reaction == "negative"
    assert row.displayed_rank is None
    assert row.created_at == created_at  # 처음 누른 시각은 그대로
    assert row.updated_at >= created_at


def test_same_put_twice_is_idempotent(auth_client, auth_db_factory):
    _signup(auth_client)
    first = _put(auth_client, reaction="positive", displayed_rank=1)
    again = _put(auth_client, reaction="positive", displayed_rank=1)
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    assert _count(auth_db_factory) == 1


def test_reactions_are_per_book(auth_client):
    _signup(auth_client)
    _put(auth_client, CAT, reaction="positive")
    _put(auth_client, SECOND, reaction="negative")
    assert _get(auth_client, CAT).json()["reaction"] == "positive"
    assert _get(auth_client, SECOND).json()["reaction"] == "negative"


# ---------- 취소 ----------


def test_delete_cancels(auth_client, auth_db_factory):
    _signup(auth_client)
    _put(auth_client, reaction="positive")
    r = auth_client.delete(f"{URL}/{CAT}")
    assert r.status_code == 204
    assert r.content == b""
    assert _get(auth_client).json()["reaction"] is None
    assert _count(auth_db_factory) == 0


@pytest.mark.parametrize("isbn13", [CAT, POPULAR_ONLY, "abc"])
def test_delete_missing_still_204(auth_client, isbn13):
    _signup(auth_client)
    assert auth_client.delete(f"{URL}/{isbn13}").status_code == 204


# ---------- 형식 오류 · 없는 책 ----------


@pytest.mark.parametrize("isbn13", ["abc", "979000000000", "97900000000011", "979-0000000001", "９７９００００００００１", POPULAR_ONLY])
def test_bad_or_unknown_isbn_404(auth_client, auth_db_factory, isbn13):
    _signup(auth_client)
    r = _put(auth_client, isbn13, reaction="positive")
    assert r.status_code == 404
    assert r.json() == NOT_FOUND  # 내 서재 · 상세 API 와 같은 문장
    g = _get(auth_client, isbn13)
    assert g.status_code == 404
    assert g.json() == NOT_FOUND
    assert _count(auth_db_factory) == 0


@pytest.mark.parametrize(
    "body",
    [
        {},  # reaction 없음
        {"reaction": "like"},
        {"reaction": "POSITIVE"},
        {"reaction": ""},
        {"reaction": None},
        {"reaction": 1},
        {"reaction": "positive", "displayed_rank": 0},
        {"reaction": "positive", "displayed_rank": 6},
        {"reaction": "positive", "displayed_rank": "3"},  # 글자 숫자
        {"reaction": "positive", "displayed_rank": 2.5},
        {"reaction": "positive", "displayed_rank": 3.0},
        {"reaction": "positive", "displayed_rank": True},
        {"reaction": "positive", "user_id": 1},  # 회원 번호를 본문으로 보낼 수 없음
        {"reaction": "positive", "query": "검색 문장"},  # 모르는 칸
    ],
)
def test_bad_body_422(auth_client, auth_db_factory, body):
    _signup(auth_client)
    r = auth_client.put(f"{URL}/{CAT}", json=body)
    assert r.status_code == 422
    assert r.json() == INVALID  # 새 API 끼리 같은 모양 (입력값을 되돌려 보여 주지 않음)
    assert _count(auth_db_factory) == 0


def test_body_not_object_422(auth_client):
    _signup(auth_client)
    r = auth_client.put(f"{URL}/{CAT}", content=b"positive", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json() == INVALID


# ---------- 남의 반응 ----------


def test_cannot_see_or_change_others_reaction(auth_client, auth_db_factory):
    _signup(auth_client, "alice01")
    _put(auth_client, reaction="positive", displayed_rank=1)
    alice_cookie = auth_client.cookies.get("readable_session")

    _signup(auth_client, "bob01")
    assert _get(auth_client).json()["reaction"] is None  # 앨리스 것은 안 보임
    assert auth_client.delete(f"{URL}/{CAT}").status_code == 204  # 내 것만 지움 (없으니 그대로)
    _put(auth_client, reaction="negative")  # 밥은 밥의 줄을 따로 만듦

    assert _count(auth_db_factory) == 2
    auth_client.cookies.clear()
    auth_client.cookies.set("readable_session", alice_cookie)
    assert _get(auth_client).json() == {"isbn13": CAT, "reaction": "positive", "displayed_rank": 1}


# ---------- 동시에 두 번 ----------


def test_race_on_first_save_keeps_one_row(auth_client, auth_db_factory, monkeypatch):
    """거의 동시에 두 번 누름: 앞의 "없음" 확인을 통과해도 고유 키가 막고, 다시 저장해서 200 · 한 줄"""
    _signup(auth_client)
    _put(auth_client, reaction="positive")  # 다른 요청이 먼저 만든 줄
    original = auth_crud.get_feedback
    calls = []

    def first_call_misses(db, user_id, isbn13):
        calls.append(1)
        return None if len(calls) == 1 else original(db, user_id, isbn13)

    monkeypatch.setattr(auth_crud, "get_feedback", first_call_misses)
    r = _put(auth_client, reaction="neutral", displayed_rank=4)
    assert r.status_code == 200
    assert r.json() == {"isbn13": CAT, "reaction": "neutral", "displayed_rank": 4}
    [row] = _rows(auth_db_factory)
    assert row.reaction == "neutral"
    # 참고: 스레드로 진짜 동시에 보내는 테스트는 만들지 않음 — 테스트 DB(메모리 SQLite)는 연결 하나를
    #   같이 써서 스레드 여러 개가 동시에 쓸 수 없다. 대신 위처럼 "확인과 저장 사이에 다른 요청이 끼어든"
    #   순간을 그대로 만들어 시험하고, 고유 키 자체는 test_db_unique_key_blocks_second_row 가 본다


# ---------- 탈퇴 ----------


def test_withdraw_deletes_my_reactions_only(auth_client, auth_db_factory):
    _signup(auth_client, "keep01")
    _put(auth_client, reaction="positive")
    _signup(auth_client, "gone01")
    _put(auth_client, CAT, reaction="negative")
    _put(auth_client, SECOND, reaction="neutral")
    assert _count(auth_db_factory) == 3

    assert auth_client.post("/api/auth/withdraw", json={"password": PASSWORD}).status_code == 204

    rows = _rows(auth_db_factory)
    assert [r.reaction for r in rows] == ["positive"]  # 탈퇴한 회원의 반응 0줄, 다른 회원 것은 그대로
    with auth_db_factory() as db:
        assert db.get(Book, CAT) is not None  # 책은 지워지지 않음


# ---------- 요청 출처 검사 ----------


@pytest.mark.parametrize("method", ["put", "delete"])
def test_other_origin_403(auth_client, auth_db_factory, method):
    _signup(auth_client)
    _put(auth_client, reaction="positive")
    kwargs = {"json": {"reaction": "negative"}} if method == "put" else {}
    r = getattr(auth_client, method)(f"{URL}/{CAT}", headers=EVIL, **kwargs)
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    assert _rows(auth_db_factory)[0].reaction == "positive"  # 그대로


def test_allowed_origin_passes(auth_client):
    _signup(auth_client)
    ok = {"Origin": "http://localhost:5173"}
    assert _put(auth_client, reaction="positive", headers=ok).status_code == 200
    assert auth_client.delete(f"{URL}/{CAT}", headers=ok).status_code == 204


def test_get_is_not_origin_checked(auth_client):
    _signup(auth_client)
    assert auth_client.get(f"{URL}/{CAT}", headers=EVIL).status_code == 200


# ---------- 기존 기능 ----------


def test_existing_apis_unchanged_by_reactions(auth_client):
    """반응은 추천에 쓰지 않는다: 반응 전후로 추천 · 상세 응답이 같다 (search_id 는 매번 다른 값이라 빼고 비교)"""

    def snapshot():
        rec = auth_client.post("/api/recommend", json={"query": "모험"}).json()
        rec.pop("search_id", None)
        return rec, auth_client.get(f"/api/books/{CAT}").json()

    before = snapshot()
    _signup(auth_client)
    _put(auth_client, CAT, reaction="negative")
    _put(auth_client, SECOND, reaction="positive")
    assert snapshot() == before
