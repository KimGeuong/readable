"""진짜 취향 AI 추천기 테스트 (RECOMMENDER=ai, L9.2 3단계)

진짜 AI · 인터넷에는 접속하지 않는다. test_ai_taste.py 의 **가짜 AI 서버**(fake_ai)를 쓰고,
가짜 실데이터 책은 test_realdata_recommend.py 의 Books 로 테스트 DB 에 만든다.
"""
import logging
import time
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.ai_recommender import AiRecommender, min_max, normalize_taste
from app.ai_taste import TasteApiError
from app.main import app
from app.recommender import RecommendContext
from app.taste_model import TasteOutputError
from tests.conftest import _client_with, _make_session_factory
from tests.test_ai_taste import FAKE_KEY, client_for, fake_ai  # noqa: F401 (fake_ai 는 픽스처)
from tests.test_realdata_recommend import FANTASY_SF, MYSTERY, ROMANCE, Books

SECRET_QUERY = "비밀검색문장"


@pytest.fixture
def factory():
    return _make_session_factory(with_sample=True)


@pytest.fixture
def db(factory):
    with factory() as session:
        yield session


def ai_results(scores: dict[str, float]) -> dict:
    return {"results": [{"isbn13": i, "taste_score": s} for i, s in scores.items()]}


def by_genre(fake_ai, answers: dict, delays: dict | None = None, statuses: dict | None = None):
    """가짜 AI 가 요청의 장르 칸(없으면 "")에 따라 다른 책 · 지연 · 상태로 답하게 한다"""
    def route(body):
        key = body["genres"][0] if body["genres"] else ""
        return ((statuses or {}).get(key, 200), ai_results(answers.get(key, {})), (delays or {}).get(key, 0.0))
    fake_ai.route = route


def recommender(fake_ai, total_timeout=2.0):
    return AiRecommender(client_for(fake_ai.url), 0.8, 0.2, total_timeout=total_timeout)


def run(db, rec, *, genres=(), moods=(), topics=(), query="", top_k=5):
    prefs = {"genres": list(genres), "moods": list(moods), "topics": list(topics)}
    return rec.recommend(db, query, None, None, top_k, context=RecommendContext(query=query, preferences=prefs))


def genre_count(db, recs, selected) -> Counter:
    """결과의 장르 버튼별 권수 (책마다 고른 장르 중 가장 높은 순위 하나)"""
    from app.models import Book
    from app.recommender import json_list
    counts = Counter()
    for r in recs:
        genres = json_list(db.get(Book, r.isbn13).major_genre_ids_json)
        counts[next(g for g in selected if g in genres)] += 1
    return counts


def many(b: Books, genre: str, n: int, base: float = 0.80) -> dict[str, float]:
    """한 장르 책 n권 + AI 취향 점수 (0.80 부터 0.01씩 내려감), 수요는 모두 0.5"""
    return {b.add([genre]): round(base - i * 0.01, 2) for i in range(n)}


# ---------- 장르 0 · 1 · 2 · 3개 ----------


def test_장르_0개면_한_번_취향_점수_순(db, fake_ai):
    b = Books(db)
    taste = many(b, ROMANCE, 3) | many(b, MYSTERY, 3, base=0.79)
    by_genre(fake_ai, {"": taste})
    recs = run(db, recommender(fake_ai))
    assert [r["body"]["genres"] for r in fake_ai.requests] == [[]]
    assert [r.isbn13 for r in recs] == sorted(taste, key=lambda i: -taste[i])[:5]  # 수요가 같으면 취향 순


@pytest.mark.parametrize("genres, expected", [
    ([FANTASY_SF], {FANTASY_SF: 5}),
    ([FANTASY_SF, ROMANCE], {FANTASY_SF: 3, ROMANCE: 2}),
    ([FANTASY_SF, ROMANCE, MYSTERY], {FANTASY_SF: 3, ROMANCE: 1, MYSTERY: 1}),
])
def test_장르마다_한_번씩_불러서_몫대로_채움(db, fake_ai, genres, expected):
    b = Books(db)
    answers = {g: many(b, g, 6, base=0.80 - i * 0.05) for i, g in enumerate(genres)}
    by_genre(fake_ai, answers)
    recs = run(db, recommender(fake_ai), genres=genres)
    # 병렬이라 도착 순서는 정해지지 않음 → 장르마다 정확히 한 번, 장르 칸에는 버튼 하나
    assert sorted(r["body"]["genres"] for r in fake_ai.requests) == sorted([g] for g in genres)
    assert genre_count(db, recs, genres) == Counter(expected)


