"""/api/recommend 의 선택 칸 answers · preferences 테스트 (L3 작업지시서 3-3)

- 선택 칸이 없으면 전과 같다 (같은 책 · 같은 순서 · 같은 점수 · 같은 이유)
- 답이 있으면 합친 문장으로 추천 → 점수가 바뀜, 이유는 원문
- 언어권 · 형식은 kdc 임시 규칙으로 거름 (literature_client: 테스트 DB에만 책 7권 추가)
- 검색 문장 · 답 · 설문은 로그에 남지 않음

보이지 않는 문자는 소스 파일에 그대로 넣지 않고 chr(코드 번호)로 만든다 (편집기 경고 방지).
"""
import logging

import pytest

from app.literature_rules import form_of, matches, region_of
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
    after = _rec(client, query="모험", answers=[_answer("mood", ["유쾌하고 가벼운"])]).json()["books"]
    assert [b["score"] for b in after] != [b["score"] for b in before]
    assert all("'모험' 요청에 대한" in b["reason"] for b in after)  # 합친 문장이 아니라 원문
    assert all("분위기" not in b["reason"] for b in after)


def test_답이_있어도_응답_모양은_그대로(client):
    r = _rec(client, query="모험", answers=[_answer("theme", ["가족"], text="고양이")])
    assert r.status_code == 200
    assert set(r.json()) == {"books"}
    assert set(r.json()["books"][0]) == {"isbn13", "title", "score", "reason", "holdings"}


# ---------- 합친 문장 규칙 ----------


def _a(**kw):
    return ClarifyAnswer(**{"question_id": "mood", **kw})


def test_합친_문장_없음():
    assert build_recommender_query("재미있는 책", []) == "재미있는 책"


def test_합친_문장_선택과_직접_입력():
    answers = [
        _a(choices=["유쾌하고 가벼운", "몰입감 있는"]),
        ClarifyAnswer(question_id="theme", choices=["가족"], text="고양이 이야기"),
    ]
    assert build_recommender_query("재미있는 책", answers) == (
        "재미있는 책 / 분위기: 유쾌하고 가벼운, 몰입감 있는 / 이야기: 가족, 고양이 이야기"
    )


def test_합친_문장_직접_입력만():
    assert build_recommender_query("책", [_a(text="  비 오는 날  ")]) == "책 / 분위기: 비 오는 날"


def test_합친_문장_건너뛴_답은_빠짐():
    answers = [_a(skipped=True), ClarifyAnswer(question_id="theme", choices=["가족"])]
    assert build_recommender_query("책", answers) == "책 / 이야기: 가족"


def test_합친_문장은_원문을_자르지_않음():
    long_query = "가" * 500
    merged = build_recommender_query(long_query, [_a(text="나" * 100)])
    assert merged.startswith(long_query)
    assert len(merged) > 500


def test_500자_문장_더하기_답도_요청은_성공(client):
    r = _rec(client, query="가" * 500, answers=[_answer("mood", text="나" * 100)])
    assert r.status_code == 200


# ---------- 언어권 · 형식 (테스트 DB에 책 7권 추가) ----------

KOREAN_NOVEL_SAMPLE = "9790000000001"  # mock_data: kdc 813
KOREAN_NOVEL_2 = "9790000000101"  # 813.6
KOREAN_POEM = "9790000000102"  # 811
KOREAN_ESSAY = "9790000000103"  # 814
KOREAN_FAIRY_TALE = "9790000000104"  # 813.8
JAPANESE_NOVEL = "9790000000105"  # 833
ENGLISH_NOVEL = "9790000000106"  # 843
OTHER_NOVEL = "9790000000107"  # 853


def _picked(client, top_k=50, **prefs):
    r = _rec(client, query="책", top_k=top_k, preferences=_prefs(**prefs))
    assert r.status_code == 200, r.text
    return set(_isbns(r))


def test_한국문학_소설은_한국_소설만(literature_client):
    assert _picked(literature_client, regions=["한국문학"], forms=["소설"]) == {KOREAN_NOVEL_SAMPLE, KOREAN_NOVEL_2}


