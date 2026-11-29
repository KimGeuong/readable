"""취향 모델 약속 · 가짜 취향 모델(MockTasteModel) · 요청 만들기 · 응답 검사 테스트 (L4 3단계 → L5 3단계 노션 이름)

[샘플] DB (conftest db 픽스처): 후보가 되는 책은 1번(813 「바다로 간 고양이」 · 바다·고양이·모험) · 2번(440) · 3번(911 역사책)
4번은 인기 목록, 5번은 소장 없음 → 후보가 아님

L5: 응답 검사는 "하나라도 어기면 전체 거절"(TasteOutputError). 예전 "줄 단위로 버리기" 테스트는 같은 값으로 "전체 거절"을 확인한다.
"""
import copy
import logging

import pytest

from app.models import Book, Holding
from app.taste_model import (
    MAX_CANDIDATES,
    MOCK_KEYWORDS,
    MockTasteModel,
    TasteCandidate,
    TasteOutputError,
    TasteRequest,
    TasteResponse,
    asked_words,
    base_taste_score,
    build_taste_request,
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
    """가짜 모델 응답을 진짜 모델과 같은 검사에 통과시킨다"""
    return check_taste_output(model.candidates(db, TasteRequest(query=query, **kwargs)))


def by_isbn(response: TasteResponse) -> dict[str, TasteCandidate]:
    return {c.isbn13: c for c in response.candidates}


def answer(question_id="mood", choices=(), text=None, skipped=False) -> dict:
    return {"question_id": question_id, "choices": list(choices), "text": text, "skipped": skipped}


# ---------- 가짜 모델: 약속 · 기본 ----------


def test_가짜_모델_응답은_노션_7번_모양(db):
    raw = model.candidates(db, TasteRequest(query="책"))
    assert set(raw) == {"status", "model_version", "dataset_version", "candidate_count", "candidates"}
    assert "inference_ms" not in raw  # L5: 삭제 (시간은 백엔드가 직접 잰다)
    assert (raw["status"], raw["model_version"], raw["dataset_version"]) == ("success", "mock-taste-0.1", "mock")
    assert raw["candidate_count"] == len(raw["candidates"]) == 3
    for rank, c in enumerate(raw["candidates"], start=1):
        assert set(c) == {"isbn13", "preference_score", "rank", "matched_keywords"}
        assert c["rank"] == rank and isinstance(c["isbn13"], str) and 0 <= c["preference_score"] <= 1


def test_같은_입력이면_항상_같은_결과(db):
    request = build_taste_request("바다 모험", [answer(choices=["calm_lyrical"])], {"moods": ["warm_comforting"]})
    assert model.candidates(db, request) == model.candidates(db, request)


def test_원문이_다르면_기본_점수가_달라질_수_있다():
    scores = {round(base_taste_score(q, B1), 4) for q in ["a", "b", "c", "d", "e", "f"]}
    assert len(scores) > 1


def test_후보는_소장_인기제외만_장르_도서관은_요청에_없음(db):
    """L5: genre · 도서관은 AI에 보내지 않는다 → 가짜 모델은 소장 + 인기 제외로만 (추천기가 뒤에서 거름)"""
    assert set(by_isbn(run(db))) == {B1, B2, B3}  # 4번(인기) · 5번(소장 없음) 빠짐
    assert not hasattr(TasteRequest(query="책"), "genre") and not hasattr(TasteRequest(query="책"), "lib_codes")


def test_점수_높은_순_같으면_isbn_순_rank는_그_순서(db):
    for i in range(10):
        add_book(db, f"979000000030{i}")
    candidates = run(db, query="정렬").candidates
    keys = [(-c.preference_score, c.isbn13) for c in candidates]
    assert keys == sorted(keys)
    assert [c.rank for c in candidates] == list(range(1, len(candidates) + 1))


# ---------- 가짜 모델: 키워드 · 점수 ----------


def test_키워드는_사전_순서이고_책_제목_소개에_있는_것만(db):
    c = by_isbn(run(db, query="고양이랑 바다로 모험 가는 역사 이야기"))[B1]
    # 물어본 단어: 모험 · 바다 · 고양이 · 역사 → 1번 책 소개에 있는 것만, 사전 순서
    assert c.matched_keywords == ["모험", "바다", "고양이"]


def test_키워드_없으면_기본_점수_030에서_070(db):
    for c in run(db, query="아무 단어 없음").candidates:
        assert c.matched_keywords == []
        assert 0.30 <= c.preference_score <= 0.70
        assert c.preference_score == round(base_taste_score("아무 단어 없음", c.isbn13), 2)


def test_점수는_기본_더하기_키워드당_015(db):
    query = "고양이 바다"
    c = by_isbn(run(db, query=query))[B1]
    assert c.matched_keywords == ["바다", "고양이"]
    assert c.preference_score == round(min(1.0, base_taste_score(query, B1) + 0.30), 2)


def test_점수는_최대_10_키워드는_최대_5개(db):
    words = MOCK_KEYWORDS[:8]
    add_book(db, "9790000000301", description=" ".join(words))
    c = by_isbn(run(db, query=" ".join(words)))["9790000000301"]
    assert c.matched_keywords == list(words[:5])
    assert c.preference_score == 1.0


def test_건너뛰지_않은_답의_선택과_직접입력이_물어본_단어():
    # L6: 선택지는 ID 로 오고, 화면 글자 "따뜻하고 위로되는"에서 사전 단어를 찾는다 (사전 순서: 위로 → 따뜻)
    request = build_taste_request("책", [answer("mood", choices=["warm_comforting"]), answer("theme", text="고양이 이야기")])
    assert asked_words(request) == ["위로", "따뜻", "고양이"]


def test_건너뛴_답은_물어본_단어가_아님():
    request = build_taste_request("책", [
        answer("mood", skipped=True),
        {"question_id": "theme", "choices": ["family"], "text": "바다", "skipped": True},  # 이상한 값이 와도 건너뜀
    ])
    assert asked_words(request) == []


def test_설문의_장르_분위기_주제가_물어본_단어():
    """"판타지" ⊂ "판타지·무협"처럼 장르 이름 안의 사전 단어도 찾는다
    L6: 문장 없이 설문만 (query ""), 분위기 · 주제 ID 는 화면 글자로 바꿔 찾는다 ("밝고 유쾌한" · "성장과 자아 찾기")
    """
    request = build_taste_request(None, [], {
        "genres": ["판타지·무협"], "moods": ["bright_humorous"], "topics": ["growth_identity"],
    })
    assert request.query == ""
    assert asked_words(request) == ["성장", "판타지", "유쾌"]


def test_기본_점수는_원문으로(db):
    """같은 원문이면 선택지 답이 달라도 키워드 없는 책의 점수는 같다 (원문 + isbn 해시)"""
    plain = by_isbn(check_taste_output(model.candidates(db, build_taste_request("책"))))
    with_answer = by_isbn(check_taste_output(model.candidates(db, build_taste_request("책", [answer(choices=["warm_comforting"])]))))
    assert plain[B2].preference_score == with_answer[B2].preference_score


def test_후보는_최대_50개(db):
    for i in range(60):
        add_book(db, f"97900000004{i:02d}")
    assert len(run(db).candidates) == MAX_CANDIDATES
    assert len(run(db, top_k=10).candidates) == 10
    assert len(run(db, top_k=999).candidates) == MAX_CANDIDATES  # 50보다 크게 달라고 해도 50


def test_가짜_모델은_검색_문장을_로그에_남기지_않음(db, caplog):
    caplog.set_level(logging.DEBUG)
    model.candidates(db, build_taste_request("아주비밀스러운문장", [answer(text="숨긴직접입력")], {"moods": ["warm_comforting"]}))
    for value in ["아주비밀스러운문장", "숨긴직접입력", "warm_comforting", "따뜻하고 위로되는"]:
        assert value not in caplog.text


# ---------- 요청 만들기 (설문 + 추가 질문 답 → 노션 6칸) ----------


def test_요청_만들기는_노션_예시와_같음():
    request = build_taste_request(
        "마음이 따뜻해지는 성장 소설",
        [answer("theme", choices=["mind_emotions"])],
        {"genres": ["성장·가족", "일상·힐링"], "moods": ["warm_comforting"], "topics": ["family"]},
    )
    assert request.to_json() == {  # L6: 분위기 · 주제는 ID 그대로 (화면 글자로 바꾸지 않음)
        "query": "마음이 따뜻해지는 성장 소설",
        "genres": ["성장·가족", "일상·힐링"],
        "moods": ["warm_comforting"],
        "keywords": ["family", "mind_emotions"],
        "exclude_genres": [],
        "top_k": 50,
    }


def test_요청_moods_keywords는_합치고_중복_제거_순서_유지():
    request = build_taste_request("책", [
        answer("mood", choices=["tense_immersive", "calm_lyrical"]),
        answer("theme", choices=["family", "growth_identity"]),
    ], {"genres": ["로맨스"], "moods": ["warm_comforting", "tense_immersive"], "topics": ["growth_identity"]})
    assert request.moods == ["warm_comforting", "tense_immersive", "calm_lyrical"]
    assert request.keywords == ["growth_identity", "family"]


def test_요청_직접_입력은_query_뒤에_붙고_건너뛴_답은_빠짐():
    request = build_taste_request("재미있는 책", [
        answer("mood", choices=["bright_humorous"], text="비 오는 날"),
        answer("theme", text="고양이"),
    ])
    assert request.query == "재미있는 책 비 오는 날 고양이"
    assert request.moods == ["bright_humorous"] and request.keywords == []
    skipped = build_taste_request("책", [answer("mood", skipped=True), answer("theme", skipped=True)])
    assert skipped.to_json() == TasteRequest(query="책").to_json()


@pytest.mark.parametrize("query", [None, ""])
def test_L6_문장이_없으면_query는_빈_글자_만든_문장_없음(query):
    request = build_taste_request(query, [], {"genres": [], "moods": ["moving"], "topics": []})
    assert request.to_json() == {
        "query": "", "genres": [], "moods": ["moving"], "keywords": [], "exclude_genres": [], "top_k": 50,
    }
    assert "취향 선택" not in str(request.to_json())


def test_L6_문장이_없어도_직접_입력은_query에_앞_공백_없이():
    request = build_taste_request(None, [answer("mood", text="비 오는 날"), answer("theme", text="고양이")])
    assert request.query == "비 오는 날 고양이"


@pytest.mark.parametrize("genres", [["시·희곡"], ["모험", "로맨스"], ["SF", "공포·호러", "역사·전쟁"]])
def test_요청_genres는_순위_그대로(genres):
    assert build_taste_request("책", [], {"genres": genres}).genres == genres


@pytest.mark.parametrize("answers,preferences", [
    ([], None),
    ([answer("mood", choices=["warm_comforting"])], {"genres": ["로맨스", "SF", "모험"], "moods": [], "topics": ["family"]}),
    ([answer("theme", text="빼고 싶은 장르 공포")], {"genres": ["공포·호러"]}),
])
def test_요청_exclude_genres는_항상_빈_목록(answers, preferences):
    request = build_taste_request("공포는 빼 줘", answers, preferences)
    assert request.exclude_genres == [] and "exclude_genres" in request.to_json()
    assert request.top_k == 50


# ---------- 응답 검사: 통과 ----------


def good_raw(n=2, **overrides) -> dict:
    candidates = [{"isbn13": f"97900000010{i:02d}", "preference_score": round(0.9 - i * 0.01, 2), "rank": i + 1,
                   "matched_keywords": ["성장"]} for i in range(n)]
    return {"status": "success", "model_version": "taste-v1.0", "dataset_version": "books-v1.0",
            "candidate_count": n, "candidates": candidates, **overrides}


def test_검사_노션_예시는_통과():
    raw = {
        "status": "success", "model_version": "taste-v1.0", "dataset_version": "books-v1.0", "candidate_count": 2,
        "candidates": [
            {"isbn13": "9780000000019", "preference_score": 0.94, "rank": 1, "matched_keywords": ["성장"]},
            {"isbn13": "9780000000026", "preference_score": 0.89, "rank": 2},
        ],
    }
    response = check_taste_output(raw)
    assert (response.model_version, response.dataset_version, response.candidate_count) == ("taste-v1.0", "books-v1.0", 2)
    assert response.candidates == [
        TasteCandidate("9780000000019", 0.94, 1, ["성장"]),
        TasteCandidate("9780000000026", 0.89, 2, []),  # matched_keywords 가 없으면 []
    ]


def test_검사_rank가_없으면_받은_순서가_순위():
    raw = good_raw(3)
    for c in raw["candidates"]:
        del c["rank"]
    assert [c.rank for c in check_taste_output(raw).candidates] == [1, 2, 3]


def test_검사_모르는_칸은_무시():
    raw = good_raw(1, inference_ms=12, extra={"a": 1})
    raw["candidates"][0]["genre"] = "로맨스"
    assert check_taste_output(raw).candidates[0].isbn13 == "9790000001000"


def test_검사_후보_0개도_통과():
    assert check_taste_output(good_raw(0)).candidates == []


def test_검사_50개는_통과():
    assert len(check_taste_output(good_raw(50)).candidates) == 50


@pytest.mark.parametrize("score", [0, 1, 0.0, 1.0])
def test_검사_점수_경계값은_통과(score):
    raw = good_raw(1)
    raw["candidates"][0]["preference_score"] = score
    assert check_taste_output(raw).candidates[0].preference_score == float(score)


@pytest.mark.parametrize("keywords,expected", [
    (None, []),
    ([], []),
    (["가족", "가" * 21, "", "  ", "우정", "사랑", "이별", "성장", "꿈"], ["가족", "우정", "사랑", "이별", "성장"]),
])
def test_검사_키워드는_빈_글자_20자_넘는_것은_빼고_최대5개(keywords, expected):
    raw = good_raw(1)
    raw["candidates"][0]["matched_keywords"] = keywords
    assert check_taste_output(raw).candidates[0].matched_keywords == expected


def test_검사는_받은_응답을_바꾸지_않음():
    raw = good_raw(2)
    before = copy.deepcopy(raw)
    check_taste_output(raw)
    assert raw == before


# ---------- 응답 검사: 하나라도 어기면 전체 거절 ----------


def _set(path, value):
    """good_raw(2) 에서 칸 하나를 바꾼 응답. path: "status" 또는 ("candidates", 0, "isbn13")"""
    raw = good_raw(2)
    target = raw
    keys = path if isinstance(path, tuple) else (path,)
    for key in keys[:-1]:
        target = target[key]
    if value is DELETE:
        del target[keys[-1]]
    else:
        target[keys[-1]] = value
    return raw


DELETE = object()


@pytest.mark.parametrize("raw", [None, [], "success", 1])
def test_거절_응답이_객체가_아님(raw):
    with pytest.raises(TasteOutputError):
        check_taste_output(raw)


@pytest.mark.parametrize("path,value", [
    ("status", "fail"), ("status", "Success"), ("status", None), ("status", DELETE),
    ("model_version", ""), ("model_version", "   "), ("model_version", 1), ("model_version", DELETE),
    ("dataset_version", ""), ("dataset_version", None), ("dataset_version", DELETE),
    ("candidates", None), ("candidates", {}), ("candidates", DELETE),
    ("candidate_count", 3), ("candidate_count", 1), ("candidate_count", "2"), ("candidate_count", 2.0),
    ("candidate_count", None), ("candidate_count", DELETE),
    (("candidates", 0), "9790000001000"),  # 후보가 객체가 아님
])
def test_거절_바깥_칸(path, value):
    with pytest.raises(TasteOutputError):
        check_taste_output(_set(path, value))


def test_거절_candidate_count_가_bool():
    raw = good_raw(1, candidate_count=True)  # True == 1 이지만 숫자가 아님
    with pytest.raises(TasteOutputError):
        check_taste_output(raw)


def test_거절_50개_넘음():
    with pytest.raises(TasteOutputError, match="최대 개수"):
        check_taste_output(good_raw(51))


@pytest.mark.parametrize("isbn13", ["979000000001", "97900000000011", "9.79E+12", "979000000000A",
                                    " 9790000000001", 9790000000001, None, DELETE, "٩٧٩٠٠٠٠٠٠٠٠٠١"])
def test_거절_isbn이_13자리_숫자_글자가_아님(isbn13):
    with pytest.raises(TasteOutputError):
        check_taste_output(_set(("candidates", 1, "isbn13"), isbn13))


def test_거절_같은_isbn():
    with pytest.raises(TasteOutputError, match="중복"):
        check_taste_output(_set(("candidates", 1, "isbn13"), "9790000001000"))


@pytest.mark.parametrize("score", [-0.01, 1.01, "0.5", None, DELETE, True, False, float("nan"), float("inf")])
def test_거절_점수가_0에서_1_숫자가_아님(score):
    with pytest.raises(TasteOutputError):
        check_taste_output(_set(("candidates", 0, "preference_score"), score))


@pytest.mark.parametrize("ranks", [
    (0, 1), (1, 3), (1, 1), (2, 1),  # 1부터가 아님 · 빠짐 · 중복 · 거꾸로
    ("1", 2), (1, 2.0), (True, 2),  # 정수가 아님
    (1, DELETE),  # 일부만 있음
])
def test_거절_rank가_1부터_빠짐없이_증가하지_않음(ranks):
    raw = good_raw(2)
    for c, rank in zip(raw["candidates"], ranks):
        if rank is DELETE:
            del c["rank"]
        else:
            c["rank"] = rank
    with pytest.raises(TasteOutputError):
        check_taste_output(raw)


@pytest.mark.parametrize("keywords", ["성장", ["성장", 1], [None], {"성장": 1}])
def test_거절_matched_keywords가_글자_목록이_아님(keywords):
    with pytest.raises(TasteOutputError, match="matched_keywords"):
        check_taste_output(_set(("candidates", 0, "matched_keywords"), keywords))


def test_거절_메시지에는_받은_값이_없음():
    cases = [
        _set(("candidates", 0, "isbn13"), "9.79E+12"),
        _set(("candidates", 0, "preference_score"), 7.77),
        _set("model_version", ""),
        _set("candidate_count", 99),
    ]
    for raw in cases:
        with pytest.raises(TasteOutputError) as e:
            check_taste_output(raw)
        for value in ["9.79E+12", "7.77", "99", "9790000001000", "성장", "taste-v1.0"]:
            assert value not in str(e.value)


def test_검사는_로그를_남기지_않음(caplog):
    """로그는 추천기(ml_mock)가 검사 이름만 남긴다"""
    caplog.set_level(logging.DEBUG, logger="app.taste_model")
    check_taste_output(good_raw(2))
    with pytest.raises(TasteOutputError):
        check_taste_output(_set("status", "fail"))
    assert caplog.records == []
