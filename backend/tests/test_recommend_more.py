"""같은 취향으로 다른 책 보기 (L11.1 2단계) 테스트

- 기억 저장소(SearchStore)만 따로: 횟수 · 부족 · 종료 · 시간 지남 · 개수 한도 · 동시에 두 번
- API(mock 추천기, [샘플] 3권): 응답 칸 · 이유 · 404 · 422 · 로그
- API(ai 추천기 + 가짜 AI): 다시 볼 때 AI 호출 0번 · 중복 0 · 장르 배분 · 이유 · 해시태그 그대로
진짜 AI · 인터넷에는 접속하지 않는다.
"""
import logging
import threading
from collections import Counter

import pytest

from app.genre_fill import pick_candidates
from app.reasons import Selection
from app.recommender import CandidatePool
from app.search_store import MAX_ROUNDS, TTL_SECONDS, ReasonInputs, SearchStore
from tests.conftest import _client_with, _make_session_factory
from tests.test_ai_recommender import GENRE_R01, by_genre, many, set_ai_env
from tests.test_ai_taste import fake_ai  # noqa: F401 (픽스처)
from tests.test_realdata_recommend import FANTASY_SF, ROMANCE, Books

URL = "/api/recommend"
MORE_URL = "/api/recommend/more"
BOOK_KEYS = ["isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"]
EXPIRED = {"detail": "처음부터 다시 검색해 주세요."}
INPUTS = ReasonInputs(selection=Selection(), semantic=False, taste=False, sample_reason="[샘플] 기본 문장")


def pool_of(n: int, *, genres_of=None, selected=(), sample=False) -> CandidatePool:
    """후보 n권 (점수 0.99 부터 0.01씩 내려감 → 순서가 분명함)"""
    scored = tuple((f"99{i:011d}", round(0.99 - i * 0.01, 2)) for i in range(n))
    return CandidatePool(scored=scored, genres_of=genres_of or {}, selected=tuple(selected),
                         sample_isbns=frozenset(i for i, _ in scored) if sample else frozenset())


def first_shown(pool: CandidatePool, top_k: int = 5) -> list[str]:
    """첫 추천에서 보여 준 책 = 같은 함수로 고른 앞 top_k 권"""
    return [i for i, _ in pool.pick(set(), top_k)]


class Clock:
    """테스트용 시계 (초). 바꿔 끼워서 시간을 흘려 본다"""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


# ---------- 기억 저장소: 횟수 · 부족 · 종료 ----------


def test_후보_12권이면_5_5_2_그리고_종료():
    store, pool = SearchStore(), pool_of(12)
    shown = first_shown(pool)
    search_id, rounds_left = store.start(pool, shown, 5, None, INPUTS)
    assert search_id and rounds_left == MAX_ROUNDS == 3

    second = store.take_next(search_id)
    third = store.take_next(search_id)
    assert [len(second.picked), len(third.picked)] == [5, 2]
    assert [second.rounds_left, third.rounds_left] == [2, 0]  # 더 고를 책이 없으면 바로 0
    assert store.take_next(search_id) is None  # 끝나면 지움 → 기억 없음
    all_isbns = shown + [i for i, _ in second.picked + third.picked]
    assert len(all_isbns) == len(set(all_isbns)) == 12  # 4번 합쳐 중복 0, 빠진 책 0


def test_세_번_다_쓰면_네_번째는_거절():
    store, pool = SearchStore(), pool_of(40)
    shown = first_shown(pool)
    search_id, _ = store.start(pool, shown, 5, None, INPUTS)
    rounds = [store.take_next(search_id) for _ in range(3)]
    assert [r.rounds_left for r in rounds] == [2, 1, 0]
    assert all(len(r.picked) == 5 for r in rounds)
    assert store.take_next(search_id) is None  # 후보가 남아 있어도 4번째는 없음
    all_isbns = shown + [i for r in rounds for i, _ in r.picked]
    assert len(all_isbns) == len(set(all_isbns)) == 20


