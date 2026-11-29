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
from app.preferences import GENRES, PREFERENCE_GROUPS
from app.recommender import get_recommender
from app.routers.recommend import build_recommender_query
from app.schemas import ClarifyAnswer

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
    before = _rec(client, **base).json()
    assert _rec(client, **base, answers=[]).json() == before
    assert _rec(client, **base, preferences=None).json() == before
    assert _rec(client, **base, answers=[], preferences=None).json() == before


def test_건너뛴_답만_있으면_전과_같음(client):
    before = _rec(client, query="모험").json()
    after = _rec(client, query="모험", answers=[_answer("mood", skipped=True), _answer("theme", skipped=True)]).json()
    assert after == before


# ---------- 답이 있으면 결과가 바뀜 ----------


def test_답이_있으면_점수가_바뀌고_이유는_원문(client):
    before = _rec(client, query="모험").json()["books"]
    after = _rec(client, query="모험", answers=[_answer("mood", ["bright_humorous"])]).json()["books"]
    assert [b["score"] for b in after] != [b["score"] for b in before]
    assert all("'모험' 요청에 대한" in b["reason"] for b in after)  # 합친 문장이 아니라 원문
    assert all("분위기" not in b["reason"] for b in after)


def test_답이_있어도_응답_모양은_그대로(client):
    r = _rec(client, query="모험", answers=[_answer("theme", ["family"], text="고양이")])
    assert r.status_code == 200
    assert set(r.json()) == {"books"}
    assert set(r.json()["books"][0]) == {"isbn13", "title", "score", "reason", "holdings"}


# ---------- 합친 문장 규칙 ----------


def _a(**kw):
    return ClarifyAnswer(**{"question_id": "mood", **kw})


def test_합친_문장_없음():
    assert build_recommender_query("재미있는 책", []) == "재미있는 책"


def test_합친_문장_선택과_직접_입력():
    # L6: 답은 ID 로 받고, 추천기 안에서만 쓰는 합친 문장에는 화면 글자로 넣는다
    answers = [
        _a(choices=["bright_humorous", "tense_immersive"]),
        ClarifyAnswer(question_id="theme", choices=["family"], text="고양이 이야기"),
    ]
    assert build_recommender_query("재미있는 책", answers) == (
        "재미있는 책 / 분위기: 밝고 유쾌한, 긴장감 있고 몰입되는 / 이야기: 가족과 부모·자녀, 고양이 이야기"
    )


def test_합친_문장_직접_입력만():
    assert build_recommender_query("책", [_a(text="  비 오는 날  ")]) == "책 / 분위기: 비 오는 날"


def test_합친_문장_건너뛴_답은_빠짐():
    answers = [_a(skipped=True), ClarifyAnswer(question_id="theme", choices=["family"])]
    assert build_recommender_query("책", answers) == "책 / 이야기: 가족과 부모·자녀"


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
PREFS = {"genres": ["성장·가족", "일상·힐링"], "moods": ["warm_comforting"], "topics": ["family"]}  # L6: ID


def test_설문을_보내도_mock_결과는_그대로(literature_client):
    """기본 mock 추천기는 설문을 쓰지 않는다 → 같은 문장이면 책 · 순서 · 점수 · 이유가 설문 없을 때와 같다"""
    for body in ({"query": "책", "top_k": 50}, {"query": "모험"}, {"query": "책", "top_k": 2}):
        before = _rec(literature_client, **body).json()
        after = _rec(literature_client, **body, preferences=PREFS)
        assert after.status_code == 200
        assert after.json() == before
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
                answers=[_answer("mood", ["warm_comforting"])]).json()["books"]
    assert {b["isbn13"] for b in both} == {b["isbn13"] for b in only_prefs}
    assert [b["score"] for b in both] != [b["score"] for b in only_prefs]


