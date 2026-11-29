"""L6 4단계: 설문 v3 값 + 추천 요청 규칙 (작업지시서 0-2, 결정기록 L6)

1) 코드 상수(app/preferences.py)가 PM 원본 설문 JSON 과 같은지 — 원본 파일이 없으면 이 묶음만 건너뜀
   원본 위치: 환경변수 READABLE_V3_DIR (없으면 C:\\dev\\v3) 아래 03_취향설문/survey_options_validated_or_draft.json
2) 추천 요청: 문장만 / 취향만 / 문장 + 취향, 둘 다 없으면 422
3) 경계값: 묶음마다 3개 OK · 4개 422
4) 취향 모델 요청 JSON 모양: query 없으면 "", 분위기 · 주제는 ID 그대로, 만든 문장 없음
"""
import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from app.main import app
from app.preferences import (
    GENRES,
    MOOD_IDS,
    MOODS,
    OPTIONS_BY_ID,
    PREFERENCE_GROUPS,
    SURVEY_VERSION,
    TOPIC_IDS,
    TOPICS,
    label_of,
)
from app.recommender import get_recommender
from app.taste_model import build_taste_request

URL = "/api/recommend"
SURVEY_SHA256 = "03dbb3ee72d323bccc247ad8d9885f5440d707a9cd44f596a0e116854fea8650"  # 작업지시서 0-1
SURVEY_PATH = Path(os.environ.get("READABLE_V3_DIR", r"C:\dev\v3")) / "03_취향설문" / "survey_options_validated_or_draft.json"
DEFAULT_REASON_SURVEY = "[샘플] 고른 취향에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"


# ---------- 1) 원본 JSON 대조 (파일이 없으면 건너뜀) ----------

needs_survey_file = pytest.mark.skipif(not SURVEY_PATH.exists(), reason="원본 설문 JSON 이 없음 (저장소 밖 데이터)")


@pytest.fixture(scope="module")
def survey():
    raw = SURVEY_PATH.read_bytes()
    return hashlib.sha256(raw).hexdigest(), json.loads(raw.decode("utf-8"))


@needs_survey_file
def test_원본_파일은_확정된_판(survey):
    sha, data = survey
    assert sha == SURVEY_SHA256
    assert data["version"] == SURVEY_VERSION


@needs_survey_file
@pytest.mark.parametrize("key, ours", [("moods", MOODS), ("topics", TOPICS)])
def test_분위기_주제_상수가_원본과_같음(survey, key, ours):
    """ID · 표시 글자 · extra · 단서 단어(cue_terms) · 순서(display_order)가 한 글자도 다르지 않다"""
    _, data = survey
    original = sorted(data[key], key=lambda o: o["display_order"])
    assert [(o["id"], o["label"], o["extra"], tuple(o["cue_terms"])) for o in original] == [
        (o.id, o.label, o.extra, o.cue_terms) for o in ours
    ]
    assert all(o["enabled"] for o in original)  # 꺼진 선택지 없음 (꺼진 게 생기면 이 테스트가 알려 줌)


@needs_survey_file
def test_장르와_개수_규칙이_원본과_같음(survey):
    _, data = survey
    assert tuple(data["genres"]) == GENRES
    policy = data["selection_policy_proposal"]
    assert (policy["genre_min"], policy["mood_min"], policy["topic_min"]) == (0, 0, 0)
    assert (policy["genre_max"], policy["mood_max"], policy["topic_max"]) == tuple(
        PREFERENCE_GROUPS[k].max_count for k in ("genres", "moods", "topics"))
    assert policy["total_min"] == 1 and policy["duplicate_options_allowed"] is False
    assert policy["mood_topic_hard_filter"] is False  # 분위기 · 주제로 거르지 않음


# ---------- 상수 자체 (원본 없이도) ----------


def test_분위기_9개_주제_16개_extra_4개():
    assert len(MOODS) == 9 and len(TOPICS) == 16
    assert not any(o.extra for o in MOODS)
    assert [o.id for o in TOPICS if o.extra] == ["science_future", "crime_mystery", "magic_imagination", "literature_arts"]


def test_ID는_영어_소문자와_밑줄_서로_겹치지_않음():
    ids = [*MOOD_IDS, *TOPIC_IDS]
    assert all(re.fullmatch(r"[a-z]+(_[a-z]+)*", i) for i in ids)
    assert len(set(ids)) == len(ids) == len(OPTIONS_BY_ID) == 25
    assert len({o.label for o in (*MOODS, *TOPICS)}) == 25  # 표시 글자도 겹치지 않음


def test_label_of():
    assert label_of("warm_comforting") == "따뜻하고 위로되는"
    assert label_of("literature_arts") == "문학과 예술"


# ---------- 2) 요청 방식 세 가지 ----------


def _rec(client, **body):
    return client.post(URL, json=body)


def test_문장만(client):
    r = _rec(client, query="모험")
    assert r.status_code == 200 and len(r.json()["books"]) == 3


@pytest.mark.parametrize("preferences", [
    {"genres": ["로맨스"]},
    {"moods": ["warm_comforting"]},
    {"topics": ["science_future"]},  # extra 선택지 하나만
    {"genres": [], "moods": [], "topics": ["family"]},
])
def test_취향만(client, preferences):
    r = _rec(client, preferences=preferences)
    assert r.status_code == 200
    books = r.json()["books"]
    assert books and all(b["reason"] == DEFAULT_REASON_SURVEY for b in books)  # 빈 따옴표 '' 문장이 아님


