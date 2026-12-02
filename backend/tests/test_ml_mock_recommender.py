"""L4 4단계: MlMockRecommender(RECOMMENDER=ml_mock) · 추천기 약속 확장(context) · 가중치 설정 테스트

[샘플] DB: 1번(813 바다·고양이·모험, SAMPLE001·002) · 2번(440, SAMPLE001) · 3번(911, SAMPLE002) 이 후보
           4번은 인기 목록, 5번은 소장 없음
"""
import logging
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import get_recommender_name, get_score_weights
from app.main import app
from app.ml_mock_recommender import MlMockRecommender, make_ml_reason
from app.models import DemandScore
from app.recommender import MockRecommender, RecommendContext, Recommendation, build_recommender, get_recommender
from app.taste_model import MockTasteModel, TasteOutputError, TasteRequest, base_taste_score
from tests.conftest import _client_with, _make_session_factory, without_search_id

B1, B2, B3, B4, B5 = (f"979000000000{i}" for i in range(1, 6))
URL = "/api/recommend"
DEFAULT_REASON = "[샘플] '{q}' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"


def add_demand(db, scores: dict[str, float], version="test-demand"):
    for isbn13, score in scores.items():
        db.add(DemandScore(
            isbn13=isbn13, predicted_demand=10.0, demand_score=score, model_version=version,
            generated_at=datetime(2026, 11, 25, tzinfo=timezone.utc),
            prediction_start=date(2026, 12, 1), prediction_end=date(2026, 12, 31),
        ))
    db.commit()


def taste_json(candidates: list[dict], **overrides) -> dict:
    """노션 7번 모양 응답 (candidate_count 는 개수로 자동, overrides 로 칸을 바꿔 볼 수 있음)"""
    return {"status": "success", "model_version": "fake-0", "dataset_version": "fake-data",
            "candidate_count": len(candidates), "candidates": candidates, **overrides}


class FakeTasteModel:
    """정해 둔 후보를 노션 7번 JSON 모양으로 돌려주는 취향 모델 (받은 요청을 기록)

    rank 칸은 넣지 않는다 → 받은 순서가 순위 (임시 규칙)
    """

    def __init__(self, items: list[dict], raw: dict | None = None):
        self.items = items
        self.raw = raw  # 주면 이 응답을 그대로 돌려줌 (검사 실패 시험용)
        self.requests: list[TasteRequest] = []

    def candidates(self, db, request):
        self.requests.append(request)
        return self.raw if self.raw is not None else taste_json(list(self.items))


def item(isbn13, taste, keywords=()):
    candidate = {"isbn13": isbn13, "preference_score": taste}
    if keywords:
        candidate["matched_keywords"] = list(keywords)  # 선택 칸: 키워드가 없으면 칸도 안 보냄
    return candidate


def ml(items, taste_weight=0.8, demand_weight=0.2) -> MlMockRecommender:
    return MlMockRecommender(FakeTasteModel(items), taste_weight, demand_weight)


def scores(recs: list[Recommendation]) -> list[tuple[str, float]]:
    return [(r.isbn13, r.score) for r in recs]


# ---------- 기본(mock)은 전과 완전히 같음 ----------


SAME_BODIES = [
    {"query": "모험"},
    {"query": "아무거나", "top_k": 2},
    {"query": "소설", "genre": "문학"},
    {"query": "x", "lib_codes": ["SAMPLE002"]},
    {"query": "재미있는 책", "answers": [{"question_id": "mood", "choices": ["SB08"]}]},  # L8: 버튼 ID
    {"query": "취향 선택: 판타지·SF", "preferences": {"genres": ["GB03"]}},
    {"preferences": {"moods": ["SB09"], "topics": ["MB02"]}},  # L6: 문장 없이 취향만 (L8: 버튼 ID)
]


def responses_with(monkeypatch, recommender: str | None) -> list[dict]:
    """RECOMMENDER 를 정해(None 이면 줄이 아예 없음) 서버를 켜고 SAME_BODIES 응답을 모은다"""
    if recommender is None:
        monkeypatch.delenv("RECOMMENDER", raising=False)
    else:
        monkeypatch.setenv("RECOMMENDER", recommender)
    gen = _client_with(_make_session_factory(with_sample=True))
    c = next(gen)
    try:
        assert isinstance(app.state.recommender, MockRecommender)
        return [c.post(URL, json=b).json() for b in SAME_BODIES]
    finally:
        next(gen, None)  # 서버 끄기 + 바꿔치기 정리


def test_RECOMMENDER가_없으면_mock(monkeypatch):
    monkeypatch.delenv("RECOMMENDER", raising=False)
    assert get_recommender_name() == "mock"


