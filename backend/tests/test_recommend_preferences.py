"""/api/recommend 의 선택 칸 answers · preferences 테스트 (L3 작업지시서 3-3)

- 선택 칸이 없으면 전과 같다 (같은 책 · 같은 순서 · 같은 점수 · 같은 이유)
- 답이 있으면 합친 문장으로 추천 → 점수가 바뀜, 이유는 원문
- L5(11/26): 설문은 세부 장르(genres 1~3개, 순서 = 순위) · 분위기 · 주제 3묶음. 거르지 않고 추천기에 칸 그대로
  (언어권 · 형식 거르기는 삭제 → 그 테스트도 삭제, 보고에 목록)
- 검색 문장 · 답 · 설문은 로그에 남지 않음

보이지 않는 문자는 소스 파일에 그대로 넣지 않고 chr(코드 번호)로 만든다 (편집기 경고 방지).
"""
import logging

import pytest

from app.main import app
from app.preferences import GENRE_IDS, PREFERENCE_GROUPS
from app.recommender import get_recommender
from app.routers.recommend import build_recommender_query
from app.schemas import ClarifyAnswer
from tests.conftest import without_search_id

URL = "/api/recommend"
NEWLINE = chr(0x0A)


def _rec(client, **body):
    return client.post(URL, json=body)


def _isbns(r):
    return [b["isbn13"] for b in r.json()["books"]]


def _answer(question_id, choices=None, text=None, skipped=False):
    return {"question_id": question_id, "choices": choices or [], "text": text, "skipped": skipped}


def _prefs(**groups):
    return groups


# ---------- 선택 칸이 없으면 전과 같음 ----------


def test_모험_검색은_전과_같은_점수(client):
    """L0~L2 와 ui-check 가 확인해 온 [샘플] 값: 3권, 0.90 · 0.82 · 0.58"""
    r = _rec(client, query="모험")
    assert r.status_code == 200
    assert [b["score"] for b in r.json()["books"]] == [0.90, 0.82, 0.58]
    assert all(b["reason"] == "[샘플] '모험' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)" for b in r.json()["books"])


@pytest.mark.parametrize(
    "base",
    [
        {"query": "모험"},
        {"query": "아무거나", "top_k": 2},
        {"query": "소설", "genre": "문학"},
        {"query": "x", "lib_codes": ["SAMPLE002"]},
        {"query": "x", "genre": "없는장르"},
    ],
)
def test_빈_answers_와_preferences_null은_칸이_없는_것과_같음(client, base):
    # L11.1 허락분(12/02): search_id 는 매번 다른 무작위 값 → 있는지만 비교, 나머지 칸은 그대로
    before = without_search_id(_rec(client, **base).json())
    assert without_search_id(_rec(client, **base, answers=[]).json()) == before
    assert without_search_id(_rec(client, **base, preferences=None).json()) == before
    assert without_search_id(_rec(client, **base, answers=[], preferences=None).json()) == before


def test_건너뛴_답만_있으면_전과_같음(client):
    before = _rec(client, query="모험").json()
    after = _rec(client, query="모험", answers=[_answer("mood", skipped=True), _answer("theme", skipped=True)]).json()
    assert after == before


# ---------- 답이 있으면 결과가 바뀜 ----------


def test_답이_있으면_점수가_바뀌고_이유는_원문(client):
    before = _rec(client, query="모험").json()["books"]
    after = _rec(client, query="모험", answers=[_answer("mood", ["SB08"])]).json()["books"]
    assert [b["score"] for b in after] != [b["score"] for b in before]
    assert all("'모험' 요청에 대한" in b["reason"] for b in after)  # 합친 문장이 아니라 원문
    assert all("스토리" not in b["reason"] for b in after)  # L8: 질문 이름 "분위기" → "스토리"


def test_답이_있어도_응답_모양은_그대로(client):
    r = _rec(client, query="모험", answers=[_answer("theme", ["MB02"], text="고양이")])
    assert r.status_code == 200
    assert set(r.json()) == {"books", "search_id", "rounds_left"}  # L11.1 허락분(12/02): 끝에 칸 2개 추가만
    assert set(r.json()["books"][0]) == {"isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"}  # L9: hashtags · L9.1: cover_url · L9.3: reason_detail 추가


# ---------- 합친 문장 규칙 ----------


def _a(**kw):
    return ClarifyAnswer(**{"question_id": "mood", **kw})


def test_합친_문장_없음():
    assert build_recommender_query("재미있는 책", []) == "재미있는 책"


