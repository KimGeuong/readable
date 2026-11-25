"""L4 3단계: 취향 모델 약속 · 가짜 취향 모델(MockTasteModel) · 모델 출력 검사(check_taste_output) 테스트

[샘플] DB (conftest db 픽스처): 후보가 되는 책은 1번(813 「바다로 간 고양이」 · 바다·고양이·모험) · 2번(440) · 3번(911 역사책)
4번은 인기 목록, 5번은 소장 없음 → 후보가 아님
"""
import logging

import pytest

from app.models import Book, Holding
from app.taste_model import (
    MAX_CANDIDATES,
    MOCK_KEYWORDS,
    MockTasteModel,
    TasteItem,
    TasteRequest,
    TasteResponse,
    asked_words,
    base_taste_score,
    check_taste_output,
)

B1, B2, B3, B4, B5 = (f"979000000000{i}" for i in range(1, 6))
model = MockTasteModel()


def add_book(db, isbn13, *, kdc="813", title="[샘플] 테스트 책", description="", lib="SAMPLE001"):
    db.add(Book(isbn13=isbn13, title=title, kdc=kdc, description=description))
    db.flush()
    db.add(Holding(lib_code=lib, isbn13=isbn13))
    db.commit()


def run(db, query="책", **kwargs) -> TasteResponse:
    return model.candidates(db, TasteRequest(query=query, **kwargs))


def by_isbn(response: TasteResponse) -> dict[str, TasteItem]:
    return {item.isbn13: item for item in response.items}


def answer(question_id="mood", choices=(), text=None, skipped=False) -> dict:
    return {"question_id": question_id, "choices": list(choices), "text": text, "skipped": skipped}


# ---------- 약속 · 기본 ----------


def test_응답_모양과_모델_버전(db):
    response = run(db)
    assert response.model_version == "mock-taste-0.1"
    assert isinstance(response.inference_ms, int) and response.inference_ms >= 0
    for item in response.items:
        assert isinstance(item.isbn13, str) and 0 <= item.taste_score <= 1 and isinstance(item.keywords, list)


def test_같은_입력이면_항상_같은_결과(db):
    request = TasteRequest(query="바다 모험", answers=[answer(choices=["따뜻하고 잔잔한"])],
                           preferences={"moods": ["위로와 공감"]})
    first, second = model.candidates(db, request), model.candidates(db, request)
    assert first.items == second.items


def test_원문이_다르면_기본_점수가_달라질_수_있다():
    scores = {round(base_taste_score(q, B1), 4) for q in ["a", "b", "c", "d", "e", "f"]}
    assert len(scores) > 1


def test_후보는_소장_인기제외_장르_도서관_규칙(db):
    assert set(by_isbn(run(db))) == {B1, B2, B3}  # 4번(인기) · 5번(소장 없음) 빠짐
    assert set(by_isbn(run(db, genre="역사"))) == {B3}
    assert set(by_isbn(run(db, lib_codes=["SAMPLE002"]))) == {B1, B3}
    assert run(db, genre="없는장르").items == []


def test_점수_높은_순_같으면_isbn_순(db):
    for i in range(10):
        add_book(db, f"979000000030{i}")
    items = run(db, query="정렬").items
    assert [(-i.taste_score, i.isbn13) for i in items] == sorted((-i.taste_score, i.isbn13) for i in items)


# ---------- 키워드 · 점수 ----------


def test_키워드는_사전_순서이고_책_제목_소개에_있는_것만(db):
    item = by_isbn(run(db, query="고양이랑 바다로 모험 가는 역사 이야기"))[B1]
    # 물어본 단어: 모험 · 바다 · 고양이 · 역사 → 1번 책 소개에 있는 것만, 사전 순서
    assert item.keywords == ["모험", "바다", "고양이"]


def test_키워드_없으면_기본_점수_030에서_070(db):
    for item in run(db, query="아무 단어 없음").items:
        assert item.keywords == []
        assert 0.30 <= item.taste_score <= 0.70
        assert item.taste_score == round(base_taste_score("아무 단어 없음", item.isbn13), 2)