def test_다시_고를_때도_점수_순():
    store, pool = SearchStore(), pool_of(12)
    search_id, _ = store.start(pool, first_shown(pool), 5, None, INPUTS)
    assert store.take_next(search_id).picked == list(pool.scored[5:10])


def test_더_고를_책이_없으면_기억하지_않음():
    store, pool = SearchStore(), pool_of(3)
    assert store.start(pool, first_shown(pool), 5, None, INPUTS) == (None, 0)
    assert len(store) == 0


def test_보여_준_책은_서버가_정한_목록_그대로_뺌():
    """첫 추천에서 보여 준 책을 빼고 고른다 (화면이 보낸 목록이 아니라 서버가 넘긴 목록)"""
    store, pool = SearchStore(), pool_of(8)
    shown = [pool.scored[0][0], pool.scored[7][0]]  # 일부러 1등 · 꼴등만 보여 준 것으로
    search_id, _ = store.start(pool, shown, 5, None, INPUTS)
    assert [i for i, _ in store.take_next(search_id).picked] == [i for i, _ in pool.scored[1:6]]


def test_장르_배분_규칙도_첫_추천과_같은_함수():
    """고른 장르 2개(3 · 2 몫): 다시 고를 때도 pick_candidates 그대로 → 매번 3 · 2"""
    genres_of = {f"99{i:011d}": ((FANTASY_SF,) if i % 2 == 0 else (ROMANCE,)) for i in range(30)}
    store = SearchStore()
    pool = pool_of(30, genres_of=genres_of, selected=(FANTASY_SF, ROMANCE))
    shown = first_shown(pool)
    search_id, _ = store.start(pool, shown, 5, None, INPUTS)
    seen = set(shown)
    for _ in range(3):
        rest = [c for c in pool.scored if c[0] not in seen]
        expected = pick_candidates(rest, genres_of, [FANTASY_SF, ROMANCE], 5)
        picked = store.take_next(search_id).picked
        assert picked == expected
        assert Counter(genres_of[i][0] for i, _ in picked) == {FANTASY_SF: 3, ROMANCE: 2}
        seen |= {i for i, _ in picked}


# ---------- 기억 저장소: 시간 · 개수 · 모양 · 동시 ----------


def test_30분이_지나면_기억_없음():
    clock = Clock()
    store, pool = SearchStore(clock=clock), pool_of(30)
    old_id, _ = store.start(pool, first_shown(pool), 5, None, INPUTS)
    fresh_id, _ = store.start(pool, first_shown(pool), 5, None, INPUTS)
    clock.now += TTL_SECONDS - 1
    assert store.take_next(old_id) is not None  # 30분 전에는 됨
    clock.now += 1
    assert store.take_next(fresh_id) is None  # 딱 30분이면 지남 (만든 때부터)
    assert len(store) == 0


def test_최대_개수를_넘으면_오래된_것부터_버림():
    store, pool = SearchStore(max_entries=2), pool_of(30)
    ids = [store.start(pool, first_shown(pool), 5, None, INPUTS)[0] for _ in range(3)]
    assert len(store) == 2
    assert store.take_next(ids[0]) is None  # 가장 오래된 것
    assert store.take_next(ids[1]) is not None and store.take_next(ids[2]) is not None


def test_search_id는_맞힐_수_없는_43글자_무작위():
    store, pool = SearchStore(), pool_of(30)
    ids = {store.start(pool, first_shown(pool), 5, None, INPUTS)[0] for _ in range(50)}
    assert len(ids) == 50
    assert all(len(i) == 43 and set(i) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
               for i in ids)


def test_샘플_책이_없으면_검색_문장이_든_기본_이유를_기억하지_않음():
    store = SearchStore()
    real_id, _ = store.start(pool_of(30), first_shown(pool_of(30)), 5, None, INPUTS)
    sample_id, _ = store.start(pool_of(30, sample=True), first_shown(pool_of(30)), 5, None, INPUTS)
    assert store.take_next(real_id).reason_inputs.sample_reason == ""
    assert store.take_next(sample_id).reason_inputs.sample_reason == "[샘플] 기본 문장"