def test_설문_문장이_query에_들어가도_검사는_그대로(client):
    # L6: 화면은 더 이상 이런 문장을 만들지 않지만(6단계), 다른 프로그램이 보내도 보통 문장으로 받는다
    q = "취향 선택: 성장·가족, 따뜻하고 위로되는"
    r = _rec(client, query=q, preferences=_prefs(genres=["성장·가족"], moods=["warm_comforting"], topics=[]))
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
    ["시·희곡"],
    ["문학 비평·작법", "로맨스"],
    ["일상·힐링", "SF", "판타지·무협"],
    ["모험", "추리·스릴러", "로맨스"],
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
        {"genres": ["로맨스", "SF", "모험", "공포·호러"]},  # 장르 4개
        {"genres": list(GENRES)},  # 장르 14개 전부
        {"genres": ["로맨스", "로맨스"]},  # 장르 중복
        {"genres": ["판타지"]},  # 목록 밖 (옛 이야기 유형 이름)
        {"genres": ["판타지 · 무협"]},  # 목록 밖 (띄어쓰기가 다름)
        {"genres": ["문학비평·작법"]},  # 목록 밖 (가운데 띄어쓰기 빠짐)
        {"genres": ["판타지.무협"]},  # 목록 밖 (가운뎃점이 아님)
        {"genres": ["가족"]},  # 다른 묶음의 값
        {"genres": ["로맨스"], "regions": ["한국문학"]},  # 삭제한 묶음 (언어권)
        {"genres": ["로맨스"], "forms": ["소설"]},  # 삭제한 묶음 (형식)
        {"genres": ["로맨스"], "story_types": ["성장"]},  # 옛 이름
        {"genres": ["로맨스"], "length": ["짧은"]},  # 모르는 묶음이 섞임
        {"genres": ["로맨스"], "moods": ["family"]},  # 다른 묶음의 값 (주제 ID 를 분위기에)
        {"genres": ["로맨스"], "topics": ["warm_comforting"]},  # 다른 묶음의 값 (분위기 ID 를 주제에)
        {"genres": ["로맨스"], "moods": ["warm_comforting", "warm_comforting"]},  # 분위기 중복
        {"topics": ["family", "family"]},  # 주제 중복
        {"moods": ["따뜻하고 위로되는"]},  # L6: ID 가 아니라 화면 글자
        {"moods": ["따뜻하고 잔잔한"]},  # L6: 옛(L3~L5) 분위기 글자
        {"topics": ["가족"]},  # L6: 옛 주제 글자
        {"moods": ["Warm_Comforting"]},  # L6: 대소문자가 다름
        {"moods": ["warm_comforting", "moving", "romantic", "dark_heavy"]},  # L6: 분위기 4개
        {"topics": ["family", "history", "love_romance", "science_future"]},  # L6: 주제 4개
        {"genres": "로맨스"},  # 목록이 아님
        {"genres": [1]},
        "로맨스",
    ],
)
def test_preferences_규칙_위반_422(client, preferences):
    assert _rec(client, query="책", preferences=preferences).status_code == 422


@pytest.mark.parametrize(
    "preferences",
    [
        {},  # 아무것도 안 고름 (문장이 있으니 통과)
        {"genres": [], "moods": [], "topics": []},  # 전부 빈 목록
        {"genres": [], "moods": ["warm_comforting"], "topics": ["family"]},  # 장르 없이 분위기 · 주제만
        {"moods": ["warm_comforting"]},  # 장르 칸 생략
    ],
)
def test_L6_장르_없이도_통과(client, preferences):
    """L6 허락분(작업지시서 2장): 장르 0~3개. 예전에는 422 였던 값 (test_preferences_규칙_위반_422 에서 옮김)"""
    assert _rec(client, query="책", preferences=preferences).status_code == 200


@pytest.mark.parametrize("count", [0, 1, 2, 3])
def test_장르_0개에서_3개는_통과(client, count):
    """L6 허락분: 예전 이름 test_장르_1개에서_3개는_통과 (0개 추가)"""
    assert _rec(client, query="책", preferences={"genres": list(GENRES[:count])}).status_code == 200


def test_장르_14개는_글자_그대로_하나씩_통과(client):
    assert len(GENRES) == 14 and len(set(GENRES)) == 14
    assert "문학 비평" + chr(0x00B7) + "작법" in GENRES  # 가운뎃점 U+00B7 + 띄어쓰기 1칸
    # 비슷하게 생긴 다른 점(한글 아래아 ㆍ, 일본어 ・, 글머리 •, 하이픈 점 ‧)이 섞이지 않음
    assert not any(chr(code) in g for g in GENRES for code in (0x318D, 0x30FB, 0x2022, 0x2027))
    for genre in GENRES:
        assert _rec(client, query="책", preferences={"genres": [genre]}).status_code == 200, genre


def test_묶음_칸을_생략하면_빈_목록(client):
    assert _rec(client, query="책", preferences={"genres": ["로맨스"]}).status_code == 200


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
    """
    for prefs, expected, sent in (
        ({"genres": ["로맨스", "SF", "모험", "공포·호러"]}, "세부 장르는 3개까지", ["공포·호러", "로맨스"]),
        ({"moods": ["warm_comforting", "moving", "romantic", "dark_heavy"]}, "글의 분위기는 3개까지",
         ["warm_comforting", "dark_heavy"]),
        ({"topics": ["family", "history", "love_romance", "nature_animals"]}, "관심 주제는 3개까지",
         ["family", "nature_animals"]),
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
        [_answer("mood", ["warm_comforting"]), _answer("mood", skipped=True)],
        [_answer("genre", skipped=True)],
        [_answer("mood", ["family"])],
        [_answer("mood", ["위로와 공감"])],  # L6: 옛 선택지 글자
        [_answer("mood", text="가" * 101)],
        [_answer("mood", text="줄" + NEWLINE + "바꿈")],
        [_answer("mood")],
        [_answer("mood", ["warm_comforting"], skipped=True)],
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
        ok = _rec(client, query=secret_query, answers=[_answer("mood", ["warm_comforting"], text=secret_text)],
                  preferences=_prefs(genres=["사회·심리"], moods=["tense_immersive"]))
        assert ok.status_code == 200  # L6: 값이 옛 글자라 422 로 끝나는 일이 없게 (끝까지 처리된 요청의 로그를 봄)
        # 422 가 나는 요청도 로그에 값을 남기지 않음
        _rec(client, query=secret_query, preferences={"genres": ["로그확인용틀린값"]})
    for value in (secret_query, secret_text, "warm_comforting", "따뜻하고 위로되는", "tense_immersive",
                  "긴장감 있고 몰입되는", "사회·심리", "로그확인용틀린값"):
        assert value not in caplog.text
