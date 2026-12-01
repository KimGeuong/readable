"""실데이터 추천 연결 (LOW ∩ 소장 ∩ 수요, genre_fill, 점수 순) — L6 5단계 → L8 4단계 (장르 버튼 · 책 점수 하나)

가짜 실데이터 책(ISBN 990…)을 테스트 안에서 만든다. 실제 데이터 파일은 쓰지 않는다.
취향 점수를 정해서 보려고 FakeTasteModel(정해 둔 후보를 돌려줌)을, 실제 Mock 동작을 보려고 MockTasteModel 을 쓴다.

L8 4단계 (작업지시서 0-3, 결정기록 L8 ⑫)
- 책이 속한 장르 = books.major_genre_ids_json (장르 버튼 GB01~GB07). 세부 장르 칸(detailed_genres_json)은 쓰지 않음
  → 가짜 책의 세부 장르 칸에는 일부러 다른 값(시·희곡)을 넣어, 그 칸을 보지 않는다는 것도 함께 확인
- 수요 = 책 하나에 점수 하나 (장르와 상관없이). 점수 없는 책은 빠짐 (0으로 채우지 않음)
- 배분 · 한 번만 · 가장 높은 순위 버튼이 맡음 · 버튼마다 따로 부르기는 L5 · L6 규칙 그대로
"""
import json
from collections import Counter
from datetime import date

import pytest

from app.ml_mock_recommender import MlMockRecommender, assigned_genre
from app.models import Book, DemandScore, GenreDemandScore, Holding, Library
from app.recommender import RecommendContext, filter_candidates
from app.taste_model import MockTasteModel, TasteRequest, base_taste_score, check_taste_output
from tests.conftest import _client_with, _make_session_factory

MAPO = "MAPO_CENTRAL"
SAMPLE_CANDIDATES = ["9790000000001", "9790000000002", "9790000000003"]  # mock 추천기의 [샘플] 후보 3권
# 장르 버튼 (값만 정해 두고 뜻은 preferences.py) — 테스트 안에서는 이 이름으로 부른다
ROMANCE, MYSTERY, FANTASY_SF, GENERAL, POETRY_ETC = "GB01", "GB02", "GB03", "GB05", "GB07"
UNUSED_DETAILED = '["시·희곡"]'  # 세부 장르 칸에 일부러 넣는 다른 값 (추천은 이 칸을 보지 않음)


# ---------- 가짜 실데이터 만들기 ----------


class Books:
    """가짜 실데이터 책을 차례로 만든다 (ISBN 990 + 번호 10자리)"""

    def __init__(self, db):
        self.db = db
        self.n = 0
        if db.get(Library, MAPO) is None:
            db.add(Library(lib_code=MAPO, name="마포중앙도서관", address="", homepage=""))
            db.flush()

    def add(self, genres, demand: float | None = 0.5, *, source="LOW", keywords=(), description="가짜 소개",
            held=True) -> str:
        """genres: 장르 버튼 ID 목록 / demand: 그 책의 점수 하나 (None 이면 수요 줄 없음 = 점수 없음)

        수요 로더와 같이, 점수가 있으면 그 책의 장르 버튼마다 같은 점수로 한 줄씩 넣는다
        """
        self.n += 1
        isbn13 = f"990{self.n:010d}"
        self.db.add(Book(
            isbn13=isbn13, title=f"[가짜] 책 {self.n}", authors="가짜 작가", publisher="", description=description,
            detailed_genres_json=UNUSED_DETAILED,
            major_genre_ids_json=json.dumps(list(genres)),
            keywords_merged_json=json.dumps(list(keywords), ensure_ascii=False),
            source_group=source, genre_group_status="best_fit", dataset_version="book-master-sha256-fake",
        ))
        self.db.flush()
        if held:
            self.db.add(Holding(lib_code=MAPO, isbn13=isbn13))
        if demand is not None:
            for genre in genres:
                self.db.add(_demand_row(isbn13, genre, demand))
        self.db.commit()
        return isbn13


def _demand_row(isbn13: str, genre: str, score: float) -> GenreDemandScore:
    return GenreDemandScore(
        isbn13=isbn13, genre=genre, demand_percentile_within_genre=score, genre_candidate_count=10,
        demand_model_version="fake", ranking_population_id="LOW-major", dataset_version="book-master-sha256-fake",
        normalization_version="none-monthly-demand", as_of_date=date(2025, 12, 31),
        prediction_period="2026-01-01~2026-10-31", score_status="genre_rank_crosschecked",
    )