def test_합친_문장_선택과_직접_입력():
    # L6: 답은 ID 로 받고, 추천기 안에서만 쓰는 합친 문장에는 화면 글자로 넣는다
    # L8: 질문 이름 분위기 → 스토리, 이야기 → 소재 / 선택지는 버튼 ID
    answers = [
        _a(choices=["SB08", "SB10"]),
        ClarifyAnswer(question_id="theme", choices=["MB02"], text="고양이 이야기"),
    ]
    assert build_recommender_query("재미있는 책", answers) == (
        "재미있는 책 / 스토리: 즐겁고 설레는 분위기, 긴장감 있고 어두운 분위기 / 소재: 가족·인간관계, 고양이 이야기"
    )


def test_합친_문장_직접_입력만():
    assert build_recommender_query("책", [_a(text="  비 오는 날  ")]) == "책 / 스토리: 비 오는 날"


def test_합친_문장_건너뛴_답은_빠짐():
    answers = [_a(skipped=True), ClarifyAnswer(question_id="theme", choices=["MB02"])]
    assert build_recommender_query("책", answers) == "책 / 소재: 가족·인간관계"


def test_합친_문장은_원문을_자르지_않음():
    long_query = "가" * 500
    merged = build_recommender_query(long_query, [_a(text="나" * 100)])
    assert merged.startswith(long_query)
    assert len(merged) > 500


def test_500자_문장_더하기_답도_요청은_성공(client):
    r = _rec(client, query="가" * 500, answers=[_answer("mood", text="나" * 100)])
    assert r.status_code == 200


# ---------- 설문 (L5: 세부 장르 · 분위기 · 주제, 거르지 않음) ----------

KOREAN_NOVEL_SAMPLE = "9790000000001"  # mock_data: kdc 813
PREFS = {"genres": ["GB05", "GB06"], "moods": ["SB07"], "topics": ["MB02"]}  # L8: 버튼 ID


def test_설문을_보내도_mock_결과는_그대로(literature_client):
    """기본 mock 추천기는 설문을 쓰지 않는다 → 같은 문장이면 책 · 순서 · 점수 · 이유가 설문 없을 때와 같다"""
    for body in ({"query": "책", "top_k": 50}, {"query": "모험"}, {"query": "책", "top_k": 2}):
        before = without_search_id(_rec(literature_client, **body).json())  # L11.1 허락분(12/02)
        after = _rec(literature_client, **body, preferences=PREFS)
        assert after.status_code == 200
        assert without_search_id(after.json()) == before
    assert "9790000000002" in _isbns(_rec(literature_client, query="책", top_k=50, preferences=PREFS))  # 문학 밖 책도 남음


def test_설문과_도서관_필터를_같이(literature_client):
    # 도서관 필터는 설문과 상관없이 그대로 적용
    plain = _rec(literature_client, query="책", lib_codes=["SAMPLE002"]).json()
    with_prefs = _rec(literature_client, query="책", lib_codes=["SAMPLE002"], preferences=PREFS).json()
    assert with_prefs == plain
    assert KOREAN_NOVEL_SAMPLE in [b["isbn13"] for b in with_prefs["books"]]


def test_답과_설문을_같이_보내면_답은_점수에_반영(literature_client):
    """합친 문장(점수)은 답으로 바뀌고, 설문은 거르지 않으니 책 묶음은 그대로"""
    only_prefs = _rec(literature_client, query="책", top_k=50, preferences=PREFS).json()["books"]
    both = _rec(literature_client, query="책", top_k=50, preferences=PREFS,
                answers=[_answer("mood", ["SB07"])]).json()["books"]
    assert {b["isbn13"] for b in both} == {b["isbn13"] for b in only_prefs}
    assert [b["score"] for b in both] != [b["score"] for b in only_prefs]


def test_설문_문장이_query에_들어가도_검사는_그대로(client):
    # L6: 화면은 더 이상 이런 문장을 만들지 않지만(6단계), 다른 프로그램이 보내도 보통 문장으로 받는다
    q = "취향 선택: 일반 문학, 따뜻하고 편안한 분위기"
    r = _rec(client, query=q, preferences=_prefs(genres=["GB05"], moods=["SB07"], topics=[]))
    assert r.status_code == 200
    assert r.json()["books"]
    assert all(f"'{q}' 요청에 대한" in b["reason"] for b in r.json()["books"])


class SpyRecommender:
    """router 가 추천기에 넘긴 context 를 기록하는 추천기"""

    def __init__(self):
        self.contexts = []

    def recommend(self, db, query, genre, lib_codes, top_k, *, context=None):
        self.contexts.append(context)
        return []