def test_RECOMMENDER_없이_모험은_전과_같은_책_점수_이유(monkeypatch):
    books = responses_with(monkeypatch, None)[0]["books"]
    assert [b["isbn13"] for b in books] == [B3, B1, B2]
    assert [b["score"] for b in books] == [0.90, 0.82, 0.58]
    assert all(b["reason"] == DEFAULT_REASON.format(q="모험") for b in books)


def test_RECOMMENDER_mock과_없을때_결과가_완전히_같음(monkeypatch):
    without = responses_with(monkeypatch, None)
    with_mock = responses_with(monkeypatch, "mock")
    # L11.1 허락분(12/02): search_id 는 매번 다른 무작위 값 → 있는지만 비교, 나머지 칸은 그대로
    assert [without_search_id(r) for r in with_mock] == [without_search_id(r) for r in without]
    assert all(r["books"] for r in without)  # 빈 결과끼리 같은 것이 아님


def test_mock은_context를_받아도_결과가_같음(db):
    rec = MockRecommender()
    plain = rec.recommend(db, "모험", None, None, 5)
    ctx = RecommendContext(query="전혀 다른 문장", answers=[{"question_id": "mood", "choices": ["SB07"],
                                                         "text": None, "skipped": False}],
                           preferences={"genres": ["GB03"], "moods": [], "topics": []})
    assert rec.recommend(db, "모험", None, None, 5, context=ctx) == plain
    assert scores(plain) == [(B3, 0.90), (B1, 0.82), (B2, 0.58)]


# ---------- RECOMMENDER · 가중치 설정 ----------


def test_build_ml_mock():
    rec = build_recommender(" ML_MOCK ")
    assert isinstance(rec, MlMockRecommender)
    assert isinstance(rec.taste_model, MockTasteModel)
    assert (rec.taste_weight, rec.demand_weight) == (0.8, 0.2)


def test_build_ml_mock은_가중치_설정을_읽음(monkeypatch):
    monkeypatch.setenv("TASTE_WEIGHT", "0.5")
    monkeypatch.setenv("DEMAND_WEIGHT", "0.5")
    rec = build_recommender("ml_mock")
    assert (rec.taste_weight, rec.demand_weight) == (0.5, 0.5)


def test_모르는_RECOMMENDER면_서버_시작_실패(monkeypatch):
    monkeypatch.setenv("RECOMMENDER", "azure-없음")
    with pytest.raises(ValueError, match="RECOMMENDER"):
        with TestClient(app):
            pass


def test_ml_mock으로_서버가_켜짐(ml_mock_client):
    assert isinstance(app.state.recommender, MlMockRecommender)


def test_가중치_기본값():
    assert get_score_weights() == (0.8, 0.2)


@pytest.mark.parametrize("taste,demand,expected", [
    ("0.5", "0.5", (0.5, 0.5)), ("1", "0", (1.0, 0.0)), ("0", "1", (0.0, 1.0)),
    (" 0.7 ", "0.3", (0.7, 0.3)), ("0.8005", "0.2", (0.8005, 0.2)),  # 합 1.0005: ±0.001 안
    ("", "", (0.8, 0.2)),  # 비어 있으면 기본값
])
def test_가중치_통과(monkeypatch, taste, demand, expected):
    monkeypatch.setenv("TASTE_WEIGHT", taste)
    monkeypatch.setenv("DEMAND_WEIGHT", demand)
    assert get_score_weights() == expected


@pytest.mark.parametrize("taste,demand", [
    ("0.5", "0.6"), ("0.81", "0.2"), ("0.5", None),  # 합이 1 아님 (DEMAND 없으면 기본 0.2)
    ("1.2", "-0.2"), ("-0.1", "1.1"),  # 0~1 밖
    ("abc", "0.2"), ("0.8", "nan"), ("inf", "0"),  # 숫자가 아님
])
def test_가중치_실패(monkeypatch, taste, demand):
    monkeypatch.setenv("TASTE_WEIGHT", taste)
    if demand is not None:
        monkeypatch.setenv("DEMAND_WEIGHT", demand)
    with pytest.raises(ValueError) as e:
        get_score_weights()
    # 오류 문장에 넣은 값은 넣지 않음 (이름만). "0.8 과 0.2"는 문장 속 예시라서 비교에서 뺌
    for value in {taste.strip(), (demand or "").strip()} - {"", "0", "1", "0.8", "0.2"}:
        assert value not in str(e.value)