def test_한국문학_일본문학은_둘_다(literature_client):
    picked = _picked(literature_client, regions=["한국문학", "일본문학"])
    assert picked == {KOREAN_NOVEL_SAMPLE, KOREAN_NOVEL_2, KOREAN_POEM, KOREAN_ESSAY, KOREAN_FAIRY_TALE, JAPANESE_NOVEL}


def test_한국문학_일본문학_소설(literature_client):
    picked = _picked(literature_client, regions=["한국문학", "일본문학"], forms=["소설"])
    assert picked == {KOREAN_NOVEL_SAMPLE, KOREAN_NOVEL_2, JAPANESE_NOVEL}


def test_동화는_소설이_아님(literature_client):
    assert KOREAN_FAIRY_TALE not in _picked(literature_client, forms=["소설"])
    assert _picked(literature_client, forms=["동화"]) == {KOREAN_FAIRY_TALE}


def test_시와_수필(literature_client):
    assert _picked(literature_client, forms=["시"]) == {KOREAN_POEM}
    assert _picked(literature_client, forms=["수필·에세이"]) == {KOREAN_ESSAY}
    assert _picked(literature_client, forms=["시", "수필·에세이"]) == {KOREAN_POEM, KOREAN_ESSAY}


def test_영미_기타_외국문학(literature_client):
    assert _picked(literature_client, regions=["영미문학"]) == {ENGLISH_NOVEL}
    assert _picked(literature_client, regions=["기타 외국문학"]) == {OTHER_NOVEL}


def test_형식만_고르면_문학_밖의_책은_빠짐(literature_client):
    picked = _picked(literature_client, forms=["소설"])
    assert "9790000000002" not in picked  # 440 자연과학
    assert "9790000000003" not in picked  # 911 역사


def test_맞는_책이_없으면_빈_결과(client):
    # [샘플] DB에는 일본문학이 없음
    r = _rec(client, query="책", preferences=_prefs(regions=["일본문학"]))
    assert r.status_code == 200
    assert r.json() == {"books": []}


def test_분위기_주제만_고르면_거르지_않음(literature_client):
    """이야기 유형 · 분위기 · 주제는 지금은 거르지 않는다 → 전체 추천과 같은 책들 (문장만 다름)"""
    all_books = set(_isbns(_rec(literature_client, query="책", top_k=50)))
    picked = _picked(literature_client, story_types=["성장"], moods=["위로와 공감"], topics=["가족"])
    assert picked == all_books
    assert "9790000000002" in picked  # 문학이 아닌 책도 남음


def test_거른_뒤_top_k_까지만_점수순(literature_client):
    r = _rec(literature_client, query="책", top_k=2, preferences=_prefs(regions=["한국문학"]))
    books = r.json()["books"]
    assert len(books) == 2
    assert books[0]["score"] >= books[1]["score"]
    # 2권 = "한국문학 전체를 점수순으로 줄 세운 앞 2권"
    full = _rec(literature_client, query="책", top_k=50, preferences=_prefs(regions=["한국문학"])).json()["books"]
    assert [b["isbn13"] for b in books] == [b["isbn13"] for b in full[:2]]


def test_설문과_도서관_필터를_같이(literature_client):
    # 추가한 책은 모두 SAMPLE001 소장. SAMPLE002 에는 한국 소설이 [샘플] 1권뿐
    r = _rec(literature_client, query="책", lib_codes=["SAMPLE002"], preferences=_prefs(regions=["한국문학"]))
    assert _isbns(r) == [KOREAN_NOVEL_SAMPLE]


def test_답과_설문을_같이_보내면_둘_다_적용(literature_client):
    """결정기록 L3 Q4: 합친 문장(점수) + 언어권·형식 거르기"""
    prefs = _prefs(regions=["한국문학"], forms=["소설"])
    only_prefs = _rec(literature_client, query="책", preferences=prefs).json()["books"]
    both = _rec(literature_client, query="책", preferences=prefs, answers=[_answer("mood", ["위로와 공감"])]).json()["books"]
    assert {b["isbn13"] for b in both} == {KOREAN_NOVEL_SAMPLE, KOREAN_NOVEL_2}  # 거르기 적용
    assert [b["score"] for b in both] != [b["score"] for b in only_prefs]  # 합친 문장 적용