def test_요청의_나머지_칸은_장르마다_같음(db, fake_ai):
    by_genre(fake_ai, {})
    run(db, recommender(fake_ai), genres=[FANTASY_SF, ROMANCE], moods=["SB07"], topics=["MB02"], query="비 오는 날")
    rest = [{k: v for k, v in r["body"].items() if k != "genres"} for r in fake_ai.requests]
    assert rest == [{"query": "비 오는 날", "moods": ["SB07"], "topics": ["MB02"],
                     "exclude_isbns": [], "top_k": 50}] * 2


# ---------- 병렬 · 실패 · 시간 ----------


def test_병렬_전체_시간이_가장_긴_한_번에_가까움(db, fake_ai):
    """장르 3개가 각각 0.4초 걸려도, 차례로 부르면 1.2초 · 동시에 부르면 약 0.4초"""
    genres = [FANTASY_SF, ROMANCE, MYSTERY]
    by_genre(fake_ai, {}, delays={g: 0.4 for g in genres})
    started = time.perf_counter()
    run(db, recommender(fake_ai), genres=genres)
    elapsed = time.perf_counter() - started
    assert 0.4 <= elapsed < 0.8


def test_한_호출만_실패해도_전체_실패_나머지를_기다리지_않음(db, fake_ai):
    b = Books(db)
    by_genre(fake_ai, {FANTASY_SF: many(b, FANTASY_SF, 5)}, delays={ROMANCE: 1.0}, statuses={MYSTERY: 401})
    started = time.perf_counter()
    with pytest.raises(TasteApiError, match="키 틀림"):
        run(db, recommender(fake_ai), genres=[FANTASY_SF, ROMANCE, MYSTERY])
    assert time.perf_counter() - started < 0.7  # 1초 걸리는 ROMANCE 를 기다리지 않음


def test_한_호출만_응답이_틀려도_전체_실패(db, fake_ai):
    b = Books(db)
    good = many(b, FANTASY_SF, 5)
    def route(body):
        if body["genres"] == [ROMANCE]:
            return 200, {"results": [{"isbn13": "123", "taste_score": 0.5}]}, 0.0
        return 200, ai_results(good), 0.0
    fake_ai.route = route
    with pytest.raises(TasteOutputError, match="isbn13"):  # 응답 검사 실패
        run(db, recommender(fake_ai), genres=[FANTASY_SF, ROMANCE])


def test_전체_시간_초과(db, fake_ai):
    by_genre(fake_ai, {}, delays={FANTASY_SF: 0.8})
    started = time.perf_counter()
    with pytest.raises(TasteApiError, match="전체 시간 초과"):
        run(db, recommender(fake_ai, total_timeout=0.3), genres=[FANTASY_SF])
    assert time.perf_counter() - started < 0.7  # 0.8초 응답을 끝까지 기다리지 않음


# ---------- 다른 장르 책 · 우리 규칙 ----------


def test_AI가_다른_장르_책을_보내면_장르_채우기에서_빠짐(db, fake_ai):
    """AI 는 genres 로 거르지 않음(작업지시서 0) → 고른 장르가 없는 책은 넣지 않음 (무관한 책으로 채우지 않음)"""
    b = Books(db)
    sf = many(b, FANTASY_SF, 2, base=0.70)
    other = many(b, ROMANCE, 3, base=0.90)  # 점수가 더 높은 다른 장르 책
    by_genre(fake_ai, {FANTASY_SF: sf | other})
    recs = run(db, recommender(fake_ai), genres=[FANTASY_SF])
    assert [r.isbn13 for r in recs] == list(sf)  # 2권뿐이어도 다른 장르로 채우지 않음


def test_장르를_안_고르면_어느_장르_책이든(db, fake_ai):
    b = Books(db)
    taste = many(b, FANTASY_SF, 2) | many(b, ROMANCE, 2, base=0.70)
    by_genre(fake_ai, {"": taste})
    assert {r.isbn13 for r in run(db, recommender(fake_ai))} == set(taste)