@pytest.mark.parametrize("recommender", ["mock", "ml_mock"])
def test_가중치_합이_1이_아니면_서버_시작_실패(monkeypatch, recommender):
    """RECOMMENDER 와 상관없이 항상 검사 (결정기록 11/26 L4 1단계)"""
    monkeypatch.setenv("RECOMMENDER", recommender)
    monkeypatch.setenv("TASTE_WEIGHT", "0.5")
    monkeypatch.setenv("DEMAND_WEIGHT", "0.6")
    with pytest.raises(ValueError, match="합은 1"):
        with TestClient(app):
            pass


# ---------- 점수 계산 · 정렬 ----------


def test_최종_점수는_취향_08_수요_02(db):
    add_demand(db, {B1: 0.5, B2: 1.0, B3: 0.0})
    recs = ml([item(B1, 0.9), item(B2, 0.3), item(B3, 0.75)]).recommend(db, "q", None, None, 5)
    # B1: 0.72+0.10=0.82 · B2: 0.24+0.20=0.44 · B3: 0.60+0=0.60
    assert scores(recs) == [(B1, 0.82), (B3, 0.6), (B2, 0.44)]


def test_가중치를_바꾸면_순서가_바뀜(db):
    add_demand(db, {B1: 0.1, B3: 0.9})
    items = [item(B1, 0.9), item(B3, 0.6)]
    assert scores(ml(items, 0.8, 0.2).recommend(db, "q", None, None, 5)) == [(B1, 0.74), (B3, 0.66)]
    assert scores(ml(items, 0.5, 0.5).recommend(db, "q", None, None, 5)) == [(B3, 0.75), (B1, 0.5)]
    assert scores(ml(items, 0.2, 0.8).recommend(db, "q", None, None, 5)) == [(B3, 0.84), (B1, 0.26)]


def test_최종_점수가_같으면_isbn_순(db):
    """L6 5단계 허락분(김경 결정 11/29, 결정기록 L6 ⑨): 예전 이름 test_최종_점수가_같으면_취향_높은_순_그다음_isbn_순

    최종 점수가 같으면 취향 점수를 보지 않고 isbn 순 (genre_fill 과 같은 규칙). 같은 값으로 예전 기대값과 비교
    """
    add_demand(db, {B1: 0.5, B2: 0.1, B3: 0.5})
    # B1·B3: 0.8×0.5+0.2×0.5=0.50 / B2: 0.8×0.6+0.2×0.1=0.50 (취향은 더 높지만 이제 순서에 쓰지 않음)
    recs = ml([item(B3, 0.5), item(B1, 0.5), item(B2, 0.6)]).recommend(db, "q", None, None, 5)
    assert scores(recs) == [(B1, 0.5), (B2, 0.5), (B3, 0.5)]  # 예전: [(B2, …), (B1, …), (B3, …)]


def test_top_k만큼_적으면_채우지_않음(db):
    add_demand(db, {B1: 0.5, B2: 0.5, B3: 0.5})
    rec = ml([item(B1, 0.9), item(B2, 0.8), item(B3, 0.7)])
    assert [r.isbn13 for r in rec.recommend(db, "q", None, None, 2)] == [B1, B2]
    assert len(rec.recommend(db, "q", None, None, 5)) == 3


# ---------- 수요 없는 책 · 한 번 더 거르기 · 출력 검사 ----------


def test_수요_점수가_없는_책은_뺀다(db):
    add_demand(db, {B1: 0.5, B3: 0.5})
    recs = ml([item(B1, 0.9), item(B2, 0.95), item(B3, 0.7)]).recommend(db, "q", None, None, 5)
    assert [r.isbn13 for r in recs] == [B1, B3]  # 취향이 가장 높은 2번도 수요가 없어 빠짐


def test_수요_표가_비면_결과도_없음(db):
    assert ml([item(B1, 0.9), item(B2, 0.8)]).recommend(db, "q", None, None, 5) == []


def test_모델이_인기_책_미소장_책을_줘도_빠진다(db):
    add_demand(db, {B1: 0.5, B4: 0.9, B5: 0.9})
    recs = ml([item(B4, 1.0), item(B5, 1.0), item(B1, 0.5)]).recommend(db, "q", None, None, 5)
    assert [r.isbn13 for r in recs] == [B1]  # 4번(인기) · 5번(소장 없음) 빠짐


def test_모델이_장르_도서관_밖의_책을_줘도_빠진다(db):
    add_demand(db, {B1: 0.5, B2: 0.5, B3: 0.5})
    items = [item(B1, 0.9), item(B2, 0.8), item(B3, 0.7)]
    assert [r.isbn13 for r in ml(items).recommend(db, "q", "역사", None, 5)] == [B3]
    assert [r.isbn13 for r in ml(items).recommend(db, "q", None, ["SAMPLE002"], 5)] == [B1, B3]