class FakeTasteModel:
    """정해 둔 (isbn13, 취향 점수) 를 노션 7번 모양으로 돌려준다 (받은 요청 기록)"""

    def __init__(self, scores: dict[str, float]):
        self.scores = scores
        self.requests: list[TasteRequest] = []

    def candidates(self, db, request):
        self.requests.append(request)
        cands = [{"isbn13": i, "preference_score": s} for i, s in self.scores.items()]
        return {"status": "success", "model_version": "fake", "dataset_version": "fake",
                "candidate_count": len(cands), "candidates": cands}


@pytest.fixture
def factory():
    return _make_session_factory(with_sample=True)


@pytest.fixture
def db(factory):
    with factory() as session:
        yield session


def run(db, taste: dict[str, float], *, genres=(), moods=(), topics=(), query="", top_k=5, mode="split"):
    rec = MlMockRecommender(FakeTasteModel(taste), 0.8, 0.2, genre_fill=mode)
    prefs = {"genres": list(genres), "moods": list(moods), "topics": list(topics)}
    return rec.recommend(db, query, None, None, top_k, context=RecommendContext(query=query, preferences=prefs))


def genre_count(db, recs, selected) -> Counter:
    """결과의 장르 버튼별 권수 (책마다 맡는 버튼 기준)"""
    counts = Counter()
    for r in recs:
        genres = json.loads(db.get(Book, r.isbn13).major_genre_ids_json)
        counts[assigned_genre(genres, list(selected))] += 1
    return counts


# ---------- 맡는 버튼 ----------


def test_맡는_버튼은_고른_순서_중_책이_가진_첫_번째():
    assert assigned_genre([ROMANCE, FANTASY_SF], [FANTASY_SF, ROMANCE]) == FANTASY_SF
    assert assigned_genre([ROMANCE, FANTASY_SF], [ROMANCE, FANTASY_SF]) == ROMANCE
    assert assigned_genre([ROMANCE, FANTASY_SF], [MYSTERY, FANTASY_SF]) == FANTASY_SF
    assert assigned_genre([ROMANCE], [MYSTERY]) is None


# ---------- 장르 버튼 1 · 2 · 3 · 0개 ----------


def test_버튼_1개는_그_버튼만_5권(db):
    b = Books(db)
    sf = [b.add([FANTASY_SF]) for _ in range(7)]
    others = [b.add([ROMANCE]) for _ in range(3)]
    taste = {i: 0.9 for i in others} | {i: 0.5 for i in sf}  # 다른 버튼이 취향 점수는 더 높아도
    recs = run(db, taste, genres=[FANTASY_SF])
    assert len(recs) == 5 and {r.isbn13 for r in recs} <= set(sf)


def test_버튼_2개는_3_2(db):
    b = Books(db)
    sf = [b.add([FANTASY_SF]) for _ in range(6)]
    ro = [b.add([ROMANCE]) for _ in range(6)]
    recs = run(db, {i: 0.5 for i in sf + ro}, genres=[FANTASY_SF, ROMANCE])
    assert genre_count(db, recs, [FANTASY_SF, ROMANCE]) == Counter({FANTASY_SF: 3, ROMANCE: 2})


def test_버튼_3개는_3_1_1(db):
    b = Books(db)
    books = {g: [b.add([g]) for _ in range(5)] for g in (FANTASY_SF, ROMANCE, MYSTERY)}
    taste = {i: 0.5 for group in books.values() for i in group}
    recs = run(db, taste, genres=[ROMANCE, MYSTERY, FANTASY_SF])
    assert genre_count(db, recs, [ROMANCE, MYSTERY, FANTASY_SF]) == Counter({ROMANCE: 3, MYSTERY: 1, FANTASY_SF: 1})


def test_버튼_0개는_배분_없이_점수_순_5권(db):
    b = Books(db)
    sf = [b.add([FANTASY_SF], 1.0) for _ in range(4)]
    poem = [b.add([POETRY_ETC], 1.0) for _ in range(4)]
    taste = {i: 0.9 for i in sf} | {i: 0.1 for i in poem}
    recs = run(db, taste)
    assert [r.isbn13 for r in recs] == sf + poem[:1]  # 점수 높은 판타지·SF 4권 + 기타 1권 (버튼 몫 없음)
    assert [r.score for r in recs] == [0.92] * 4 + [0.28]


