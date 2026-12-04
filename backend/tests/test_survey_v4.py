"""L8 2단계: 취향 버튼 30개 + 표준 태그 200개 + 추천 요청 규칙 (작업지시서 0-1 · 0-2 · 0-4)

L6 test_survey_v3.py(설문 JSON 대조)를 바꾼 파일 (작업지시서 L8 1장 허락분: "설문 JSON 대조 → CSV 대조")
1) 코드 상수(app/preferences.py · app/standard_tags.py)가 PM 원본 CSV 와 같은지 — 원본이 없으면 이 묶음만 건너뜀
   원본 위치: 환경변수 READABLE_V4_DIR (없으면 C:\\dev\\v4) · READABLE_V5_DIR (없으면 C:\\dev\\v5)
2) 추천 요청: 문장만 / 취향만 / 문장 + 취향, 둘 다 없으면 422
3) 경계값: 질문마다 3개 OK · 4개 422, 옛 값 422
4) 취향 모델 요청 JSON 모양: query 없으면 "", 버튼 ID 그대로, 만든 문장 없음
"""
import csv
import hashlib
import io
import os
import re
from pathlib import Path

import pytest

from app.main import app
from app.preferences import (
    BUTTONS_BY_ID,
    GENRE_BUTTONS,
    GENRE_IDS,
    MATERIAL_BUTTONS,
    MATERIAL_IDS,
    PREFERENCE_GROUPS,
    STORY_BUTTONS,
    STORY_IDS,
    label_of,
)
from app.recommender import get_recommender
from app.standard_tags import STANDARD_TAGS, TAGS_BY_ID
from app.taste_model import build_taste_request

URL = "/api/recommend"
V4_DIR = Path(os.environ.get("READABLE_V4_DIR", r"C:\dev\v4"))
V5_DIR = Path(os.environ.get("READABLE_V5_DIR", r"C:\dev\v5"))
BUTTONS_PATH = V4_DIR / "읽어볼래_취향버튼_30.csv"
TAGS_PATH = V4_DIR / "읽어볼래_표준태그_200.csv"
MAPPING_PATH = V5_DIR / "tag_button_mapping.csv"
# L8 1단계에서 확인한 값 (v4 두 파일은 작업지시서에 값이 없어 1단계 보고 값으로 고정, mapping 은 작업지시서 표)
BUTTONS_SHA256 = "4e41d3f1abad635fd2120bab4b1391f5e84fc95b3d78d1de84c5fe2f4963ec5b"
TAGS_SHA256 = "287cd1541ca4a9631b6115397e9cd7742b3eaecb43bc486be901f0fed9af2259"
MAPPING_SHA256 = "060c7aa92c5883e601d2739efdd360a065da1ccff9b6318662efd23f23458fea"
DEFAULT_REASON_SURVEY = "[샘플] 고른 취향에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"
# 원본 CSV 의 question 값 → API 칸
QUESTION_TO_KEY = {"질문1. 장르": "genres", "질문2. 스토리": "moods", "질문3. 소재": "topics"}
BUTTONS_OF = {"genres": GENRE_BUTTONS, "moods": STORY_BUTTONS, "topics": MATERIAL_BUTTONS}
# L8.1 허락분(12/04): PM 12/04 표시명 변경 — 원본 CSV 는 옛 글자 그대로라서 이 버튼만 (옛 글자 → 새 글자)로 바꿔 비교
#   원본이 정확히 옛 글자일 때만 바꿈 → 나머지 줄은 지금처럼 한 글자까지 비교. PM 이 원본을 고치면 SHA 테스트가 먼저 알려 줌 → 이 줄을 지움
PM_LABEL_CHANGES = {"SB02": ("사랑·연애", "만남·연애·이별")}


def pm_label(button_id: str, csv_label: str) -> str:
    """원본 CSV 의 버튼 글자 → 지금 써야 할 글자 (PM_LABEL_CHANGES 예외만 바꿈)"""
    old, new = PM_LABEL_CHANGES.get(button_id, (None, None))
    return new if csv_label == old else csv_label


def _pipe(value: str) -> tuple[str, ...]:
    """원본의 "|" 로 나눈 글자 → 목록 (빈 글자면 빈 목록)"""
    return tuple(v for v in value.split("|") if v)


def _read(path: Path) -> tuple[str, list[dict[str, str]]]:
    """(SHA-256, 줄 목록). UTF-8 BOM 은 csv 가 읽기 전에 뗀다"""
    raw = path.read_bytes()
    return hashlib.sha256(raw).hexdigest(), list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