@pytest.mark.parametrize("bad", [
    [item("9.79E+12", 0.9), item(B2, 0.6)],  # 이상한 isbn 이 한 줄
    [item(B1, 1.5), item(B2, 0.6)],  # 점수 1.5 가 한 줄
    [item(B2, 0.6), item(B2, 0.99)],  # 같은 isbn 두 번
])
def test_모델_응답이_한_줄이라도_틀리면_전체_거절(db, bad):
    """L5: 줄 단위로 버리지 않고 응답 전체를 버린다 (좋은 줄 B2 도 쓰지 않음)"""
    add_demand(db, {B1: 0.5, B2: 0.5})
    with pytest.raises(TasteOutputError):
        ml(bad).recommend(db, "q", None, None, 5)


def test_모델_응답_거절은_로그에_검사_이름만(db, caplog):
    add_demand(db, {B1: 0.5})
    raw = taste_json([item(B1, 0.5, ["비밀키워드"])], dataset_version="")
    with caplog.at_level(logging.DEBUG), pytest.raises(TasteOutputError):
        MlMockRecommender(FakeTasteModel([], raw=raw), 0.8, 0.2).recommend(db, "비밀문장", None, None, 5)
    assert "취향 모델 응답 거절 (dataset_version 이 없음)" in caplog.text
    for value in ["비밀문장", "비밀키워드", B1]:
        assert value not in caplog.text


def test_API_모델_응답이_틀리면_503_내용은_숨김(client):
    raw = taste_json([item(B1, 0.5)], candidate_count=2)  # 개수가 다름
    app.dependency_overrides[get_recommender] = lambda: MlMockRecommender(FakeTasteModel([], raw=raw), 0.8, 0.2)
    r = client.post(URL, json={"query": "모험"})
    assert r.status_code == 503
    assert r.json() == {"detail": "추천을 잠시 사용할 수 없어요. 잠시 후 다시 시도해 주세요."}
    assert "candidate_count" not in r.text and "Traceback" not in r.text


# ---------- 추천 이유 ----------


def test_이유는_키워드_최대_3개():
    assert make_ml_reason(["성장", "가족", "우정", "사랑"]) == \
        "[샘플] 취향 키워드 '성장 · 가족 · 우정'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"
    assert make_ml_reason(["가족"]) == "[샘플] 취향 키워드 '가족'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"


def test_키워드가_없으면_이유_None():
    assert make_ml_reason([]) is None


@pytest.mark.parametrize("bad", ["90%", "확률 0.9", "1위", "７０％", "50٪"])
def test_이유에_숫자_퍼센트_키워드는_넣지_않음(bad):
    assert make_ml_reason([bad]) is None
    reason = make_ml_reason([bad, "가족"])
    assert reason == "[샘플] 취향 키워드 '가족'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"
    assert not any(ch.isdigit() for ch in reason)


def test_추천_결과에_이유가_붙음(db):
    add_demand(db, {B1: 0.5, B2: 0.5})
    recs = ml([item(B1, 0.9, ["성장", "가족"]), item(B2, 0.8)]).recommend(db, "q", None, None, 5)
    assert recs[0].reason.startswith("[샘플] 취향 키워드 '성장 · 가족'")
    assert recs[1].reason is None


# ---------- 취향 모델에 넘기는 것 ----------


def test_취향_모델에_노션_6칸으로_넘김(db):
    fake = FakeTasteModel([])
    ctx = RecommendContext(query="원문", answers=[{"question_id": "mood", "choices": ["SB07"],
                                                 "text": None, "skipped": False}],
                           preferences={"genres": ["GB05", "GB06"], "moods": [], "topics": ["MB02"]})
    MlMockRecommender(fake, 0.8, 0.2).recommend(db, "원문 / 스토리: 따뜻하고 편안한 분위기", "문학", ["SAMPLE001"], 5, context=ctx)

    # 합친 문장이 아니라 원문, genre("문학") · 도서관은 보내지 않음 (추천기가 뒤에서 거름)
    # L6: 분위기 · 주제는 ID 그대로 (L8: 버튼 ID 그대로)
    # L6 5단계 허락분(김경 결정 11/29, 결정기록 L6 ⑰): 장르를 고르면 장르마다 따로 부름 → 요청 2번, 각각 장르 하나
    #   (예전 기대값: 요청 1번, genres ["성장·가족", "일상·힐링"]). 나머지 칸은 두 번 모두 같음
    assert [r.to_json() for r in fake.requests] == [
        {"query": "원문", "genres": [genre], "moods": ["SB07"],
         "topics": ["MB02"], "exclude_isbns": [], "top_k": 50}  # L9.2: 칸 이름만 AI 규격으로
        for genre in ("GB05", "GB06")
    ]