def test_같은_search_id를_동시에_여러_번_눌러도_중복_횟수_꼬임_없음():
    store, pool = SearchStore(), pool_of(100)
    shown = first_shown(pool)
    search_id, _ = store.start(pool, shown, 5, None, INPUTS)
    results, start = [], threading.Barrier(20)

    def press():
        start.wait()  # 20개가 한꺼번에 출발
        results.append(store.take_next(search_id))

    threads = [threading.Thread(target=press) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    done = [r for r in results if r is not None]
    assert len(done) == 3  # 3번만 성공, 나머지 17번은 기억 없음
    assert sorted(r.rounds_left for r in done) == [0, 1, 2]
    all_isbns = shown + [i for r in done for i, _ in r.picked]
    assert len(all_isbns) == len(set(all_isbns)) == 20


# ---------- API (기본 mock 추천기, [샘플] 3권) ----------


def test_API_첫_추천_응답_끝에_칸_2개(client):
    r = client.post(URL, json={"query": "모험"})
    assert list(r.json()) == ["books", "search_id", "rounds_left"]  # 기존 칸 books 뒤에 추가만
    assert r.json()["search_id"] is None and r.json()["rounds_left"] == 0  # 3권 다 보여 줌 → 기억 안 함


def test_API_샘플_3권을_한_권씩(client):
    first = client.post(URL, json={"query": "모험", "top_k": 1}).json()
    assert first["rounds_left"] == 3 and len(first["search_id"]) == 43
    second = client.post(MORE_URL, json={"search_id": first["search_id"]}).json()
    third = client.post(MORE_URL, json={"search_id": second["search_id"]}).json()
    assert [second["rounds_left"], third["rounds_left"]] == [2, 0]
    assert second["search_id"] == first["search_id"] and third["search_id"] is None  # 끝나면 null
    isbns = [b["isbn13"] for r in (first, second, third) for b in r["books"]]
    all_three = client.post(URL, json={"query": "모험"}).json()["books"]
    assert isbns == [b["isbn13"] for b in all_three]  # 한 번에 3권 받은 것과 같은 순서 · 중복 0
    # 이유 · 칸 · 순서도 첫 추천과 같음 ([샘플] 기본 문장 = 원문 query)
    assert [b for r in (first, second, third) for b in r["books"]] == all_three
    assert all(list(b) == BOOK_KEYS for r in (second, third) for b in r["books"])
    # 다 쓴 뒤 다시 누르면 기억 없음
    again = client.post(MORE_URL, json={"search_id": first["search_id"]})
    assert again.status_code == 404 and again.json() == EXPIRED


def test_API_도서관_필터도_그대로(client):
    first = client.post(URL, json={"query": "x", "lib_codes": ["SAMPLE002"], "top_k": 1}).json()
    more = client.post(MORE_URL, json={"search_id": first["search_id"]}).json()
    assert [h["lib_code"] for b in more["books"] for h in b["holdings"]] == ["SAMPLE002"]


def test_API_모르는_search_id는_404_같은_문장(client):
    r = client.post(MORE_URL, json={"search_id": "A" * 43})
    assert r.status_code == 404 and r.json() == EXPIRED


@pytest.mark.parametrize("body", [
    {},
    {"search_id": ""},
    {"search_id": "A" * 42},
    {"search_id": "A" * 44},
    {"search_id": "A" * 42 + "!"},
    {"search_id": 123},
    {"search_id": "A" * 43, "shown": ["9790000000001"]},  # 화면이 보낸 목록은 받지 않음
])
def test_API_모양이_다르면_422(client, body):
    assert client.post(MORE_URL, json=body).status_code == 422


def test_API_서버를_다시_켜면_기억_없음():
    factory = _make_session_factory(with_sample=True)
    gen = _client_with(factory)
    c = next(gen)
    search_id = c.post(URL, json={"query": "모험", "top_k": 1}).json()["search_id"]
    next(gen, None)  # 서버 끄기
    gen = _client_with(factory)
    c = next(gen)
    try:
        r = c.post(MORE_URL, json={"search_id": search_id})
        assert r.status_code == 404 and r.json() == EXPIRED  # 오류 화면이 아니라 안내용 404
    finally:
        next(gen, None)


def test_API_로그에_search_id와_검색_문장이_없음(client, caplog):
    caplog.set_level(logging.DEBUG)
    first = client.post(URL, json={"query": "비밀검색문장", "top_k": 1}).json()
    client.post(MORE_URL, json={"search_id": first["search_id"]})
    assert "같은 취향 다시 보기" in caplog.text  # 로그는 남지만
    assert first["search_id"] not in caplog.text and "비밀검색문장" not in caplog.text  # 값은 없음


# ---------- API (ai 추천기 + 가짜 AI) ----------


@pytest.fixture
def factory():
    return _make_session_factory(with_sample=True)


@pytest.fixture
def ai_client(factory, fake_ai, monkeypatch):  # noqa: F811
    set_ai_env(monkeypatch, fake_ai.url)
    yield from _client_with(factory)


def test_API_ai_다시_볼_때_AI_호출_0번_5_5_2_종료(factory, fake_ai, ai_client):  # noqa: F811
    with factory() as session:
        taste = many(Books(session), FANTASY_SF, 12)
    by_genre(fake_ai, {FANTASY_SF: taste})
    body = {"preferences": {"genres": [FANTASY_SF]}}
    first = ai_client.post(URL, json=body).json()
    calls = len(fake_ai.requests)
    assert calls == 1 and first["rounds_left"] == 3

    second = ai_client.post(MORE_URL, json={"search_id": first["search_id"]}).json()
    third = ai_client.post(MORE_URL, json={"search_id": first["search_id"]}).json()
    assert len(fake_ai.requests) == calls  # 재검색 때 AI 호출 0번
    assert [len(r["books"]) for r in (first, second, third)] == [5, 5, 2]
    assert [second["rounds_left"], third["rounds_left"]] == [2, 0]
    isbns = [b["isbn13"] for r in (first, second, third) for b in r["books"]]
    assert isbns == list(taste)  # 취향 점수 순 그대로 · 중복 0 · 빠진 책 0
    assert all(b["reason"] in GENRE_R01 for r in (second, third) for b in r["books"])  # 장르 문장 그대로
    assert ai_client.post(MORE_URL, json={"search_id": first["search_id"]}).status_code == 404
    assert len(fake_ai.requests) == calls


def test_API_ai_네_번_합쳐_중복_0_장르_배분_이유_해시태그_그대로(factory, fake_ai, ai_client):  # noqa: F811
    with factory() as session:
        b = Books(session)
        answers = {FANTASY_SF: many(b, FANTASY_SF, 15), ROMANCE: many(b, ROMANCE, 15, base=0.75)}
    by_genre(fake_ai, answers)
    body = {"preferences": {"genres": [FANTASY_SF, ROMANCE]}}
    first = ai_client.post(URL, json=body).json()
    calls = len(fake_ai.requests)
    rounds = [first] + [ai_client.post(MORE_URL, json={"search_id": first["search_id"]}).json() for _ in range(3)]
    assert len(fake_ai.requests) == calls
    assert [r["rounds_left"] for r in rounds] == [3, 2, 1, 0]
    assert rounds[-1]["search_id"] is None
    books = [book for r in rounds for book in r["books"]]
    assert len(books) == len({book["isbn13"] for book in books}) == 20
    for r in rounds:  # 매번 1순위 3 · 2순위 2 (split)
        genres = Counter(FANTASY_SF if book["isbn13"] in answers[FANTASY_SF] else ROMANCE for book in r["books"])
        assert genres == {FANTASY_SF: 3, ROMANCE: 2}
    # 한 번에 50권 받은 첫 추천과 책마다 칸이 모두 같음 (점수 · 이유 · 해시태그 · 표지 · 소장)
    whole = {book["isbn13"]: book for book in ai_client.post(URL, json={**body, "top_k": 50}).json()["books"]}
    assert all(book == whole[book["isbn13"]] for book in books)
    # 4번째 다시 보기는 거절
    assert ai_client.post(MORE_URL, json={"search_id": first["search_id"]}).status_code == 404