# ---------- 1) 원본 CSV 대조 (파일이 없으면 건너뜀) ----------

needs_v4 = pytest.mark.skipif(not (BUTTONS_PATH.exists() and TAGS_PATH.exists()),
                              reason="원본 버튼 · 태그 CSV 가 없음 (저장소 밖 데이터)")
needs_mapping = pytest.mark.skipif(not MAPPING_PATH.exists(), reason="원본 tag_button_mapping.csv 가 없음 (저장소 밖 데이터)")


@pytest.fixture(scope="module")
def buttons_csv():
    return _read(BUTTONS_PATH)


@pytest.fixture(scope="module")
def tags_csv():
    return _read(TAGS_PATH)


@needs_v4
def test_원본_파일은_확인한_판(buttons_csv, tags_csv):
    assert buttons_csv[0] == BUTTONS_SHA256
    assert tags_csv[0] == TAGS_SHA256
    assert len(buttons_csv[1]) == 30 and len(tags_csv[1]) == 200


@needs_v4
@pytest.mark.parametrize("question, key", list(QUESTION_TO_KEY.items()))
def test_버튼_상수가_원본과_같음(buttons_csv, question, key):
    """질문별 ID · 화면 글자 · 순서(display_order) · 붙은 태그 ID 가 한 글자도 다르지 않다"""
    rows = sorted((r for r in buttons_csv[1] if r["question"] == question), key=lambda r: int(r["display_order"]))
    assert [int(r["display_order"]) for r in rows] == list(range(1, len(rows) + 1))  # 빠진 번호 없음
    # L8.1 허락분(12/04): 글자는 pm_label 로 (SB02 표시명 변경 예외)
    assert [(r["button_id"], pm_label(r["button_id"], r["button_label"]), _pipe(r["tag_ids_pipe"])) for r in rows] == [
        (b.id, b.label, tuple(t.id for t in b.tags)) for b in BUTTONS_OF[key]
    ]
    assert all(int(r["tag_count"]) == len(_pipe(r["tag_ids_pipe"])) for r in rows)


@needs_v4
def test_원본에_모르는_질문이_없음(buttons_csv):
    assert {r["question"] for r in buttons_csv[1]} == set(QUESTION_TO_KEY)


@needs_v4
def test_질문별_개수_규칙이_원본과_같음(buttons_csv):
    """원본 min/max_per_question (모든 줄 0/3) = 서버 규칙 (질문마다 0~3개)"""
    for r in buttons_csv[1]:
        group = PREFERENCE_GROUPS[QUESTION_TO_KEY[r["question"]]]
        assert (int(r["min_per_question"]), int(r["max_per_question"])) == (0, group.max_count), r["button_id"]


@needs_v4
def test_태그_상수가_원본과_같음(tags_csv):
    """태그 200개: ID · 버튼 · 대표 이름 · 해시태그 · 다른 말 두 가지 · 순서가 원본과 같다"""
    assert [(r["tag_id"], r["button_id"], r["canonical_tag"], r["display_hashtag"],
             _pipe(r["query_aliases_pipe"]), _pipe(r["book_aliases_pipe"])) for r in tags_csv[1]] == [
        (t.id, t.button_id, t.canonical, t.hashtag, t.query_aliases, t.book_aliases) for t in STANDARD_TAGS
    ]


@needs_v4
def test_태그의_버튼_글자도_원본_버튼과_같음(tags_csv):
    """태그 CSV 의 button_label 칸도 버튼 상수의 글자와 같다 (두 원본 파일이 서로 맞는지)"""
    # L8.1 허락분(12/04): 글자는 pm_label 로 (SB02 표시명 변경 예외)
    assert all(pm_label(r["button_id"], r["button_label"]) == BUTTONS_BY_ID[r["button_id"]].label for r in tags_csv[1])


@needs_mapping
def test_tag_button_mapping_190개는_태그_사전과_모두_일치():
    """작업지시서 0-5: v5 mapping(실제 쓰인 태그 190개)의 tag → button 연결이 태그 사전과 같다"""
    sha, rows = _read(MAPPING_PATH)
    assert sha == MAPPING_SHA256 and len(rows) == 190
    for r in rows:
        tag = TAGS_BY_ID[r["tag_id"]]
        assert (r["button_id"], r["canonical_tag"]) == (tag.button_id, tag.canonical), r["tag_id"]


# ---------- 상수 자체 (원본 없이도) ----------