def test_모자라면_다른_고른_버튼으로_무관한_책은_넣지_않음(db):
    b = Books(db)
    sf = [b.add([FANTASY_SF]) for _ in range(6)]
    ro = [b.add([ROMANCE])]  # 2순위 몫 2권인데 1권뿐
    unrelated = [b.add([MYSTERY]) for _ in range(5)]
    taste = {i: 0.5 for i in sf + ro} | {i: 0.99 for i in unrelated}
    recs = run(db, taste, genres=[FANTASY_SF, ROMANCE])
    assert genre_count(db, recs, [FANTASY_SF, ROMANCE]) == Counter({FANTASY_SF: 4, ROMANCE: 1})
    assert not {r.isbn13 for r in recs} & set(unrelated)


def test_세부_장르_칸은_배분에_쓰지_않음(db):
    """가짜 책의 세부 장르 칸은 모두 "시·희곡". 장르 버튼 칸으로만 나뉜다 (L8: major 만)"""
    b = Books(db)
    sf = [b.add([FANTASY_SF]) for _ in range(3)]
    assert all(db.get(Book, i).detailed_genres_json == UNUSED_DETAILED for i in sf)
    assert run(db, {i: 0.5 for i in sf}, genres=["시·희곡"]) == []  # 옛 세부 장르 이름으로는 아무 책도 안 맞음
    assert len(run(db, {i: 0.5 for i in sf}, genres=[FANTASY_SF])) == 3


# ---------- 여러 버튼에 속하는 책 ----------


def test_여러_버튼_책은_가장_높은_순위_버튼이_맡고_한_번만(db):
    """작업지시서 0-3: 여러 버튼에 속하는 책은 고른 버튼 중 가장 높은 순위가 맡음, 같은 책 한 번만"""
    b = Books(db)
    both = b.add([ROMANCE, FANTASY_SF], 0.9)
    sf = [b.add([FANTASY_SF]) for _ in range(3)]
    ro = [b.add([ROMANCE]) for _ in range(3)]
    taste = {both: 0.5} | {i: 0.5 for i in sf + ro}

    # 3개 골랐을 때 (both 는 "모두 가진 책"이 아님) → 1순위 무리 하나에만
    recs = run(db, taste, genres=[FANTASY_SF, MYSTERY, ROMANCE])
    assert genre_count(db, [r for r in recs if r.isbn13 == both], [FANTASY_SF, MYSTERY, ROMANCE]) == \
        Counter({FANTASY_SF: 1})
    for genres in ([FANTASY_SF, ROMANCE], [ROMANCE, FANTASY_SF], [FANTASY_SF, ROMANCE, MYSTERY],
                   [MYSTERY, ROMANCE, FANTASY_SF], [FANTASY_SF], [ROMANCE], []):
        isbns = [r.isbn13 for r in run(db, taste, genres=genres)]
        assert isbns.count(both) == 1 and len(isbns) == len(set(isbns)), genres


def test_여러_버튼_책의_수요_점수는_어느_버튼이_맡아도_같음(db):
    """책 하나에 점수 하나 (L6 의 "맡는 장르 점수"를 없앰)"""
    b = Books(db)
    both = b.add([ROMANCE, FANTASY_SF], 0.9)
    expected = round(0.8 * 0.5 + 0.2 * 0.9, 2)
    for genres in ([FANTASY_SF], [ROMANCE], [ROMANCE, FANTASY_SF], [FANTASY_SF, MYSTERY]):
        assert {r.isbn13: r.score for r in run(db, {both: 0.5}, genres=genres)}[both] == expected, genres


def test_버튼을_안_고르면_책_점수_그대로_평균_없음(db):
    """작업지시서 0-3: 장르를 안 고르면 그 책의 점수 그대로 (L6 의 장르 평균 계산 없앰)"""
    b = Books(db)
    both = b.add([ROMANCE, FANTASY_SF], 2.5)  # 월간 대출량은 1보다 클 수 있음
    assert run(db, {both: 0.5})[0].score == round(0.8 * 0.5 + 0.2 * 2.5, 2)


# ---------- 빠지는 책 ----------