def test_점수는_기본_더하기_키워드당_015(db):
    query = "고양이 바다"
    item = by_isbn(run(db, query=query))[B1]
    assert item.keywords == ["바다", "고양이"]
    assert item.taste_score == round(min(1.0, base_taste_score(query, B1) + 0.30), 2)


def test_점수는_최대_10_키워드는_최대_5개(db):
    words = MOCK_KEYWORDS[:8]
    add_book(db, "9790000000301", description=" ".join(words))
    item = by_isbn(run(db, query=" ".join(words)))["9790000000301"]
    assert item.keywords == list(words[:5])
    assert item.taste_score == 1.0


def test_건너뛰지_않은_답의_선택과_직접입력이_물어본_단어(db):
    request = TasteRequest(query="책", answers=[
        answer("mood", choices=["따뜻하고 잔잔한"]),
        answer("theme", text="고양이 이야기"),
    ])
    assert asked_words(request) == ["따뜻", "잔잔", "고양이"]


def test_건너뛴_답은_물어본_단어가_아님():
    request = TasteRequest(query="책", answers=[
        answer("mood", skipped=True),
        {"question_id": "theme", "choices": ["가족"], "text": "바다", "skipped": True},  # 이상한 값이 와도 건너뜀
    ])
    assert asked_words(request) == []


def test_설문의_이야기유형_분위기_주제가_물어본_단어_언어권_형식은_아님():
    request = TasteRequest(query="취향 선택", preferences={
        "regions": ["한국문학"], "forms": ["소설"],
        "story_types": ["판타지"], "moods": ["유쾌하고 가벼운"], "topics": ["희망과 꿈"],
    })
    assert asked_words(request) == ["판타지", "유쾌", "희망", "꿈"]


def test_기본_점수는_원문으로(db):
    """같은 원문이면 답이 달라도 키워드 없는 책의 점수는 같다 (원문 + isbn 해시)"""
    plain = by_isbn(run(db, query="책"))
    with_answer = by_isbn(run(db, query="책", answers=[answer(choices=["위로와 공감"])]))
    assert plain[B2].taste_score == with_answer[B2].taste_score


# ---------- 최대 50 ----------


def test_후보는_최대_50개(db):
    for i in range(60):
        add_book(db, f"97900000004{i:02d}")
    assert len(run(db).items) == MAX_CANDIDATES
    assert len(run(db, max_candidates=10).items) == 10
    assert len(run(db, max_candidates=999).items) == MAX_CANDIDATES  # 50보다 크게 달라고 해도 50


# ---------- 언어권 · 형식 거르기 ----------

LITERATURE = {
    "9790000000501": "813.6",  # 한국 소설
    "9790000000502": "811",  # 한국 시
    "9790000000503": "813.8",  # 한국 동화
    "9790000000504": "833",  # 일본 소설
    "9790000000505": "843",  # 영미 소설
}


@pytest.fixture
def lit_db(db):
    for isbn13, kdc in LITERATURE.items():
        add_book(db, isbn13, kdc=kdc)
    return db


@pytest.mark.parametrize("prefs,expected", [
    ({"regions": ["한국문학"], "forms": ["소설"]}, {"9790000000501", B1}),  # 1번(813)도 한국 소설
    ({"regions": ["일본문학"]}, {"9790000000504"}),
    ({"forms": ["시", "동화"]}, {"9790000000502", "9790000000503"}),
    ({"regions": ["영미문학"], "forms": ["시"]}, set()),
    ({"moods": ["위로와 공감"]}, set(LITERATURE) | {B1, B2, B3}),  # 언어권·형식이 없으면 거르지 않음
])
def test_언어권_형식_거르기(lit_db, prefs, expected):
    assert set(by_isbn(run(lit_db, preferences=prefs))) == expected