def test_설문_문장이_query에_들어가도_검사는_그대로(client):
    q = "취향 선택: 한국문학, 소설, 성장, 따뜻하고 잔잔한"
    r = _rec(client, query=q, preferences=_prefs(regions=["한국문학"], forms=["소설"], story_types=["성장"], moods=["따뜻하고 잔잔한"], topics=[]))
    assert _isbns(r) == [KOREAN_NOVEL_SAMPLE]
    assert f"'{q}' 요청에 대한" in r.json()["books"][0]["reason"]


# ---------- kdc 임시 규칙 (함수) ----------


@pytest.mark.parametrize(
    "kdc, region, form",
    [
        ("811", "한국문학", "시"),
        ("813", "한국문학", "소설"),
        ("813.6", "한국문학", "소설"),
        ("813.8", "한국문학", "동화"),
        ("813.82", "한국문학", "동화"),
        ("814", "한국문학", "수필·에세이"),
        ("833", "일본문학", "소설"),
        ("843", "영미문학", "소설"),
        ("853", "기타 외국문학", "소설"),
        ("823", "기타 외국문학", "소설"),
        ("815", "한국문학", None),
        ("81", "한국문학", None),
        ("8", None, None),
        ("440", None, None),
        ("911", None, None),
        ("", None, None),
        (None, None, None),
    ],
)
def test_kdc_규칙(kdc, region, form):
    assert region_of(kdc) == region
    assert form_of(kdc) == form


def test_matches_묶음_안은_OR_묶음끼리는_AND():
    assert matches("813", ["한국문학", "일본문학"], [])
    assert matches("833", ["한국문학", "일본문학"], ["소설"])
    assert not matches("811", ["한국문학"], ["소설"])
    assert not matches("440", [], [])  # 문학만
    assert matches("811", [], [])


# ---------- 422: preferences ----------


@pytest.mark.parametrize(
    "preferences",
    [
        {},  # 아무것도 안 고름
        {"regions": [], "forms": [], "story_types": [], "moods": [], "topics": []},  # 전부 빈 목록
        {"genres": ["소설"]},  # 모르는 묶음
        {"regions": ["한국문학"], "length": ["짧은"]},  # 모르는 묶음이 섞임
        {"regions": ["중국문학"]},  # 목록 밖 값
        {"forms": ["소설", "소설"]},  # 중복
        {"moods": ["가족"]},  # 다른 묶음의 값
        {"regions": "한국문학"},  # 목록이 아님
        {"regions": [1]},
        "한국문학",
    ],
)
def test_preferences_규칙_위반_422(client, preferences):
    assert _rec(client, query="책", preferences=preferences).status_code == 422


def test_묶음_칸을_생략하면_빈_목록(client):
    assert _rec(client, query="책", preferences={"topics": ["가족"]}).status_code == 200


def test_모든_선택지를_다_골라도_통과(client):
    from app.preferences import PREFERENCE_GROUPS

    everything = {key: list(group.options) for key, group in PREFERENCE_GROUPS.items()}
    assert _rec(client, query="책", preferences=everything).status_code == 200


# ---------- 422: answers (clarify 와 같은 규칙) ----------


@pytest.mark.parametrize(
    "answers",
    [
        [_answer("mood", skipped=True)] * 3,
        [_answer("mood", ["위로와 공감"]), _answer("mood", skipped=True)],
        [_answer("genre", skipped=True)],
        [_answer("mood", ["가족"])],
        [_answer("mood", text="가" * 101)],
        [_answer("mood", text="줄" + NEWLINE + "바꿈")],
        [_answer("mood")],
        [_answer("mood", ["위로와 공감"], skipped=True)],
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
        _rec(client, query=secret_query, answers=[_answer("mood", ["위로와 공감"], text=secret_text)],
             preferences=_prefs(regions=["한국문학"], moods=["몰입감 있는"]))
        # 422 가 나는 요청도 로그에 값을 남기지 않음
        _rec(client, query=secret_query, preferences={"regions": ["로그확인용틀린값"]})
    for value in (secret_query, secret_text, "위로와 공감", "몰입감 있는", "로그확인용틀린값"):
        assert value not in caplog.text