def test_장르_7개_스토리_11개_소재_12개():
    assert (len(GENRE_IDS), len(STORY_IDS), len(MATERIAL_IDS)) == (7, 11, 12)
    assert [PREFERENCE_GROUPS[k].options for k in ("genres", "moods", "topics")] == [GENRE_IDS, STORY_IDS, MATERIAL_IDS]
    assert [PREFERENCE_GROUPS[k].title for k in ("genres", "moods", "topics")] == ["장르", "스토리", "소재"]
    assert all(group.max_count == 3 for group in PREFERENCE_GROUPS.values())


def test_ID_형식_번호_순서_서로_겹치지_않음():
    for prefix, ids in (("GB", GENRE_IDS), ("SB", STORY_IDS), ("MB", MATERIAL_IDS)):
        assert list(ids) == [f"{prefix}{n:02d}" for n in range(1, len(ids) + 1)]
    all_ids = [*GENRE_IDS, *STORY_IDS, *MATERIAL_IDS]
    assert len(set(all_ids)) == len(all_ids) == len(BUTTONS_BY_ID) == 30


def test_질문끼리_같은_글자_없음():
    """질문 안에서도, 질문끼리도 글자가 겹치지 않는다
    L8.1 허락분(12/04): 전에는 "사랑·연애"(SB02 · MB01)만 같았는데, PM 요청으로 SB02 표시명이 바뀌어 겹침이 없어짐
    """
    for buttons in BUTTONS_OF.values():
        assert len({b.label for b in buttons}) == len(buttons)
    labels = [b.label for b in BUTTONS_BY_ID.values()]
    duplicated = {label for label in labels if labels.count(label) > 1}
    assert duplicated == set()
    assert BUTTONS_BY_ID["SB02"].label == "만남·연애·이별"
    assert [b.id for b in BUTTONS_BY_ID.values() if b.label == "사랑·연애"] == ["MB01"]  # 소재 쪽은 그대로


def test_가운뎃점은_모두_U00B7():
    """비슷하게 생긴 다른 점(한글 아래아 ㆍ, 일본어 ・, 글머리 •, 하이픈 점 ‧)이 섞이지 않음"""
    labels = [b.label for b in BUTTONS_BY_ID.values()]
    assert sum(chr(0x00B7) in label for label in labels) >= 20
    assert not any(chr(code) in label for label in labels for code in (0x318D, 0x30FB, 0x2022, 0x2027))


def test_태그_200개_모두_버튼에_붙어_있음():
    assert len(STANDARD_TAGS) == len(TAGS_BY_ID) == 200
    assert {t.button_id for t in STANDARD_TAGS} == set(BUTTONS_BY_ID)  # 태그 없는 버튼 없음
    assert sum(len(b.tags) for b in BUTTONS_BY_ID.values()) == 200
    assert all(re.fullmatch(r"[GSM][0-9]{3}", t.id) and t.id[0] == t.button_id[0] for t in STANDARD_TAGS)


def test_버튼_단어는_태그의_대표_이름과_다른_말():
    words = BUTTONS_BY_ID["SB07"].words()
    assert words[:3] == ("힐링", "힐링물", "마음이 편안해지는")  # 첫 태그 S046: 대표 이름 → query → (book 은 중복이라 빠짐)
    assert "따뜻한" in words and len(words) == len(set(words))  # 중복 없음
    assert BUTTONS_BY_ID["SB11"].words() == ("풍자", "풍자적", "풍자하는")


def test_label_of():
    assert label_of("GB03") == "판타지·SF"
    # L8.1 허락분(12/04): SB02 는 새 표시명, MB01 은 그대로
    assert label_of("SB02") == "만남·연애·이별"
    assert label_of("MB01") == "사랑·연애"
    assert label_of("MB12") == "기타 관심 소재"


# ---------- 2) 요청 방식 세 가지 ----------


def _rec(client, **body):
    return client.post(URL, json=body)


def test_문장만(client):
    r = _rec(client, query="모험")
    assert r.status_code == 200 and len(r.json()["books"]) == 3


@pytest.mark.parametrize("preferences", [
    {"genres": ["GB01"]},
    {"moods": ["SB07"]},
    {"topics": ["MB12"]},
    {"genres": [], "moods": [], "topics": ["MB02"]},
])
def test_취향만(client, preferences):
    r = _rec(client, preferences=preferences)
    assert r.status_code == 200
    books = r.json()["books"]
    assert books and all(b["reason"] == DEFAULT_REASON_SURVEY for b in books)  # 빈 따옴표 '' 문장이 아님


def test_query_null과_칸_생략은_같음(client):
    prefs = {"moods": ["SB09"]}
    assert _rec(client, query=None, preferences=prefs).json() == _rec(client, preferences=prefs).json()