def test_인기_HIGH_미소장_수요없음_DB에_없는_책은_빠짐(db, fake_ai):
    b = Books(db)
    ok = b.add([FANTASY_SF])
    high = b.add([FANTASY_SF], source="HIGH")
    not_held = b.add([FANTASY_SF], held=False)
    no_demand = b.add([FANTASY_SF], demand=None)
    by_genre(fake_ai, {FANTASY_SF: {high: 0.9, not_held: 0.9, no_demand: 0.9, "9791199999999": 0.9, ok: 0.5}})
    assert [r.isbn13 for r in run(db, recommender(fake_ai), genres=[FANTASY_SF])] == [ok]


def test_빈_결과면_빈_추천(db, fake_ai):
    by_genre(fake_ai, {})
    assert run(db, recommender(fake_ai), genres=[FANTASY_SF, ROMANCE]) == []


# ---------- 점수 섞기 (결정기록 L9.2 ①) ----------


def test_min_max_후보_안에서_0에서_1로():
    assert min_max({"a": 0.70, "b": 0.80, "c": 0.75}) == pytest.approx({"a": 0.0, "b": 1.0, "c": 0.5})
    assert min_max({"a": 0.0, "b": 1.5, "c": 0.3}) == pytest.approx({"a": 0.0, "b": 1.0, "c": 0.2})
    assert min_max({"a": 0.7, "b": 0.7}) == {"a": 0.0, "b": 0.0}  # 모두 같으면 0
    assert min_max({}) == {}


def test_점수_섞기는_맞춘_뒤_80대20_취향이_순위를_정함(db, fake_ai):
    """그냥 섞으면 B(수요 1.5) > C > A 가 되지만, 맞춘 뒤 섞으면 A > C > B (취향 순)

    A: 취향 0.80 · 수요 0   → 0.8×1   + 0.2×0   = 0.80   (그냥 섞기 0.64)
    C: 취향 0.75 · 수요 0.3 → 0.8×0.5 + 0.2×0.2 = 0.44   (그냥 섞기 0.66)
    B: 취향 0.70 · 수요 1.5 → 0.8×0   + 0.2×1   = 0.20   (그냥 섞기 0.86)
    """
    b = Books(db)
    a, bb, c = b.add([FANTASY_SF], demand=0.0), b.add([FANTASY_SF], demand=1.5), b.add([FANTASY_SF], demand=0.3)
    by_genre(fake_ai, {FANTASY_SF: {a: 0.80, bb: 0.70, c: 0.75}})
    recs = run(db, recommender(fake_ai), genres=[FANTASY_SF])
    assert [(r.isbn13, r.score) for r in recs] == [(a, 0.8), (c, 0.44), (bb, 0.2)]


def test_점수_섞기_수요는_동점_근처를_가름(db, fake_ai):
    b = Books(db)
    low, high = b.add([FANTASY_SF], demand=0.0), b.add([FANTASY_SF], demand=1.0)
    top = b.add([FANTASY_SF], demand=0.0)
    by_genre(fake_ai, {FANTASY_SF: {top: 0.80, low: 0.751, high: 0.749}})
    assert [r.isbn13 for r in run(db, recommender(fake_ai), genres=[FANTASY_SF])] == [top, high, low]


def test_점수는_0에서_1_소수_넷째_자리(db, fake_ai):
    b = Books(db)
    taste = {b.add([FANTASY_SF], demand=d): s for d, s in [(0.0, 0.71), (0.37, 0.733), (1.53, 0.79), (0.9, 0.7)]}
    by_genre(fake_ai, {FANTASY_SF: taste})
    scores = [r.score for r in run(db, recommender(fake_ai), genres=[FANTASY_SF])]
    assert all(0 <= s <= 1 and s == round(s, 4) for s in scores)
    assert max(scores) <= 1.0


def test_normalize_taste는_응답_하나_안에서_0에서_1로_원본은_그대로():
    from app.taste_model import TasteCandidate, TasteResponse
    original = TasteResponse("success", "ai", "ai", 3, [
        TasteCandidate("9791100000001", 0.80, 1), TasteCandidate("9791100000002", 0.75, 2),
        TasteCandidate("9791100000003", 0.70, 3)])
    scaled = normalize_taste(original)
    assert [c.preference_score for c in scaled.candidates] == pytest.approx([1.0, 0.5, 0.0])
    assert [c.preference_score for c in original.candidates] == [0.80, 0.75, 0.70]  # 원본은 바꾸지 않음
    assert [(c.isbn13, c.rank) for c in scaled.candidates] == [(c.isbn13, c.rank) for c in original.candidates]