def test_query_null과_칸_생략은_같음(client):
    prefs = {"moods": ["moving"]}
    assert _rec(client, query=None, preferences=prefs).json() == _rec(client, preferences=prefs).json()


def test_문장과_취향(client):
    r = _rec(client, query="모험", preferences={"genres": ["모험"], "moods": ["tense_immersive"], "topics": ["travel_adventure"]})
    assert r.status_code == 200
    assert all("'모험' 요청에 대한" in b["reason"] for b in r.json()["books"])


@pytest.mark.parametrize("body", [
    {},
    {"query": None},
    {"preferences": None},
    {"preferences": {}},
    {"preferences": {"genres": [], "moods": [], "topics": []}},
    {"top_k": 5, "genre": "8", "lib_codes": ["SAMPLE001"]},
    {"answers": [{"question_id": "mood", "choices": ["moving"]}]},  # 추가 질문 답은 "취향"으로 세지 않음
])
def test_문장도_취향도_없으면_422_위치는_query(client, body):
    r = client.post(URL, json=body)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list) and len(detail) == 1
    assert detail[0]["loc"] == ["body", "query"]  # FastAPI 기본 모양 그대로
    assert detail[0]["type"] == "value_error" and "검색 문장이나 취향을 하나 이상" in detail[0]["msg"]


@pytest.mark.parametrize("query", ["", "   ", "가" * 501])
def test_문장을_보냈으면_취향이_있어도_1에서_500자(client, query):
    """문장 칸을 보냈다면 규칙은 지금 그대로 (빈 글자 · 공백만 · 501자 → 422)"""
    assert _rec(client, query=query, preferences={"genres": ["로맨스"]}).status_code == 422


def test_설문_값이_틀리면_그_오류만(client):
    """설문 값이 틀려서 422 일 때 "문장이나 취향이 없다"는 오류를 덧붙이지 않는다"""
    r = _rec(client, preferences={"moods": ["따뜻하고 잔잔한"]})
    assert r.status_code == 422
    assert [d["loc"][:2] for d in r.json()["detail"]] == [["body", "preferences"]]


# ---------- 3) 경계값: 3개 OK, 4개 422 ----------


@pytest.mark.parametrize("key", ["genres", "moods", "topics"])
def test_묶음마다_3개는_통과_4개는_422(client, key):
    options = list(PREFERENCE_GROUPS[key].options)
    assert _rec(client, preferences={key: options[:3]}).status_code == 200
    assert _rec(client, preferences={key: options[:4]}).status_code == 422


def test_셋_합_1개면_통과(client):
    assert _rec(client, preferences={"topics": ["literature_arts"]}).status_code == 200


# ---------- 4) 취향 모델 요청 JSON 모양 ----------


class SpyRecommender:
    def __init__(self):
        self.contexts = []

    def recommend(self, db, query, genre, lib_codes, top_k, *, context=None):
        self.contexts.append(context)
        return []


def _taste_json(client, body) -> dict:
    """router 가 넘긴 context 로 취향 모델 요청을 만들어 본다 (ml_mock 이 하는 일과 같음)"""
    spy = SpyRecommender()
    app.dependency_overrides[get_recommender] = lambda: spy
    assert client.post(URL, json=body).status_code == 200
    ctx = spy.contexts[0]
    return build_taste_request(ctx.query, ctx.answers, ctx.preferences).to_json()


def test_요청_JSON_취향만(client):
    body = {"preferences": {"genres": ["SF", "로맨스"], "moods": ["mysterious_imaginative"], "topics": ["science_future"]}}
    assert _taste_json(client, body) == {
        "query": "",  # 문장이 없으면 빈 글자 ("취향 선택: …" 같은 만든 문장 없음)
        "genres": ["SF", "로맨스"],  # 보낸 순서 = 순위
        "moods": ["mysterious_imaginative"],  # ID 그대로
        "keywords": ["science_future"],  # 주제 → keywords 칸, ID 그대로
        "exclude_genres": [],
        "top_k": 50,
    }


def test_요청_JSON_문장만(client):
    assert _taste_json(client, {"query": "  비 오는 날 읽을 책  "}) == {
        "query": "비 오는 날 읽을 책", "genres": [], "moods": [], "keywords": [], "exclude_genres": [], "top_k": 50,
    }


def test_요청_JSON_문장_취향_추가질문(client):
    body = {
        "query": "재미있는 책",
        "answers": [{"question_id": "mood", "choices": ["bright_humorous"], "text": "비 오는 날"},
                    {"question_id": "theme", "choices": ["family", "growth_identity"]}],
        "preferences": {"moods": ["moving"], "topics": ["family"]},
    }
    assert _taste_json(client, body) == {
        "query": "재미있는 책 비 오는 날",  # 추가 질문 직접 입력은 지금처럼 query 뒤에
        "genres": [],
        "moods": ["moving", "bright_humorous"],
        "keywords": ["family", "growth_identity"],  # 중복(family) 제거, 순서 유지
        "exclude_genres": [],
        "top_k": 50,
    }


# ---------- 추가 질문 선택지 = 새 ID 목록 ----------


def test_추가_질문_선택지는_새_ID(client):
    r = client.post("/api/preferences/clarify", json={"query": "재미있는 책"}).json()
    assert r["question"]["options"] == list(MOOD_IDS)
    r = client.post("/api/preferences/clarify", json={
        "query": "재미있는 책", "answers": [{"question_id": "mood", "skipped": True}]}).json()
    assert r["question"]["options"] == list(TOPIC_IDS)  # extra 4개 포함 16개
