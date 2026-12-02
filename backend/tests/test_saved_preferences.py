"""L11.4 2단계: 저장한 취향 표(saved_preferences)와 API (GET · PUT · DELETE /api/saved-preferences)

작업지시서 2단계 목록:
  저장 · 덮어쓰기 · 조회 · 지우기 · 401 · 403(다른 출처) · 422(없는 ID · 4개 · 중복 · 0개)
  · 남의 것 못 봄 · 탈퇴하면 0줄 · 없는 ID 섞인 옛 저장값 불러오기
"""
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.exc import IntegrityError

from app import auth_crud
from app.models import SavedPreferences, User
from app.routers.saved_preferences import read_saved
from scripts.create_tables import create_missing_tables

URL = "/api/saved-preferences"
PASSWORD = "correct-horse"
LOGIN_REQUIRED = {"detail": "로그인이 필요해요"}
INVALID = {"detail": "입력한 내용을 확인해 주세요"}
FORBIDDEN = {"detail": "허용되지 않은 요청이에요"}
EVIL = {"Origin": "https://evil.example.com"}
NONE = {"preferences": None, "updated_at": None, "removed_count": 0}

# 장르는 순서 = 순위 (GB03 이 1순위). 스토리 · 소재에 "사랑·연애"(SB02 · MB01)를 함께 넣어 ID 로 구분되는지도 본다
TASTE = {"genres": ["GB03", "GB01"], "moods": ["SB02"], "topics": ["MB01", "MB12"]}
OTHER = {"genres": [], "moods": ["SB11"], "topics": []}


def _signup(client, login_id="reader01"):
    """가입하면 바로 로그인 상태가 된다"""
    client.cookies.clear()
    r = client.post("/api/auth/signup", json={"login_id": login_id, "password": PASSWORD, "nickname": "책벌레"})
    assert r.status_code == 201


def _put(client, body, headers=None):
    return client.put(URL, json=body, headers=headers)


def _rows(factory) -> list[SavedPreferences]:
    with factory() as db:
        return list(db.scalars(select(SavedPreferences).order_by(SavedPreferences.user_id)))


def _count(factory) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(SavedPreferences))


def _user_id(factory, login_id="reader01") -> int:
    with factory() as db:
        return db.scalar(select(User.id).where(User.login_id == login_id))


def _write_raw(factory, user_id, preferences_json, schema_version=1):
    """화면 · API 를 거치지 않고 DB 에 직접 넣기 (옛 저장값 · 깨진 값 흉내)"""
    with factory() as db:
        db.merge(SavedPreferences(user_id=user_id, preferences_json=preferences_json, schema_version=schema_version))
        db.commit()


# ---------- 표 모양 (결정기록 L11.4 ①) ----------


def test_table_columns_and_rules():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    columns = {c["name"]: c["nullable"] for c in insp.get_columns("saved_preferences")}
    # 검색 문장 · IP · 브라우저 정보 칸은 없음
    assert set(columns) == {"user_id", "preferences_json", "schema_version", "updated_at"}
    assert columns["preferences_json"] is False

    assert insp.get_pk_constraint("saved_preferences")["constrained_columns"] == ["user_id"]  # 회원 1명 = 1줄
    [fk] = insp.get_foreign_keys("saved_preferences")
    assert fk["referred_table"] == "users"
    assert fk["options"].get("ondelete") == "CASCADE"  # 탈퇴하면 같이 삭제


def test_db_allows_only_one_row_per_member(fk_db):
    user = User(login_id="reader01", password_hash="x", nickname="독자")
    fk_db.add(user)
    fk_db.commit()
    user_id = user.id
    fk_db.add(SavedPreferences(user_id=user_id, preferences_json="{}"))
    fk_db.commit()
    fk_db.expunge_all()  # 세션이 기억한 줄을 잊게 해서 DB 의 기본 키가 막는지 본다
    fk_db.add(SavedPreferences(user_id=user_id, preferences_json="{}"))
    with pytest.raises(IntegrityError):
        fk_db.commit()


def test_db_rejects_unknown_member(fk_db):
    fk_db.add(SavedPreferences(user_id=999, preferences_json="{}"))
    with pytest.raises(IntegrityError):
        fk_db.commit()


# ---------- 로그인 안 함 → 401 ----------


@pytest.mark.parametrize(
    "method, body",
    [
        ("get", None),
        ("put", TASTE),
        ("put", {"genres": ["XX99"]}),  # 값이 틀려도 로그인 검사가 먼저
        ("put", {}),  # 0개여도 로그인 검사가 먼저
        ("delete", None),
    ],
)
def test_without_login_401(auth_client, auth_db_factory, method, body):
    kwargs = {"json": body} if body is not None else {}
    r = getattr(auth_client, method)(URL, **kwargs)
    assert r.status_code == 401
    assert r.json() == LOGIN_REQUIRED
    assert _count(auth_db_factory) == 0  # 비회원은 저장하지 않음