# ---------- 모델 출력 검사 ----------


def good(isbn13=B1, score=0.5, keywords=("가족",)) -> TasteItem:
    return TasteItem(isbn13, score, list(keywords))


def test_검사_정상_결과는_그대로(db):
    items = run(db, query="고양이 바다 역사").items
    assert check_taste_output(items) == items


@pytest.mark.parametrize("isbn13", ["979000000001", "97900000000011", "9.79E+12", "979000000000A",
                                    " 9790000000001", 9790000000001, None, "٩٧٩٠٠٠٠٠٠٠٠٠١"])
def test_검사_isbn이_13자리_숫자_글자가_아니면_버림(isbn13):
    assert check_taste_output([good(isbn13), good(B2)]) == [good(B2)]


@pytest.mark.parametrize("score", [-0.01, 1.01, "0.5", None, True, float("nan"), float("inf")])
def test_검사_점수가_숫자가_아니거나_0에서_1_밖이면_버림(score):
    assert check_taste_output([good(B1, score), good(B2)]) == [good(B2)]


@pytest.mark.parametrize("score", [0, 1, 0.0, 1.0])
def test_검사_점수_경계값은_통과(score):
    assert len(check_taste_output([good(B1, score)])) == 1


def test_검사_같은_isbn은_처음_것만():
    kept = check_taste_output([good(B1, 0.9), good(B2, 0.8), good(B1, 0.7)])
    assert [(i.isbn13, i.taste_score) for i in kept] == [(B1, 0.9), (B2, 0.8)]


def test_검사_50개_넘으면_앞_50개만():
    items = [good(f"9790000001{i:03d}", 0.5) for i in range(70)]
    kept = check_taste_output(items)
    assert [i.isbn13 for i in kept] == [i.isbn13 for i in items[:50]]


def test_검사_버린_줄은_50개_세기에서_빠짐():
    """버린 5줄 + 좋은 55줄 → 좋은 줄 앞 50개 (버린 줄 때문에 좋은 줄이 덜 남지 않음)"""
    goods = [good(f"9790000001{i:03d}", 0.5) for i in range(55)]
    kept = check_taste_output([good("bad", 0.5)] * 5 + goods)
    assert [i.isbn13 for i in kept] == [i.isbn13 for i in goods[:50]]


def test_검사_키워드는_문자열_20자이하_최대5개():
    item = TasteItem(B1, 0.5, ["가족", 3, None, "가" * 21, "", "우정", "사랑", "이별", "성장", "꿈"])
    assert check_taste_output([item])[0].keywords == ["가족", "우정", "사랑", "이별", "성장"]
    assert check_taste_output([TasteItem(B1, 0.5, "가족")])[0].keywords == []  # 목록이 아니면 빈 목록
    assert check_taste_output([TasteItem(B1, 0.5, None)])[0].keywords == []


def test_검사_로그에는_개수만(caplog):
    caplog.set_level(logging.WARNING, logger="app.taste_model")
    items = [good("9.79E+12", 0.5, ["비밀키워드"]), good(B1, 7.77), good(B2, 0.5, ["숨은단어"])]
    check_taste_output(items)

    text = caplog.text
    assert "버린 줄 2개" in text
    for value in ["9.79E+12", "7.77", B1, B2, "비밀키워드", "숨은단어"]:
        assert value not in text


def test_검사_문제없으면_로그_없음(caplog):
    caplog.set_level(logging.WARNING, logger="app.taste_model")
    check_taste_output([good(B1), good(B2)])
    assert caplog.records == []


def test_가짜_모델은_검색_문장을_로그에_남기지_않음(db, caplog):
    caplog.set_level(logging.DEBUG)
    run(db, query="아주비밀스러운문장", answers=[answer(text="숨긴직접입력")],
        preferences={"moods": ["위로와 공감"]})
    for value in ["아주비밀스러운문장", "숨긴직접입력", "위로와 공감"]:
        assert value not in caplog.text