def test_점수_없는_LOW_책은_빠짐_책_표에는_남음(db):
    b = Books(db)
    has = b.add([FANTASY_SF])
    none = b.add([FANTASY_SF], None)
    for genres in ([FANTASY_SF], []):
        assert [r.isbn13 for r in run(db, {none: 1.0, has: 0.1}, genres=genres)] == [has]
    assert db.get(Book, none) is not None  # 지우지 않음 → 나중에 수요 행이 생기면 자동으로 후보


def test_점수_없는_책은_자리가_남아도_0으로_끼지_않음(db):
    """5권 자리에 점수 있는 책이 2권뿐이어도, 취향 점수가 가장 높은 점수 없는 책을 0점으로 채우지 않는다"""
    b = Books(db)
    scored = [b.add([FANTASY_SF], 0.0), b.add([ROMANCE], 0.1)]  # 점수 0 은 "있음"
    missing = [b.add([FANTASY_SF], None), b.add([ROMANCE], None)]
    taste = {i: 0.2 for i in scored} | {i: 1.0 for i in missing}
    for genres in ([FANTASY_SF, ROMANCE], [ROMANCE], []):
        isbns = {r.isbn13 for r in run(db, taste, genres=genres)}
        assert not isbns & set(missing), genres
    assert {r.isbn13 for r in run(db, taste)} == set(scored)


def test_수요_행이_생기면_자동으로_후보(db):
    b = Books(db)
    later = b.add([FANTASY_SF], None)
    assert run(db, {later: 0.9}) == []
    db.add(_demand_row(later, FANTASY_SF, 0.5))
    db.commit()
    assert [r.isbn13 for r in run(db, {later: 0.9})] == [later]


def test_HIGH_책은_모델이_줘도_빠짐(db):
    b = Books(db)
    high = b.add([FANTASY_SF], source="HIGH")  # 수요 행까지 있어도
    low = b.add([FANTASY_SF])
    for genres in ([FANTASY_SF], []):
        assert [r.isbn13 for r in run(db, {high: 1.0, low: 0.1}, genres=genres)] == [low]
    assert high not in filter_candidates(db, None, None, None)


def test_소장_안_한_책은_빠짐(db):
    b = Books(db)
    not_held = b.add([FANTASY_SF], held=False)
    held = b.add([FANTASY_SF])
    assert [r.isbn13 for r in run(db, {not_held: 1.0, held: 0.1})] == [held]


def test_장르를_고르면_장르_칸이_없는_샘플_책은_빠짐(db):
    """샘플 책은 장르 버튼 칸이 없어서 장르 채우기에 들어가지 않는다 (예전 수요 표 점수가 있어도)"""
    db.add(DemandScore(isbn13="9790000000001", predicted_demand=1, demand_score=0.9, model_version="t",
                       generated_at=date(2026, 1, 1), prediction_start=date(2026, 1, 1), prediction_end=date(2026, 1, 2)))
    db.commit()
    b = Books(db)
    sf = b.add([FANTASY_SF])
    taste = {"9790000000001": 1.0, sf: 0.1}
    assert [r.isbn13 for r in run(db, taste, genres=[FANTASY_SF])] == [sf]
    assert [r.isbn13 for r in run(db, taste)] == ["9790000000001", sf]  # 장르 0개면 샘플도 (예전 수요 표)


# ---------- 순서 · 다시 돌리기 ----------


def test_최종_점수_높은_순_같으면_isbn_순(db):
    b = Books(db)
    isbns = [b.add([FANTASY_SF]) for _ in range(5)]
    taste = {isbns[3]: 0.5, isbns[1]: 0.5, isbns[4]: 0.9, isbns[0]: 0.5, isbns[2]: 0.7}
    for genres in ([FANTASY_SF], []):
        recs = run(db, taste, genres=genres)
        assert [r.isbn13 for r in recs] == [isbns[4], isbns[2], isbns[0], isbns[1], isbns[3]]


def test_split과_sequential은_결과가_다름(db):
    b = Books(db)
    sf = [b.add([FANTASY_SF]) for _ in range(6)]
    ro = [b.add([ROMANCE]) for _ in range(6)]
    taste = {i: 0.5 for i in sf + ro}
    split = run(db, taste, genres=[FANTASY_SF, ROMANCE], mode="split")
    sequential = run(db, taste, genres=[FANTASY_SF, ROMANCE], mode="sequential")
    assert genre_count(db, split, [FANTASY_SF, ROMANCE]) == Counter({FANTASY_SF: 3, ROMANCE: 2})
    assert genre_count(db, sequential, [FANTASY_SF, ROMANCE]) == Counter({FANTASY_SF: 5})