def test_문장과_취향(client):
    r = _rec(client, query="모험", preferences={"genres": ["GB03"], "moods": ["SB05"], "topics": ["MB06"]})
    assert r.status_code == 200
    assert all("'모험' 요청에 대한" in b["reason"] for b in r.json()["books"])


@pytest.mark.parametrize("body", [
    {},
    {"query": None},
    {"preferences": None},
    {"preferences": {}},
    {"preferences": {"genres": [], "moods": [], "topics": []}},
    {"top_k": 5, "genre": "8", "lib_codes": ["SAMPLE001"]},
    {"answers": [{"question_id": "mood", "choices": ["SB09"]}]},  # 추가 질문 답은 "취향"으로 세지 않음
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
    assert _rec(client, query=query, preferences={"genres": ["GB01"]}).status_code == 422


def test_설문_값이_틀리면_그_오류만(client):
    """설문 값이 틀려서 422 일 때 "문장이나 취향이 없다"는 오류를 덧붙이지 않는다 (옛 분위기 ID)"""
    r = _rec(client, preferences={"moods": ["warm_comforting"]})
    assert r.status_code == 422
    assert [d["loc"][:2] for d in r.json()["detail"]] == [["body", "preferences"]]


# ---------- 3) 경계값: 3개 OK, 4개 422 ----------


@pytest.mark.parametrize("key", ["genres", "moods", "topics"])
def test_묶음마다_3개는_통과_4개는_422(client, key):
    options = list(PREFERENCE_GROUPS[key].options)
    assert _rec(client, preferences={key: options[:3]}).status_code == 200
    assert _rec(client, preferences={key: options[:4]}).status_code == 422


def test_셋_합_1개면_통과(client):
    assert _rec(client, preferences={"topics": ["MB12"]}).status_code == 200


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
    body = {"preferences": {"genres": ["GB03", "GB01"], "moods": ["SB05"], "topics": ["MB07"]}}
    assert _taste_json(client, body) == {
        "query": "",  # 문장이 없으면 빈 글자 ("취향 선택: …" 같은 만든 문장 없음)
        "genres": ["GB03", "GB01"],  # 보낸 순서 = 순위, 버튼 ID 그대로
        "moods": ["SB05"],  # 스토리 버튼 ID 그대로
        "topics": ["MB07"],  # 소재 → topics 칸(L9.2: keywords 에서 이름만 바뀜), 버튼 ID 그대로
        "exclude_isbns": [],
        "top_k": 50,
    }


def test_요청_JSON_문장만(client):
    assert _taste_json(client, {"query": "  비 오는 날 읽을 책  "}) == {
        "query": "비 오는 날 읽을 책", "genres": [], "moods": [], "topics": [], "exclude_isbns": [], "top_k": 50,
    }


def test_요청_JSON_문장_취향_추가질문(client):
    body = {
        "query": "재미있는 책",
        "answers": [{"question_id": "mood", "choices": ["SB08"], "text": "비 오는 날"},
                    {"question_id": "theme", "choices": ["MB02", "MB03"]}],
        "preferences": {"moods": ["SB09"], "topics": ["MB02"]},
    }
    assert _taste_json(client, body) == {
        "query": "재미있는 책 비 오는 날",  # 추가 질문 직접 입력은 지금처럼 query 뒤에
        "genres": [],
        "moods": ["SB09", "SB08"],
        "topics": ["MB02", "MB03"],  # 중복(MB02) 제거, 순서 유지
        "exclude_isbns": [],
        "top_k": 50,
    }


def test_사랑_연애_두_버튼은_다른_칸으로_감(client):
    """질문 2 · 3 의 "사랑·연애"는 글자가 같아도 ID 가 달라서 서로 다른 칸으로 간다"""
    body = {"preferences": {"moods": ["SB02"], "topics": ["MB01"]}}
    taste = _taste_json(client, body)
    assert (taste["moods"], taste["topics"]) == (["SB02"], ["MB01"])


# ---------- 추가 질문 선택지 = 버튼 ID 목록 ----------


def test_추가_질문_선택지는_스토리_소재_버튼(client):
    r = client.post("/api/preferences/clarify", json={"query": "재미있는 책"}).json()
    assert r["question"]["options"] == list(STORY_IDS)  # 11개
    r = client.post("/api/preferences/clarify", json={
        "query": "재미있는 책", "answers": [{"question_id": "mood", "skipped": True}]}).json()
    assert r["question"]["options"] == list(MATERIAL_IDS)  # 12개