def test_취향_점수는_장르_요청마다_따로_맞춘_뒤_합침(db, fake_ai):
    """AI 문서: 다른 요청의 점수는 직접 비교하지 말 것 (결정기록 L9.2 ⑨)

    판타지 요청: f1 0.95 · f2 0.90 / 로맨스 요청: r1 0.75 · r2 0.70 (수요는 모두 같음)
    - 요청마다 맞추면: 각 요청의 1등이 1, 꼴찌가 0 → f1 = r1 = 0.8, f2 = r2 = 0
    - 합친 뒤 맞추면(틀림): f1 0.8 · f2 0.6 · r1 0.2 · r2 0 → 판타지 요청 점수가 높다는 이유만으로 로맨스가 밀림
    """
    b = Books(db)
    f1, f2 = b.add([FANTASY_SF]), b.add([FANTASY_SF])
    r1, r2 = b.add([ROMANCE]), b.add([ROMANCE])
    by_genre(fake_ai, {FANTASY_SF: {f1: 0.95, f2: 0.90}, ROMANCE: {r1: 0.75, r2: 0.70}})
    recs = run(db, recommender(fake_ai), genres=[FANTASY_SF, ROMANCE])
    assert {r.isbn13: r.score for r in recs} == {f1: 0.8, r1: 0.8, f2: 0.0, r2: 0.0}


def test_취향_점수는_우리_규칙으로_거르기_전_응답_전체_안에서_맞춤(db, fake_ai):
    """AI 가 그 요청에서 매긴 순위를 그대로 0~1로 옮긴다 (거른 뒤 남은 책끼리 다시 늘리지 않음)

    응답: HIGH 책 0.99(우리 규칙으로 빠짐) · a 0.80 · c 0.70 → a = (0.80-0.70)/(0.99-0.70) ≈ 0.3448, c = 0
    """
    b = Books(db)
    high = b.add([FANTASY_SF], source="HIGH")
    a, c = b.add([FANTASY_SF]), b.add([FANTASY_SF])
    by_genre(fake_ai, {FANTASY_SF: {high: 0.99, a: 0.80, c: 0.70}})
    recs = run(db, recommender(fake_ai), genres=[FANTASY_SF])
    assert [(r.isbn13, r.score) for r in recs] == [(a, round(0.8 * 0.10 / 0.29, 4)), (c, 0.0)]


def test_후보가_한_권이면_점수_0(db, fake_ai):
    b = Books(db)
    only = b.add([FANTASY_SF])
    by_genre(fake_ai, {FANTASY_SF: {only: 0.75}})
    assert [(r.isbn13, r.score) for r in run(db, recommender(fake_ai), genres=[FANTASY_SF])] == [(only, 0.0)]


# ---------- 추천 이유 ----------


R09 = "입력하신 내용과 책 소개가 관련 있는 작품으로 찾았어요."
GENRE_R01 = {"찾으시는 장르에 맞춰 판타지·SF 분류의 작품을 골랐어요.", "관심 있는 장르에서 판타지·SF 분류의 작품을 추천해요."}


def test_이유는_추천기가_주지_않고_R09_를_쓸_수_있다고만_표시(db, fake_ai):
    """L9.2 "모든 책 R09" → L9.3: 실데이터 책 이유는 router 가 PM 문장 틀로 만든다. ai 는 의미 검색이라 R09 가능"""
    b = Books(db)
    by_genre(fake_ai, {FANTASY_SF: many(b, FANTASY_SF, 3)})
    rec = recommender(fake_ai)
    recs = run(db, rec, genres=[FANTASY_SF])
    assert recs and all(r.reason is None for r in recs)
    assert rec.semantic_reason is True


# ---------- 로그 ----------


def test_로그에는_문장_키_응답_없음(db, fake_ai, caplog):
    b = Books(db)
    taste = many(b, FANTASY_SF, 3)
    by_genre(fake_ai, {FANTASY_SF: taste})
    with caplog.at_level(logging.DEBUG):
        run(db, recommender(fake_ai), genres=[FANTASY_SF], query=SECRET_QUERY)
    assert "ai 추천: 취향 AI 호출 1번" in caplog.text and "ai 추천: 모델 ai" in caplog.text
    for secret in [SECRET_QUERY, FAKE_KEY, *taste]:
        assert secret not in caplog.text


# ---------- 서버 시작 · API (RECOMMENDER=ai) ----------


def set_ai_env(monkeypatch, url):
    monkeypatch.setenv("RECOMMENDER", "ai")
    monkeypatch.setenv("IREAD_TASTE_API_URL", url)
    monkeypatch.setenv("IREAD_API_KEY", FAKE_KEY)