def _many_books(db):
    """API 테스트용 가짜 책 36권 (GB03 판타지·SF · GB01 로맨스 · GB02 추리·스릴러)"""
    b = Books(db)
    for i in range(12):
        b.add([FANTASY_SF], keywords=["로봇", "우주"] if i % 2 else ["가족"])
        b.add([ROMANCE, FANTASY_SF] if i % 3 == 0 else [ROMANCE], keywords=["첫사랑", "연애"])
        b.add([MYSTERY], keywords=["여행", "모험"])


@pytest.mark.parametrize("prefs", [
    {"genres": [FANTASY_SF, ROMANCE]},
    {"genres": [MYSTERY, FANTASY_SF, ROMANCE], "topics": ["MB07"]},
    {"moods": ["SB02"], "topics": ["MB01"]},
    {},
])
def test_다시_돌려도_같은_결과(db, prefs):
    _many_books(db)
    rec = MlMockRecommender(MockTasteModel(), 0.8, 0.2)
    ctx = RecommendContext(query="", preferences={"genres": [], "moods": [], "topics": [], **prefs})
    first = rec.recommend(db, "", None, None, 5, context=ctx)
    assert first and rec.recommend(db, "", None, None, 5, context=ctx) == first


# ---------- Mock 취향 모델 (실데이터) ----------


def _mock(db, **kwargs):
    return check_taste_output(MockTasteModel().candidates(db, TasteRequest(query=kwargs.pop("query", ""), **kwargs)))


def test_Mock은_고른_버튼에_속하는_책만_후보(db):
    _many_books(db)
    response = _mock(db, genres=[MYSTERY])
    assert response.candidates
    for c in response.candidates:
        assert MYSTERY in json.loads(db.get(Book, c.isbn13).major_genre_ids_json)


def test_Mock은_세부_장르_칸으로_거르지_않음(db):
    """가짜 책의 세부 장르 칸은 모두 "시·희곡" → 옛 이름으로 보내면 후보 0권, 버튼 ID 로는 후보 있음"""
    _many_books(db)
    assert _mock(db, genres=["시·희곡"]).candidates == []
    assert _mock(db, genres=[POETRY_ETC]).candidates == []  # GB07 에 속한 가짜 책은 없음
    assert _mock(db, genres=[ROMANCE]).candidates


def test_Mock은_장르를_안_고르면_샘플과_실데이터_LOW_모두_후보_HIGH는_아님(db):
    b = Books(db)
    low, high = b.add([FANTASY_SF]), b.add([FANTASY_SF], source="HIGH")
    isbns = {c.isbn13 for c in _mock(db).candidates}
    assert low in isbns and high not in isbns and set(SAMPLE_CANDIDATES) <= isbns


def test_Mock은_단서_단어를_책_키워드에서_찾음(db):
    b = Books(db)
    robot = b.add([FANTASY_SF], keywords=["로봇", "인공지능"])
    plain = b.add([FANTASY_SF], keywords=["가족"])
    # L8: 소재 버튼 ID → 버튼의 태그 단어 (MB07 과학·미래사회: 외계인 · 인공지능 · 로봇 … 순서)
    by_isbn = {c.isbn13: c for c in _mock(db, topics=["MB07"]).candidates}
    assert by_isbn[robot].matched_keywords == ["인공지능", "로봇"]
    assert by_isbn[plain].matched_keywords == []


def test_Mock은_단서_단어를_소개에서도_찾음(db):
    b = Books(db)
    warm = b.add([GENERAL], description="지친 마음을 따뜻하게 위로하는 이야기")
    # L8: 스토리 버튼 SB07 따뜻하고 편안한 분위기 (L6 예: 포근 — 새 사전에 없음)
    #   글자 "따뜻하고 …"의 사전 단어 "따뜻"이 먼저, 그다음 태그 단어 "위로" · "따뜻하게"(따뜻함의 다른 말)
    c = {c.isbn13: c for c in _mock(db, moods=["SB07"]).candidates}[warm]
    assert c.matched_keywords == ["따뜻", "위로", "따뜻하게"]