def test_context가_없으면_받은_문장으로(db):
    fake = FakeTasteModel([])
    MlMockRecommender(fake, 0.8, 0.2).recommend(db, "그냥 문장", None, None, 5)
    assert fake.requests[0].to_json() == {
        "query": "그냥 문장", "genres": [], "moods": [], "topics": [], "exclude_isbns": [], "top_k": 50,
    }


class SpyRecommender:
    """router 가 넘긴 인자를 기록하는 추천기"""

    def __init__(self):
        self.calls = []

    def recommend(self, db, query, genre, lib_codes, top_k, *, context=None):
        self.calls.append((query, top_k, context))
        return []


def test_router는_두_호출_모두_context를_넘김(client):
    """L5: 언어권·형식 거르기(50권 호출)가 없어져 설문 요청도 top_k 그대로 한 번 호출"""
    spy = SpyRecommender()
    app.dependency_overrides[get_recommender] = lambda: spy
    answers = [{"question_id": "mood", "choices": ["SB07"]}]
    client.post(URL, json={"query": "원문", "answers": answers})  # 답이 있는 호출
    client.post(URL, json={"query": "설문", "preferences": {"genres": ["GB02", "GB01"]}})  # 설문 호출

    (q1, k1, c1), (q2, k2, c2) = spy.calls
    # L6: 합친 문장에는 화면 글자, context 의 답에는 ID 그대로 (L8: 질문 이름 "스토리", 버튼 ID)
    assert (q1, k1) == ("원문 / 스토리: 따뜻하고 편안한 분위기", 5) and c1.query == "원문"
    assert c1.answers == [{"question_id": "mood", "choices": ["SB07"], "text": None, "skipped": False}]
    assert c1.preferences is None
    assert k2 == 5 and c2.query == "설문" and c2.answers == []
    assert c2.preferences == {"genres": ["GB02", "GB01"], "moods": [], "topics": []}


# ---------- API (RECOMMENDER=ml_mock) ----------


def test_API_ml_mock_수요가_없으면_빈_결과(ml_mock_client):
    r = ml_mock_client.post(URL, json={"query": "고양이 바다 모험"})
    assert r.status_code == 200 and r.json() == {"books": [], "search_id": None, "rounds_left": 0}  # L11.1 허락분(12/02): 끝에 칸 2개 추가만


def test_API_ml_mock_결과와_이유(ml_mock_client, ml_mock_db_factory):
    with ml_mock_db_factory() as db:
        add_demand(db, {B1: 0.5, B2: 0.5, B3: 0.5})
    query = "고양이 바다 모험"
    books = ml_mock_client.post(URL, json={"query": query}).json()["books"]

    assert [b["isbn13"] for b in books][0] == B1  # 키워드 3개 → 취향 점수가 가장 높음
    taste_b1 = round(min(1.0, base_taste_score(query, B1) + 0.45), 2)
    assert books[0]["score"] == round(0.8 * taste_b1 + 0.2 * 0.5, 2)
    assert books[0]["reason"] == "[샘플] 취향 키워드 '모험 · 바다 · 고양이'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"
    assert all(b["reason"] == DEFAULT_REASON.format(q=query) for b in books[1:])  # 키워드 없음 → 기본 문장
    assert {b["isbn13"] for b in books} == {B1, B2, B3}
    for b in books:
        assert set(b) == {"isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"}  # 응답 모양 그대로 (L9: hashtags · L9.1: cover_url · L9.3: reason_detail 추가)


def test_API_ml_mock_로그에_문장_답_설문이_없음(ml_mock_client, ml_mock_db_factory, caplog):
    with ml_mock_db_factory() as db:
        add_demand(db, {B1: 0.5, B2: 0.5, B3: 0.5})
    with caplog.at_level(logging.DEBUG):
        ml_mock_client.post(URL, json={
            "query": "아주비밀스러운고양이문장",
            "answers": [{"question_id": "theme", "text": "숨긴직접입력바다"}],
            "preferences": {"genres": ["GB07"], "moods": ["SB07"]},
        })
    assert "ml_mock 추천: 모델 mock-taste-0.1" in caplog.text  # 남겨도 되는 것: 모델 버전 · 후보 수 · 시간
    for value in ["아주비밀스러운고양이문장", "숨긴직접입력바다", "SB07", "따뜻하고 편안한 분위기",
                  "GB07", "기타 문학 형식", "바다 · 고양이"]:
        assert value not in caplog.text