@pytest.mark.parametrize("genres", [
    ["GB07"],
    ["GB05", "GB01"],
    ["GB04", "GB03", "GB06"],
    ["GB03", "GB02", "GB01"],
])
def test_장르_순서가_순위_그대로_추천기에_감(client, genres):
    spy = SpyRecommender()
    app.dependency_overrides[get_recommender] = lambda: spy
    r = _rec(client, query="취향 선택", preferences={"genres": genres})
    assert r.status_code == 200
    assert spy.contexts[0].preferences == {"genres": genres, "moods": [], "topics": []}  # 순서 그대로, 정렬 안 함


# ---------- 422: preferences ----------


@pytest.mark.parametrize(
    "preferences",
    [
        # L6 허락분: 장르 0개는 이제 통과 → 아래 test_L6_장르_없이도_통과 로 옮김
        #   ({} · 전부 빈 목록 · 장르 없이 분위기 · 주제만 · 장르 칸 생략)
        # L8 허락분: 값만 버튼 ID 로 바꿈 (같은 뜻). 옛 값(14장르 이름 · L6 분위기 · 주제 ID)은 이제 422
        {"genres": ["GB01", "GB03", "GB02", "GB04"]},  # 장르 4개
        {"genres": list(GENRE_IDS)},  # 장르 7개 전부
        {"genres": ["GB01", "GB01"]},  # 장르 중복
        {"genres": ["GB08"]},  # 목록 밖 (없는 번호)
        {"genres": ["GB01 "]},  # 목록 밖 (뒤에 띄어쓰기)
        {"genres": ["GB1"]},  # 목록 밖 (자리수가 다름)
        {"genres": ["gb01"]},  # 목록 밖 (대소문자가 다름)
        {"genres": ["MB02"]},  # 다른 묶음의 값
        {"genres": ["GB01"], "regions": ["한국문학"]},  # 삭제한 묶음 (언어권)
        {"genres": ["GB01"], "forms": ["소설"]},  # 삭제한 묶음 (형식)
        {"genres": ["GB01"], "story_types": ["성장"]},  # 옛 이름
        {"genres": ["GB01"], "length": ["짧은"]},  # 모르는 묶음이 섞임
        {"genres": ["GB01"], "moods": ["MB02"]},  # 다른 묶음의 값 (소재 ID 를 스토리에)
        {"genres": ["GB01"], "topics": ["SB07"]},  # 다른 묶음의 값 (스토리 ID 를 소재에)
        {"genres": ["GB01"], "moods": ["SB07", "SB07"]},  # 스토리 중복
        {"topics": ["MB02", "MB02"]},  # 소재 중복
        {"moods": ["따뜻하고 편안한 분위기"]},  # ID 가 아니라 화면 글자
        {"genres": ["로맨스"]},  # L8: 옛(L5~L7) 14장르 이름
        {"moods": ["warm_comforting"]},  # L8: 옛(L6~L7) 분위기 ID
        {"topics": ["family"]},  # L8: 옛(L6~L7) 주제 ID
        {"moods": ["SB01", "SB02", "SB03", "SB04"]},  # 스토리 4개
        {"topics": ["MB01", "MB02", "MB03", "MB04"]},  # 소재 4개
        {"genres": "GB01"},  # 목록이 아님
        {"genres": [1]},
        "GB01",
    ],
)
def test_preferences_규칙_위반_422(client, preferences):
    assert _rec(client, query="책", preferences=preferences).status_code == 422


@pytest.mark.parametrize(
    "preferences",
    [
        {},  # 아무것도 안 고름 (문장이 있으니 통과)
        {"genres": [], "moods": [], "topics": []},  # 전부 빈 목록
        {"genres": [], "moods": ["SB07"], "topics": ["MB02"]},  # 장르 없이 스토리 · 소재만
        {"moods": ["SB07"]},  # 장르 칸 생략
    ],
)
def test_L6_장르_없이도_통과(client, preferences):
    """L6 허락분(작업지시서 2장): 장르 0~3개. 예전에는 422 였던 값 (test_preferences_규칙_위반_422 에서 옮김)"""
    assert _rec(client, query="책", preferences=preferences).status_code == 200


@pytest.mark.parametrize("count", [0, 1, 2, 3])
def test_장르_0개에서_3개는_통과(client, count):
    """L6 허락분: 예전 이름 test_장르_1개에서_3개는_통과 (0개 추가)"""
    assert _rec(client, query="책", preferences={"genres": list(GENRE_IDS[:count])}).status_code == 200


def test_장르_7개는_ID_그대로_하나씩_통과(client):
    """L8 허락분: 예전 이름 test_장르_14개는_글자_그대로_하나씩_통과
    (장르는 이제 이름이 아니라 ID → 가운뎃점 글자 검사는 test_survey_v4.py 의 버튼 글자 검사로 옮김)
    """
    assert len(GENRE_IDS) == 7 and len(set(GENRE_IDS)) == 7
    for genre in GENRE_IDS:
        assert _rec(client, query="책", preferences={"genres": [genre]}).status_code == 200, genre