def test_Mock은_장르_버튼의_태그_단어도_찾음(db):
    """L8 4단계: 장르 버튼(GB02 추리·스릴러)의 태그 단어(미스터리 · 본격 추리 …)로도 책을 찾는다"""
    b = Books(db)
    mystery = b.add([MYSTERY], keywords=["본격 추리", "탐정"])
    plain = b.add([MYSTERY], keywords=["가족"])
    by_isbn = {c.isbn13: c for c in _mock(db, genres=[MYSTERY]).candidates}
    # 버튼 글자 "추리·스릴러"의 사전 단어 "추리"가 먼저, 그다음 GB02 태그 단어 "본격 추리"
    # ("탐정"은 소재 버튼 MB05 의 태그 단어라 장르 버튼만 고르면 찾지 않음)
    assert by_isbn[mystery].matched_keywords == ["추리", "본격 추리"]
    assert by_isbn[plain].matched_keywords == []
    assert by_isbn[mystery].preference_score == round(min(1.0, base_taste_score("", mystery) + 0.15 * 2), 2)


# ---------- 후보 50권 제한 (결정기록 L6 ⑪, 김경 요청) ----------


def _crowded(db):
    """1순위 버튼(GB03) 책 55권이 단서 단어로 점수가 높고, 2순위(GB01)는 3권 · 3순위(GB02)는 2권뿐"""
    b = Books(db)
    cues = ["외계인", "인공지능", "로봇", "디스토피아", "아포칼립스"]  # MB07 태그 단어 5개 → +0.75 → 1.0 (L8)
    return ([b.add([FANTASY_SF], keywords=cues) for _ in range(55)],
            [b.add([ROMANCE]) for _ in range(3)], [b.add([MYSTERY]) for _ in range(2)])


def test_장르를_한_번에_보내면_후보_50권을_1순위가_다_차지(db):
    """왜 버튼마다 따로 부르는지 (결정기록 L6 ⑰): 한 번에 보내면 50권이 모두 GB03, GB01 0권"""
    sf, ro, _ = _crowded(db)
    request = TasteRequest(query="", genres=[FANTASY_SF, ROMANCE], topics=["MB07"])
    pool = [c.isbn13 for c in check_taste_output(MockTasteModel().candidates(db, request)).candidates]
    assert len(pool) == 50 and set(pool) <= set(sf) and not set(pool) & set(ro)


@pytest.mark.parametrize("genres, expected", [
    ([FANTASY_SF, ROMANCE], {FANTASY_SF: 3, ROMANCE: 2}),
    ([ROMANCE, FANTASY_SF], {ROMANCE: 3, FANTASY_SF: 2}),
    ([FANTASY_SF, ROMANCE, MYSTERY], {FANTASY_SF: 3, ROMANCE: 1, MYSTERY: 1}),
])
def test_1순위_버튼이_많아도_버튼마다_따로_불러서_몫이_채워짐(db, genres, expected):
    """L6 5단계 김경 결정(11/29): 고른 장르마다 따로 부름 → 3·2 / 3·1·1 이 실제로 나옴 (예전 결과는 5·0)"""
    _crowded(db)
    recs = MlMockRecommender(MockTasteModel(), 0.8, 0.2).recommend(
        db, "", None, None, 5,
        context=RecommendContext(query="", preferences={"genres": genres, "moods": [], "topics": ["MB07"]}))
    assert genre_count(db, recs, genres) == Counter(expected)


# ---------- 버튼마다 따로 부르기 (결정기록 L6 ⑰) ----------


def test_버튼마다_한_번씩_장르_칸에_버튼_ID_하나_나머지는_같게(db):
    fake = FakeTasteModel({})
    MlMockRecommender(fake, 0.8, 0.2).recommend(db, "", None, None, 5, context=RecommendContext(
        query="비 오는 날", answers=[{"question_id": "theme", "choices": ["MB02"], "text": "고양이", "skipped": False}],
        preferences={"genres": [MYSTERY, FANTASY_SF, ROMANCE], "moods": ["SB09"], "topics": []}))
    assert [r.genres for r in fake.requests] == [[MYSTERY], [FANTASY_SF], [ROMANCE]]  # 순위 순서대로, 버튼 ID 하나
    rest = [{k: v for k, v in r.to_json().items() if k != "genres"} for r in fake.requests]
    assert rest == [{"query": "비 오는 날 고양이", "moods": ["SB09"], "topics": ["MB02"],
                     "exclude_isbns": [], "top_k": 50}] * 3  # L9.2: 칸 이름만 AI 규격으로