# ---------- 저장 · 조회 · 덮어쓰기 ----------


def test_get_before_saving_is_null(auth_client):
    _signup(auth_client)
    r = auth_client.get(URL)
    assert r.status_code == 200
    assert r.json() == NONE


def test_put_saves_and_get_returns_it(auth_client, auth_db_factory):
    _signup(auth_client)
    r = _put(auth_client, TASTE)
    assert r.status_code == 200
    body = r.json()
    assert body["preferences"] == TASTE  # 장르 순서(순위) 그대로
    assert body["removed_count"] == 0
    assert body["updated_at"].endswith("Z")  # UTC
    assert auth_client.get(URL).json() == body

    [row] = _rows(auth_db_factory)
    assert row.user_id == _user_id(auth_db_factory)
    assert json.loads(row.preferences_json) == TASTE
    assert row.schema_version == 1


@pytest.mark.parametrize(
    "body, expected",
    [
        ({"genres": ["GB07"]}, {"genres": ["GB07"], "moods": [], "topics": []}),  # 안 보낸 묶음은 빈 목록
        ({"moods": ["SB01", "SB02", "SB03"]}, {"genres": [], "moods": ["SB01", "SB02", "SB03"], "topics": []}),  # 3개까지는 됨
        ({"genres": ["GB01", "GB02", "GB03"], "moods": ["SB01", "SB02", "SB03"], "topics": ["MB01", "MB02", "MB03"]}, None),  # 9개 (최대)
    ],
)
def test_put_accepts_valid_sets(auth_client, body, expected):
    _signup(auth_client)
    r = _put(auth_client, body)
    assert r.status_code == 200
    assert r.json()["preferences"] == (expected or body)


def test_put_overwrites_whole_set(auth_client, auth_db_factory):
    """다시 저장하면 통째로 바뀜 (합치지 않음), 줄은 하나"""
    _signup(auth_client)
    first = _put(auth_client, TASTE).json()
    r = _put(auth_client, OTHER)
    assert r.status_code == 200
    assert r.json()["preferences"] == OTHER
    assert r.json()["updated_at"] >= first["updated_at"]
    assert auth_client.get(URL).json()["preferences"] == OTHER
    assert _count(auth_db_factory) == 1


def test_same_put_twice_is_idempotent(auth_client, auth_db_factory):
    _signup(auth_client)
    a = _put(auth_client, TASTE)
    b = _put(auth_client, TASTE)
    assert a.status_code == b.status_code == 200
    assert a.json()["preferences"] == b.json()["preferences"]
    assert _count(auth_db_factory) == 1


# ---------- 지우기 ----------


def test_delete_removes(auth_client, auth_db_factory):
    _signup(auth_client)
    _put(auth_client, TASTE)
    r = auth_client.delete(URL)
    assert r.status_code == 204
    assert r.content == b""
    assert auth_client.get(URL).json() == NONE
    assert _count(auth_db_factory) == 0


def test_delete_when_nothing_saved_still_204(auth_client):
    _signup(auth_client)
    assert auth_client.delete(URL).status_code == 204


# ---------- 서버 검사 → 422 (작업지시서 1장: 지금 있는 ID 만 · 0~3 · 중복 없음 · 합계 1 이상) ----------
#   "점검을 점검하기" 대상: 서버 검사(없는 ID 거절)를 빼면 이 테스트들이 실패해야 함


@pytest.mark.parametrize(
    "body",
    [
        {"genres": ["GB99"]},  # 없는 ID
        {"genres": ["XX01"]},
        {"moods": ["MB01"]},  # 소재 ID 를 스토리 칸에 (다른 묶음의 ID)
        {"topics": ["SB02"]},  # 스토리 ID 를 소재 칸에
        {"genres": ["로맨스"]},  # 화면 글자
        {"genres": ["gb01"]},  # 소문자
        {"genres": ["GB01", "GB02", "GB03", "GB04"]},  # 4개
        {"moods": ["SB01", "SB02", "SB03", "SB04"]},
        {"topics": ["MB01", "MB02", "MB03", "MB04"]},
        {"genres": ["GB01", "GB01"]},  # 중복
        {"topics": ["MB05", "MB05"]},
        {},  # 0개
        {"genres": [], "moods": [], "topics": []},  # 0개
        {"genres": "GB01"},  # 목록이 아님
        {"genres": [1]},  # 글자가 아님
        {"genres": None},
        {"genres": ["GB01"], "user_id": 1},  # 회원 번호를 본문으로 보낼 수 없음
        {"genres": ["GB01"], "query": "검색 문장"},  # 검색 문장은 저장하지 않음 (모르는 칸)
        {"genres": ["GB01"], "regions": []},  # 옛 묶음 이름
        {"preferences": TASTE},  # 한 겹 더 감싼 모양
    ],
)
def test_bad_body_422(auth_client, auth_db_factory, body):
    _signup(auth_client)
    r = _put(auth_client, body)
    assert r.status_code == 422
    assert r.json() == INVALID  # 새 API 끼리 같은 모양 (보낸 값을 되돌려 보여 주지 않음)
    assert _count(auth_db_factory) == 0