def test_묶음_칸을_생략하면_빈_목록(client):
    assert _rec(client, query="책", preferences={"genres": ["GB01"]}).status_code == 200


def test_모든_선택지를_다_골라도_통과(client):
    """L6 허락분: 묶음마다 최대 3개 → 모든 선택지를 3개씩 나눠 보내 하나도 빠짐없이 통과하는지 (예전: 분위기 · 주제 전부 한 번에)"""
    for key, group in PREFERENCE_GROUPS.items():
        options = list(group.options)
        for start in range(0, len(options), 3):
            chunk = options[start:start + 3]
            assert _rec(client, query="책", preferences={key: chunk}).status_code == 200, chunk
    three_each = {key: list(group.options[:3]) for key, group in PREFERENCE_GROUPS.items()}
    assert _rec(client, query="책", preferences=three_each).status_code == 200  # 셋 다 3개씩 (합 9개)


def test_장르_오류_메시지에_보낸_값이_없음(client):
    """422 메시지에 사용자가 보낸 값을 넣지 않는다 (pydantic 의 input 칸은 FastAPI 기본 동작이라 msg 만 확인)
    L6 허락분: 장르 0개는 이제 오류가 아니라서 그 줄을 "분위기 4개"로 바꿈
    L8 허락분: 값은 버튼 ID, 묶음 이름은 장르 · 스토리 · 소재 (input 칸은 지금처럼 둠, 결정기록 L8 ③)
    """
    for prefs, expected, sent in (
        ({"genres": ["GB01", "GB03", "GB02", "GB04"]}, "장르는 3개까지", ["GB01", "GB04"]),
        ({"moods": ["SB01", "SB02", "SB03", "SB04"]}, "스토리는 3개까지", ["SB01", "SB04"]),
        ({"topics": ["MB01", "MB02", "MB03", "MB04"]}, "소재는 3개까지", ["MB01", "MB04"]),
    ):
        r = _rec(client, query="책", preferences=prefs)
        assert r.status_code == 422
        msg = r.json()["detail"][0]["msg"]
        assert expected in msg
        assert not any(value in msg for value in sent)


# ---------- 422: answers (clarify 와 같은 규칙) ----------


@pytest.mark.parametrize(
    "answers",
    [
        [_answer("mood", skipped=True)] * 3,
        [_answer("mood", ["SB07"]), _answer("mood", skipped=True)],
        [_answer("genre", skipped=True)],
        [_answer("mood", ["MB02"])],  # L8: 소재 버튼을 스토리 질문에
        [_answer("mood", ["warm_comforting"])],  # L8: 옛(L6~L7) 선택지 ID
        [_answer("mood", text="가" * 101)],
        [_answer("mood", text="줄" + NEWLINE + "바꿈")],
        [_answer("mood")],
        [_answer("mood", ["SB07"], skipped=True)],
    ],
)
def test_answers_규칙_위반_422(client, answers):
    assert _rec(client, query="책", answers=answers).status_code == 422


def test_genre_칸은_계속_받음(client):
    r = _rec(client, query="모험", genre="8", answers=[], preferences=None)
    assert r.status_code == 200
    assert _isbns(r) == [KOREAN_NOVEL_SAMPLE]


# ---------- 로그에 검색 문장 · 답 · 설문이 남지 않음 ----------


def test_로그에_문장_답_설문이_없음(client, caplog):
    secret_query = "로그확인용검색문장xyz"
    secret_text = "로그확인용직접입력abc"
    with caplog.at_level(logging.DEBUG):
        client.post("/api/preferences/clarify", json={"query": secret_query, "answers": [_answer("mood", text=secret_text)]})
        ok = _rec(client, query=secret_query, answers=[_answer("mood", ["SB07"], text=secret_text)],
                  preferences=_prefs(genres=["GB04"], moods=["SB10"]))
        assert ok.status_code == 200  # L6: 값이 옛 글자라 422 로 끝나는 일이 없게 (끝까지 처리된 요청의 로그를 봄)
        # 422 가 나는 요청도 로그에 값을 남기지 않음
        _rec(client, query=secret_query, preferences={"genres": ["로그확인용틀린값"]})
    for value in (secret_query, secret_text, "SB07", "따뜻하고 편안한 분위기", "SB10",
                  "긴장감 있고 어두운 분위기", "GB04", "역사·시대물", "로그확인용틀린값"):
        assert value not in caplog.text