def test_버튼_0개면_한_번만(db):
    fake = FakeTasteModel({})
    MlMockRecommender(fake, 0.8, 0.2).recommend(db, "책", None, None, 5, context=RecommendContext(
        query="책", preferences={"genres": [], "moods": ["SB09"], "topics": []}))
    assert [r.genres for r in fake.requests] == [[]]


class PerGenreTaste:
    """버튼마다 다른 후보 · 점수를 주는 가짜 모델 (같은 책이 두 버튼 호출에 다 나올 수 있음)"""

    def __init__(self, by_genre: dict[str, dict[str, float]], bad_genre: str | None = None):
        self.by_genre = by_genre
        self.bad_genre = bad_genre

    def candidates(self, db, request):
        genre = request.genres[0] if request.genres else ""
        cands = [{"isbn13": i, "preference_score": s} for i, s in self.by_genre.get(genre, {}).items()]
        count = len(cands) + (1 if genre == self.bad_genre else 0)  # 틀린 개수 → 검사에서 거절
        return {"status": "success", "model_version": "fake", "dataset_version": "fake",
                "candidate_count": count, "candidates": cands}


def test_두_버튼_호출에_같은_책이_오면_한_번만_먼저_부른_버튼_값(db):
    b = Books(db)
    both = b.add([FANTASY_SF, ROMANCE], 0.5)
    ro = [b.add([ROMANCE]) for _ in range(3)]
    model = PerGenreTaste({FANTASY_SF: {both: 0.9}, ROMANCE: {both: 0.1} | {i: 0.5 for i in ro}})
    recs = MlMockRecommender(model, 0.8, 0.2).recommend(db, "", None, None, 5, context=RecommendContext(
        query="", preferences={"genres": [FANTASY_SF, ROMANCE], "moods": [], "topics": []}))
    isbns = [r.isbn13 for r in recs]
    assert isbns.count(both) == 1 and len(isbns) == len(set(isbns)) == 4
    assert {r.isbn13: r.score for r in recs}[both] == round(0.8 * 0.9 + 0.2 * 0.5, 2)  # GB03 호출의 취향 0.9


def test_버튼_호출_중_하나라도_틀리면_전체_거절(db):
    from app.taste_model import TasteOutputError

    b = Books(db)
    sf = b.add([FANTASY_SF])
    model = PerGenreTaste({FANTASY_SF: {sf: 0.9}, ROMANCE: {}}, bad_genre=ROMANCE)
    with pytest.raises(TasteOutputError):
        MlMockRecommender(model, 0.8, 0.2).recommend(db, "", None, None, 5, context=RecommendContext(
            query="", preferences={"genres": [FANTASY_SF, ROMANCE], "moods": [], "topics": []}))


# ---------- API ----------


@pytest.fixture
def real_factory():
    factory = _make_session_factory(with_sample=True)
    with factory() as session:
        _many_books(session)
    return factory


def test_API_기본_mock_추천기는_실데이터가_있어도_샘플만(real_factory, monkeypatch):
    """결정기록 L6 ⑦: ui-check 가 쓰는 기본 추천기는 실데이터를 넣어도 결과가 그대로"""
    monkeypatch.setenv("RECOMMENDER", "mock")
    bodies = [{"query": "모험"}, {"query": "책", "top_k": 50}, {"preferences": {"genres": [FANTASY_SF]}}]
    gen = _client_with(real_factory)
    client = next(gen)
    try:
        with_real = [client.post("/api/recommend", json=body).json() for body in bodies]
    finally:
        next(gen, None)
    gen = _client_with(_make_session_factory(with_sample=True))
    client = next(gen)
    try:
        sample_only = [client.post("/api/recommend", json=body).json() for body in bodies]
    finally:
        next(gen, None)
    assert with_real == sample_only
    assert {b["isbn13"] for r in with_real for b in r["books"]} <= set(SAMPLE_CANDIDATES)