def test_bad_body_keeps_previous_save(auth_client):
    """틀린 값으로 덮어쓰려 하면 422 이고, 전에 저장한 것은 그대로"""
    _signup(auth_client)
    _put(auth_client, TASTE)
    assert _put(auth_client, {"genres": ["GB99"]}).status_code == 422
    assert auth_client.get(URL).json()["preferences"] == TASTE


def test_body_not_object_422(auth_client):
    _signup(auth_client)
    r = auth_client.put(URL, content=b"GB01", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json() == INVALID


# ---------- 남의 것 ----------


def test_cannot_see_or_change_others(auth_client, auth_db_factory):
    _signup(auth_client, "alice01")
    _put(auth_client, TASTE)
    alice_cookie = auth_client.cookies.get("readable_session")

    _signup(auth_client, "bob01")
    assert auth_client.get(URL).json() == NONE  # 앨리스 것은 안 보임
    assert auth_client.delete(URL).status_code == 204  # 내 것만 지움 (없으니 그대로)
    _put(auth_client, OTHER)  # 밥은 밥의 줄
    assert _count(auth_db_factory) == 2

    auth_client.cookies.clear()
    auth_client.cookies.set("readable_session", alice_cookie)
    assert auth_client.get(URL).json()["preferences"] == TASTE


# ---------- 동시에 두 번 ----------


def test_race_on_first_save_keeps_one_row(auth_client, auth_db_factory, monkeypatch):
    """거의 동시에 두 번 처음 저장: "없음" 확인을 통과해도 기본 키가 막고, 다시 저장해서 200 · 한 줄"""
    _signup(auth_client)
    _put(auth_client, TASTE)  # 다른 요청이 먼저 만든 줄
    original = auth_crud.get_saved_preferences
    calls = []

    def first_call_misses(db, user_id):
        calls.append(1)
        return None if len(calls) == 1 else original(db, user_id)

    monkeypatch.setattr(auth_crud, "get_saved_preferences", first_call_misses)
    r = _put(auth_client, OTHER)
    assert r.status_code == 200
    assert r.json()["preferences"] == OTHER
    [row] = _rows(auth_db_factory)
    assert json.loads(row.preferences_json) == OTHER


# ---------- 탈퇴 ----------


def test_withdraw_deletes_my_saved_preferences_only(auth_client, auth_db_factory):
    _signup(auth_client, "keep01")
    _put(auth_client, OTHER)
    _signup(auth_client, "gone01")
    gone_id = _user_id(auth_db_factory, "gone01")
    _put(auth_client, TASTE)
    assert _count(auth_db_factory) == 2

    assert auth_client.post("/api/auth/withdraw", json={"password": PASSWORD}).status_code == 204

    rows = _rows(auth_db_factory)
    assert gone_id not in [r.user_id for r in rows]  # 탈퇴한 회원의 줄 0
    assert [json.loads(r.preferences_json) for r in rows] == [OTHER]  # 다른 회원 것은 그대로


# ---------- 지금은 없는 버튼 ID 가 섞인 옛 저장값 (결정기록 L11.4 ⑤) ----------


def test_old_save_with_unknown_ids_is_filtered(auth_client, auth_db_factory):
    """나중에 버튼이 바뀐 경우: 없는 ID 만 빼고 순서는 그대로, 뺀 개수를 알려 줌. DB 는 고치지 않음"""
    _signup(auth_client)
    user_id = _user_id(auth_db_factory)
    old = json.dumps({"genres": ["GB99", "GB03", "GB01"], "moods": ["SB02", "OLD1"], "topics": ["MB01"]})
    _write_raw(auth_db_factory, user_id, old)

    r = auth_client.get(URL)
    assert r.status_code == 200
    assert r.json()["preferences"] == {"genres": ["GB03", "GB01"], "moods": ["SB02"], "topics": ["MB01"]}
    assert r.json()["removed_count"] == 2
    assert _rows(auth_db_factory)[0].preferences_json == old  # 조회는 DB 를 바꾸지 않음


def test_old_save_with_only_unknown_ids_gives_empty_lists(auth_client, auth_db_factory):
    """남는 게 없으면 빈 목록 + 뺀 개수 → 화면이 "불러올 수 있는 취향이 없어요"를 보여 줌"""
    _signup(auth_client)
    _write_raw(auth_db_factory, _user_id(auth_db_factory), json.dumps({"genres": ["GB99"], "moods": [], "topics": ["MB99"]}))
    body = auth_client.get(URL).json()
    assert body["preferences"] == {"genres": [], "moods": [], "topics": []}
    assert body["removed_count"] == 2


def _row(preferences_json, schema_version=1):
    return SavedPreferences(
        user_id=1,
        preferences_json=preferences_json,
        schema_version=schema_version,
        updated_at=datetime(2026, 12, 3, 5, 0, tzinfo=timezone.utc),
    )


@pytest.mark.parametrize(
    "raw, expected, removed",
    [
        # 다른 묶음으로 옮겨 간 ID · 중복 · 글자가 아닌 값 · 묶음 최대 개수 넘음 → 모두 빼고 셈
        ('{"genres":["SB01","GB01"],"moods":[],"topics":[]}', {"genres": ["GB01"], "moods": [], "topics": []}, 1),
        ('{"genres":["GB01","GB01"],"moods":[],"topics":[]}', {"genres": ["GB01"], "moods": [], "topics": []}, 1),
        ('{"genres":[1,null,"GB02"],"moods":[],"topics":[]}', {"genres": ["GB02"], "moods": [], "topics": []}, 2),
        ('{"genres":["GB01","GB02","GB03","GB04"],"moods":[],"topics":[]}', {"genres": ["GB01", "GB02", "GB03"], "moods": [], "topics": []}, 1),
        # 칸이 없거나 목록이 아니면 빈 목록 (모르는 칸은 무시)
        ('{"genres":["GB05"]}', {"genres": ["GB05"], "moods": [], "topics": []}, 0),
        ('{"genres":"GB05","moods":["SB01"],"topics":[],"regions":["x"]}', {"genres": [], "moods": ["SB01"], "topics": []}, 0),
    ],
)
def test_read_saved_filters(raw, expected, removed):
    out = read_saved(_row(raw))
    assert out.preferences.model_dump() == expected
    assert out.removed_count == removed
    assert out.updated_at == datetime(2026, 12, 3, 5, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "raw, version",
    [
        ('{"genres":["GB01"],"moods":[],"topics":[]}', 2),  # 모르는 판
        ("{깨진 글자", 1),
        ('["GB01"]', 1),  # 모양이 다름
        ("null", 1),
    ],
)
def test_read_saved_unreadable_is_none(raw, version):
    """읽을 수 없는 저장값은 오류 대신 "저장한 것 없음" (다시 저장하면 덮어씀)"""
    out = read_saved(_row(raw, version))
    assert out.model_dump() == NONE


def test_unreadable_saved_value_via_api_is_null(auth_client, auth_db_factory):
    _signup(auth_client)
    _write_raw(auth_db_factory, _user_id(auth_db_factory), "{깨진 글자")
    r = auth_client.get(URL)
    assert r.status_code == 200
    assert r.json() == NONE
    assert _put(auth_client, TASTE).json()["preferences"] == TASTE  # 다시 저장하면 고쳐짐


# ---------- 요청 출처 검사 (보안 설정, 결정기록 L11.4 ②) ----------
#   "점검을 점검하기" 대상: origin_check.py 에서 이 주소를 빼면 이 테스트가 실패해야 함


@pytest.mark.parametrize("method", ["put", "delete"])
def test_other_origin_403(auth_client, auth_db_factory, method):
    _signup(auth_client)
    _put(auth_client, TASTE)
    kwargs = {"json": OTHER} if method == "put" else {}
    r = getattr(auth_client, method)(URL, headers=EVIL, **kwargs)
    assert r.status_code == 403
    assert r.json() == FORBIDDEN
    [row] = _rows(auth_db_factory)
    assert json.loads(row.preferences_json) == TASTE  # 그대로


def test_allowed_origin_passes(auth_client):
    _signup(auth_client)
    ok = {"Origin": "http://localhost:5173"}
    assert _put(auth_client, TASTE, headers=ok).status_code == 200
    assert auth_client.delete(URL, headers=ok).status_code == 204


def test_get_is_not_origin_checked(auth_client):
    _signup(auth_client)
    assert auth_client.get(URL, headers=EVIL).status_code == 200


# ---------- 기존 기능 ----------


def test_saved_preferences_do_not_change_recommend(auth_client):
    """저장한 취향은 추천에 쓰지 않는다 (자동 적용 X): 저장 전후로 추천 응답이 같다"""

    def snapshot():
        rec = auth_client.post("/api/recommend", json={"query": "모험"}).json()
        rec.pop("search_id", None)  # 매번 다른 값
        return rec

    before = snapshot()
    _signup(auth_client)
    _put(auth_client, TASTE)
    assert snapshot() == before
