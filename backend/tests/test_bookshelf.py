"""로그인 L1 7단계: 내 책장 API (GET·POST /api/bookshelf, DELETE /api/bookshelf/{isbn13})"""
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import auth_crud, clock
from app.models import Book, BookshelfItem, User

URL = "/api/bookshelf"
CAT = "9790000000001"  # [샘플] 바다로 간 고양이
SECOND = "9790000000002"
POPULAR_ONLY = "9790000000099"  # 인기 목록에만 있고 books 표에는 없는 번호
LOGIN_REQUIRED = {"detail": "로그인이 필요해요"}
NOT_FOUND = {"detail": "책을 찾을 수 없습니다"}
INVALID = {"detail": "입력한 내용을 확인해 주세요"}
FULL = {"detail": "내 책장은 최대 200권까지 담을 수 있어요"}


@pytest.fixture
def fake_clock(monkeypatch):
    """지금 시각을 마음대로 움직이는 시계 (test_auth_login.py 와 같은 방식)"""
    state = {"now": clock.utc_now()}
    monkeypatch.setattr(clock, "utc_now", lambda: state["now"])

    def advance(**kwargs):
        state["now"] += timedelta(**kwargs)

    return advance


def _signup(client, login_id="reader01"):
    """가입하면 바로 로그인 상태가 된다"""
    client.cookies.clear()
    r = client.post("/api/auth/signup", json={"login_id": login_id, "password": "correct-horse", "nickname": "책벌레"})
    assert r.status_code == 201


def _add(client, isbn13=CAT):
    return client.post(URL, json={"isbn13": isbn13})


def _isbns(client) -> list[str]:
    r = client.get(URL)
    assert r.status_code == 200
    return [b["isbn13"] for b in r.json()["books"]]


def _rows(factory) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(BookshelfItem))