def test_API_ml_mock_취향만으로_실데이터_추천(real_factory, monkeypatch):
    monkeypatch.setenv("RECOMMENDER", "ml_mock")
    monkeypatch.setenv("GENRE_FILL", "split")
    gen = _client_with(real_factory)
    client = next(gen)
    try:
        r = client.post("/api/recommend", json={"preferences": {"genres": [ROMANCE, MYSTERY], "moods": ["SB02"]}})
        plain = client.post("/api/recommend", json={"query": "여행 이야기"})
    finally:
        next(gen, None)
    assert r.status_code == 200 and plain.status_code == 200
    books = r.json()["books"]
    assert len(books) == 5
    assert all(set(b) == {"isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"} for b in books)  # 응답 모양 그대로 (L9: hashtags · L9.1: cover_url · L9.3: reason_detail 추가)
    assert all(b["holdings"] == [{"lib_code": MAPO, "homepage": ""}] for b in books)
    assert [b["score"] for b in books] == sorted((b["score"] for b in books), reverse=True)
    # L6 7단계: 실데이터 책의 이유는 [시험용] 으로 시작하고 [샘플] 이 없음
    # → L9.3: 실데이터 책의 이유는 PM 문장 틀. [시험용] · [샘플] · "인기 목록 밖" 이 없고,
    #         장르를 골랐으므로 장르 근거가 있어 카드 · 상세 이유가 비지 않음
    forbidden = ("[시험용]", "[샘플]", "인기 목록 밖")
    assert all(b["reason"] and b["reason_detail"] and not any(w in b["reason"] + b["reason_detail"] for w in forbidden)
               for b in books), [b["reason"] for b in books]
    with real_factory() as s:
        assert genre_count(s, [type("R", (), {"isbn13": b["isbn13"]}) for b in books], [ROMANCE, MYSTERY]) == \
            Counter({ROMANCE: 3, MYSTERY: 2})
    assert plain.json()["books"]  # 문장만도 실데이터 책이 나옴
    # L9.3: 문장만 (고른 버튼 없음) + ml_mock(의미 검색 아님) → 근거 없음 = 이유 숨김 (R10, 둘 다 빈 글자)
    assert all(b["reason"] == "" and b["reason_detail"] == "" for b in plain.json()["books"])


# ---------- 추천 이유 앞머리 (L6 7단계, 김경 요청 11/30) ----------


def test_이유_앞머리는_샘플_책_샘플_실데이터_책_시험용():
    from app.ml_mock_recommender import make_ml_reason
    from app.recommender import reason_label

    assert reason_label(None) == "[샘플]" and reason_label("LOW") == "[시험용]"
    assert make_ml_reason(["가족"]) == "[샘플] 취향 키워드 '가족'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"  # 기본 그대로
    assert make_ml_reason(["가족"], "[시험용]") == "[시험용] 취향 키워드 '가족'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"


def test_기본_이유_문장도_책에_따라_앞머리(db):
    from app.routers.recommend import make_reason

    sample = db.get(Book, "9790000000001")
    real = db.get(Book, Books(db).add([FANTASY_SF]))
    assert make_reason("모험", sample) == "[샘플] '모험' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"
    assert make_reason("모험", real) == "[시험용] '모험' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"
    assert make_reason("", real) == "[시험용] 고른 취향에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"


class KeywordTaste:
    """정해 둔 점수 + 일치 키워드를 돌려주는 가짜 모델"""

    def __init__(self, scores: dict[str, float]):
        self.scores = scores

    def candidates(self, db, request):
        cands = [{"isbn13": i, "preference_score": s, "matched_keywords": ["가족"]} for i, s in self.scores.items()]
        return {"status": "success", "model_version": "fake", "dataset_version": "fake",
                "candidate_count": len(cands), "candidates": cands}


def test_한_결과에_샘플과_실데이터가_섞여도_책마다_앞머리(db):
    db.add(DemandScore(isbn13="9790000000001", predicted_demand=1, demand_score=0.5, model_version="t",
                       generated_at=date(2026, 1, 1), prediction_start=date(2026, 1, 1), prediction_end=date(2026, 1, 2)))
    db.commit()
    real = Books(db).add([FANTASY_SF])
    recs = MlMockRecommender(KeywordTaste({"9790000000001": 0.9, real: 0.8}), 0.8, 0.2).recommend(
        db, "", None, None, 5, context=RecommendContext(query="", preferences={"genres": [], "moods": [], "topics": []}))
    reasons = {r.isbn13: r.reason for r in recs}
    assert reasons["9790000000001"].startswith("[샘플] 취향 키워드")
    # L9.3: 실데이터 책은 추천기가 이유를 주지 않음 (router 가 PM 문장 틀로 만듦, [시험용] 문장 없앰)
    assert reasons[real] is None