@pytest.mark.parametrize("missing", ["IREAD_TASTE_API_URL", "IREAD_API_KEY"])
def test_RECOMMENDER_ai인데_설정이_빠지면_서버가_안_켜짐(monkeypatch, missing):
    set_ai_env(monkeypatch, "http://127.0.0.1:8100")
    monkeypatch.delenv(missing)
    with pytest.raises(ValueError, match=missing), TestClient(app):
        pass


def test_RECOMMENDER_ai_대소문자_공백도_됨(monkeypatch, fake_ai):
    set_ai_env(monkeypatch, fake_ai.url)
    monkeypatch.setenv("RECOMMENDER", " AI ")
    with TestClient(app):
        assert isinstance(app.state.recommender, AiRecommender)


@pytest.fixture
def ai_client(factory, fake_ai, monkeypatch):
    set_ai_env(monkeypatch, fake_ai.url)
    yield from _client_with(factory)


def test_API_ai_추천_응답_형식_그대로(factory, fake_ai, ai_client):
    with factory() as session:
        b = Books(session)
        taste = many(b, FANTASY_SF, 6)
    by_genre(fake_ai, {FANTASY_SF: taste})
    r = ai_client.post("/api/recommend", json={"preferences": {"genres": [FANTASY_SF]}})
    assert r.status_code == 200
    books = r.json()["books"]
    assert len(books) == 5
    assert all(list(book) == ["isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"]
               for book in books)  # L9.3: reason_detail 맨 끝에 추가만
    # L9.3: 장르를 골랐으므로 장르 문장 (G 태그가 없는 책이라 "버튼 글자 분류의 작품을"), R09 가 아님
    assert all(book["reason"] in GENRE_R01 and book["reason_detail"] == book["reason"] for book in books)
    assert [book["isbn13"] for book in books] == list(taste)[:5]


def test_API_ai_문장만이면_R09_문장_장르를_고르면_장르_문장(factory, fake_ai, ai_client):
    """L9.3 결정기록 ④ · ⑤: ai + 입력 문장 + 다른 근거 없음 → R09. 근거가 있으면 근거 문장이 먼저"""
    with factory() as session:
        b = Books(session)
        taste = many(b, FANTASY_SF, 3)
    by_genre(fake_ai, {"": taste, FANTASY_SF: taste})
    plain = ai_client.post("/api/recommend", json={"query": "우주 모험"}).json()["books"]
    assert plain and all(book["reason"] == book["reason_detail"] == R09 for book in plain)
    both = ai_client.post("/api/recommend", json={"query": "우주 모험", "preferences": {"genres": [FANTASY_SF]}}).json()["books"]
    assert both and all(book["reason"] in GENRE_R01 for book in both)


def test_API_ai_문장_없이_고른_버튼에_근거가_없으면_R09_도_아닌_숨김(factory, fake_ai, ai_client):
    """입력 문장이 없으면 의미 검색 근거가 없음 → R09 를 쓰지 않고 이유를 숨김 (빈 글자)"""
    with factory() as session:
        b = Books(session)
        taste = many(b, FANTASY_SF, 3)
    by_genre(fake_ai, {"": taste})
    books = ai_client.post("/api/recommend", json={"preferences": {"moods": ["SB05"]}}).json()["books"]
    assert books and all(book["reason"] == "" and book["reason_detail"] == "" for book in books)


def test_API_ai_moods_topics는_앞_3개만_보냄(fake_ai, ai_client):
    by_genre(fake_ai, {})
    ai_client.post("/api/recommend", json={
        "query": "재미있는 책",
        "answers": [{"question_id": "theme", "choices": ["MB09", "MB10"]}],
        "preferences": {"topics": ["MB02", "MB03"]},
    })
    assert fake_ai.requests[0]["body"]["topics"] == ["MB02", "MB03", "MB09"]


@pytest.mark.parametrize("status", [401, 422, 503])
def test_API_AI가_오류면_503_내용은_숨김(fake_ai, ai_client, status):
    by_genre(fake_ai, {}, statuses={FANTASY_SF: status})
    r = ai_client.post("/api/recommend", json={"preferences": {"genres": [ROMANCE, FANTASY_SF]}})
    assert r.status_code == 503
    assert r.json() == {"detail": "추천을 잠시 사용할 수 없어요. 잠시 후 다시 시도해 주세요."}