# ---------- 로그인 안 함 → 401 ----------


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("get", URL, None),
        ("post", URL, {"isbn13": CAT}),
        ("post", URL, {"isbn13": "abc"}),  # 형식이 틀려도 로그인 검사가 먼저
        ("delete", f"{URL}/{CAT}", None),
    ],
)
def test_without_login_401(auth_client, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    r = getattr(auth_client, method)(path, **kwargs)
    assert r.status_code == 401
    assert r.json() == LOGIN_REQUIRED


def test_expired_session_401(auth_client, fake_clock):
    _signup(auth_client)
    fake_clock(days=1)  # 가입 때 세션은 1일
    assert auth_client.get(URL).status_code == 401


def test_after_logout_401(auth_client):
    _signup(auth_client)
    auth_client.post("/api/auth/logout")
    assert auth_client.get(URL).status_code == 401


# ---------- 담기 ----------


def test_empty_bookshelf(auth_client):
    _signup(auth_client)
    r = auth_client.get(URL)
    assert r.status_code == 200
    assert r.json() == {"books": []}


def test_add_201_and_body(auth_client):
    _signup(auth_client)
    r = _add(auth_client)
    assert r.status_code == 201
    body = r.json()
    # L11.5 허락분(12/06, 표 B1): 끝에 cover_url 칸 추가 (5 → 6칸). [샘플] 책은 표지가 없어 null
    assert set(body) == {"isbn13", "title", "authors", "publisher", "added_at", "cover_url"}
    assert body["cover_url"] is None
    assert body["isbn13"] == CAT
    assert body["title"] == "[샘플] 바다로 간 고양이"
    assert body["authors"] == "샘플 작가1"
    assert body["publisher"] == "샘플출판사"
    assert body["added_at"].endswith("Z")  # UTC 표시


def test_list_shows_added_book_same_as_post_body(auth_client):
    _signup(auth_client)
    added = _add(auth_client).json()
    assert auth_client.get(URL).json() == {"books": [added]}


def test_add_twice_200_and_one_row(auth_client, auth_db_factory, fake_clock):
    _signup(auth_client)
    first = _add(auth_client)
    fake_clock(minutes=5)
    again = _add(auth_client)

    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json() == first.json()  # 담은 시각도 처음 그대로
    assert _rows(auth_db_factory) == 1


def test_list_is_newest_first(auth_client, fake_clock):
    _signup(auth_client)
    _add(auth_client, CAT)
    fake_clock(minutes=1)
    _add(auth_client, SECOND)
    fake_clock(minutes=1)
    _add(auth_client, CAT)  # 이미 있는 책을 다시 담아도 순서는 그대로
    assert _isbns(auth_client) == [SECOND, CAT]


@pytest.mark.parametrize(
    "isbn13",
    [
        "abc",
        "979000000000",  # 12자리
        "97900000000011",  # 14자리
        "979-0000000001",
        " 9790000000001",
        "١٢٣٤٥٦٧٨٩٠١٢٣",  # 아랍 숫자 13자리
        "９７９００００００００１",  # 전각 숫자 13자리
        "",
    ],
)
def test_bad_isbn_format_404(auth_client, auth_db_factory, isbn13):
    _signup(auth_client)
    r = _add(auth_client, isbn13)
    assert r.status_code == 404
    assert r.json() == NOT_FOUND  # 상세 API와 같은 문장
    assert _rows(auth_db_factory) == 0


def test_unknown_book_404(auth_client):
    _signup(auth_client)
    r = _add(auth_client, POPULAR_ONLY)
    assert r.status_code == 404
    assert r.json() == NOT_FOUND


@pytest.mark.parametrize("body", [{}, {"isbn13": 9790000000001}, {"isbn": CAT}])
def test_malformed_body_422(auth_client, body):
    _signup(auth_client)
    r = auth_client.post(URL, json=body)
    assert r.status_code == 422
    assert r.json() == INVALID


def test_add_race_counts_as_already_there(auth_client, auth_db_factory, monkeypatch):
    """거의 동시에 같은 책을 두 번 담음: 앞의 확인을 통과해도 DB 기본키가 막고 200"""
    _signup(auth_client)
    _add(auth_client)
    original = auth_crud.get_bookshelf_item
    calls = []

    def first_call_misses(db, user_id, isbn13):
        calls.append(1)
        return None if len(calls) == 1 else original(db, user_id, isbn13)

    monkeypatch.setattr(auth_crud, "get_bookshelf_item", first_call_misses)
    r = _add(auth_client)
    assert r.status_code == 200
    assert r.json()["isbn13"] == CAT
    assert _rows(auth_db_factory) == 1


# ---------- 200권 제한 ----------


def _fill_to_max(factory, login_id="reader01"):
    """테스트용 책 200권을 만들고 그 사용자의 책장에 바로 넣는다"""
    with factory() as db:
        user = db.scalar(select(User).where(User.login_id == login_id))
        for i in range(auth_crud.BOOKSHELF_MAX):
            isbn = f"9781{i:09d}"
            db.add(Book(isbn13=isbn, title=f"[테스트] 책 {i}"))
            db.add(BookshelfItem(user_id=user.id, isbn13=isbn, created_at=clock.utc_now()))
        db.commit()


def test_full_bookshelf_409(auth_client, auth_db_factory):
    _signup(auth_client)
    _fill_to_max(auth_db_factory)

    r = _add(auth_client, CAT)
    assert r.status_code == 409
    assert r.json() == FULL
    assert _rows(auth_db_factory) == 200


def test_full_bookshelf_existing_book_still_200(auth_client, auth_db_factory):
    _signup(auth_client)
    _fill_to_max(auth_db_factory)
    assert _add(auth_client, "9781000000000").status_code == 200


def test_full_bookshelf_after_removing_one_201(auth_client, auth_db_factory):
    _signup(auth_client)
    _fill_to_max(auth_db_factory)
    assert auth_client.delete(f"{URL}/9781000000000").status_code == 204
    assert _add(auth_client, CAT).status_code == 201


def test_limit_is_per_user(auth_client, auth_db_factory):
    _signup(auth_client, "full01")
    _fill_to_max(auth_db_factory, "full01")
    _signup(auth_client, "empty01")
    assert _add(auth_client, CAT).status_code == 201


# ---------- 빼기 ----------


def test_remove_204(auth_client):
    _signup(auth_client)
    _add(auth_client, CAT)
    _add(auth_client, SECOND)

    r = auth_client.delete(f"{URL}/{CAT}")
    assert r.status_code == 204
    assert r.content == b""
    assert _isbns(auth_client) == [SECOND]


@pytest.mark.parametrize("isbn13", [CAT, POPULAR_ONLY, "abc"])
def test_remove_missing_book_still_204(auth_client, isbn13):
    _signup(auth_client)
    assert auth_client.delete(f"{URL}/{isbn13}").status_code == 204


# ---------- 다른 사람의 책장 ----------


def test_bookshelves_are_separate(auth_client):
    _signup(auth_client, "alice01")
    _add(auth_client, CAT)
    alice_cookie = auth_client.cookies.get("readable_session")

    _signup(auth_client, "bob01")
    assert _isbns(auth_client) == []  # 다른 사람 것은 안 보임
    assert auth_client.delete(f"{URL}/{CAT}").status_code == 204  # 내 책장에서만 빠짐 (없으니 그대로)

    auth_client.cookies.clear()
    auth_client.cookies.set("readable_session", alice_cookie)
    assert _isbns(auth_client) == [CAT]


# ---------- 출처 검사 · 기존 기능 ----------


def test_allowed_origin_can_use_bookshelf(auth_client):
    _signup(auth_client)
    headers = {"Origin": "http://localhost:5173"}
    assert auth_client.post(URL, json={"isbn13": CAT}, headers=headers).status_code == 201
    assert auth_client.delete(f"{URL}/{CAT}", headers=headers).status_code == 204


def test_other_origin_cannot_change_bookshelf(auth_client, auth_db_factory):
    _signup(auth_client)
    _add(auth_client, CAT)
    evil = {"Origin": "https://evil.example.com"}
    assert auth_client.delete(f"{URL}/{CAT}", headers=evil).status_code == 403
    assert auth_client.post(URL, json={"isbn13": SECOND}, headers=evil).status_code == 403
    assert _isbns(auth_client) == [CAT]


def test_search_and_detail_unchanged_with_bookshelf(auth_client):
    before = (
        auth_client.post("/api/recommend", json={"query": "모험"}).json(),
        auth_client.get(f"/api/books/{CAT}").json(),
    )
    _signup(auth_client)
    _add(auth_client, CAT)
    after = (
        auth_client.post("/api/recommend", json={"query": "모험"}).json(),
        auth_client.get(f"/api/books/{CAT}").json(),
    )
    assert before == after


# ---------- L11.5: 표지 주소 cover_url (app/covers.py clean_cover_url 그대로) ----------

ALADIN = "https://image.aladin.co.kr/product/25495/5/cover/k612633028_1.jpg"
THIRD = "9790000000003"
OLD_KEYS = ["isbn13", "title", "authors", "publisher", "added_at"]


def _set_covers(factory, covers: dict[str, str | None]) -> None:
    """[샘플] 책의 DB 표지 원본을 점검용으로 바꿔 둠"""
    with factory() as db:
        for isbn13, raw in covers.items():
            db.get(Book, isbn13).cover_image_url = raw
        db.commit()


def test_cover_url_rules_in_list(auth_client, auth_db_factory):
    """https 그대로 · http → https · 허용 밖 호스트 → null · 표지 없음 → null"""
    _set_covers(auth_db_factory, {
        CAT: ALADIN,                                   # https 그대로
        SECOND: ALADIN.replace("https://", "http://"),  # http → https
        THIRD: "https://evil.example.com/a.jpg",       # 허용 밖 호스트 → null
    })  # 9790000000004 는 [샘플] 그대로 = 표지 없음 → null
    _signup(auth_client)
    for isbn13 in (CAT, SECOND, THIRD, "9790000000004"):
        assert _add(auth_client, isbn13).status_code == 201
    covers = {b["isbn13"]: b["cover_url"] for b in auth_client.get(URL).json()["books"]}
    assert covers == {CAT: ALADIN, SECOND: ALADIN, THIRD: None, "9790000000004": None}


def test_cover_url_is_last_key_in_get_and_post(auth_client, auth_db_factory):
    """기존 칸 · 순서는 그대로, cover_url 은 맨 끝 (GET 목록 · POST 담기 같은 모양)"""
    _set_covers(auth_db_factory, {CAT: ALADIN})
    _signup(auth_client)
    posted = _add(auth_client, CAT).json()
    listed = auth_client.get(URL).json()["books"][0]
    assert list(posted) == OLD_KEYS + ["cover_url"]
    assert list(listed) == OLD_KEYS + ["cover_url"]
    assert posted["cover_url"] == listed["cover_url"] == ALADIN


def test_cover_url_does_not_change_db(auth_client, auth_db_factory):
    """응답에서만 정리하고, DB 원본(http)은 그대로 둔다"""
    raw = ALADIN.replace("https://", "http://")
    _set_covers(auth_db_factory, {CAT: raw})
    _signup(auth_client)
    _add(auth_client, CAT)
    auth_client.get(URL)
    with auth_db_factory() as db:
        assert db.get(Book, CAT).cover_image_url == raw
