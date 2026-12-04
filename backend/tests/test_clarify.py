"""추가 질문 판단 API 테스트 (L3 작업지시서 3-4 · 3-5)

POST /api/preferences/clarify
  - 시연 예 3개, 응답 모양, 최대 2번, 건너뛴 질문 다시 안 묻기
  - 입력 규칙 위반 → 422 (서버가 화면을 믿지 않고 다시 검사)
  - 로그인·쿠키·출처 검사와 무관

보이지 않는 문자는 소스 파일에 그대로 넣지 않고 chr(코드 번호)로 만든다 (편집기 경고 방지).
"""
import pytest

from app.clarifier import MockClarifier, build_clarifier
from app.config import get_clarifier_name
from app.preferences import PREFERENCE_GROUPS

URL = "/api/preferences/clarify"
MOODS = list(PREFERENCE_GROUPS["moods"].options)
TOPICS = list(PREFERENCE_GROUPS["topics"].options)

# 보이지 않는 문자들 (코드 번호로 만듦)
NEWLINE = chr(0x0A)  # 줄바꿈
TAB = chr(0x09)  # 탭 (제어 문자)
ZERO_WIDTH_SPACE = chr(0x200B)  # 폭 없는 공백 (보이지 않는 서식 문자)
RIGHT_TO_LEFT_OVERRIDE = chr(0x202E)  # 글자 방향 뒤집기
LINE_SEPARATOR = chr(0x2028)  # 줄 나눔 문자
PARAGRAPH_SEPARATOR = chr(0x2029)  # 문단 나눔 문자


def _ask(client, query, answers=None):
    body = {"query": query}
    if answers is not None:
        body["answers"] = answers
    return client.post(URL, json=body)


def _answer(question_id, choices=None, text=None, skipped=False):
    return {"question_id": question_id, "choices": choices or [], "text": text, "skipped": skipped}


# ---------- 시연 예 (작업지시서 3-5) ----------


def test_재미있는_책은_mood_다음_theme_다음_끝(client):
    q = "재미있는 책 추천해 줘"
    first = _ask(client, q, [])
    assert first.status_code == 200
    assert first.json()["needs_clarification"] is True
    assert first.json()["question"]["id"] == "mood"

    second = _ask(client, q, [_answer("mood", ["SB08"])]).json()
    assert second["needs_clarification"] is True
    assert second["asked"] == 1
    assert second["question"]["id"] == "theme"

    third = _ask(client, q, [_answer("mood", ["SB08"]), _answer("theme", ["MB02"])]).json()
    assert third == {"needs_clarification": False, "asked": 2, "max_questions": 2, "question": None}


def test_마음이_편안해지는_성장_소설은_질문_없음(client):
    r = _ask(client, "마음이 편안해지는 성장 소설").json()
    assert r == {"needs_clarification": False, "asked": 0, "max_questions": 2, "question": None}


def test_긴장감_있는_소설은_theme만(client):
    r = _ask(client, "긴장감 있는 소설").json()
    assert r["needs_clarification"] is True
    assert r["question"]["id"] == "theme"
    after = _ask(client, "긴장감 있는 소설", [_answer("theme", ["MB03"])]).json()
    assert after["needs_clarification"] is False


def test_answers_칸이_없어도_됨(client):
    r = _ask(client, "재미있는 책 추천해 줘")  # answers 를 아예 안 보냄
    assert r.status_code == 200
    assert r.json()["asked"] == 0


# ---------- 응답 모양 ----------


def test_질문_모양_mood(client):
    r = _ask(client, "재미있는 책", []).json()
    assert r["max_questions"] == 2
    assert r["asked"] == 0
    assert r["question"] == {
        "id": "mood",
        "text": "어떤 이야기를 읽고 싶나요?",  # L8: 스토리 질문 (id 는 API 약속이라 mood 그대로)
        "options": MOODS,
        "multiple": True,
    }


def test_질문_모양_theme(client):
    r = _ask(client, "재미있는 책", [_answer("mood", skipped=True)]).json()
    assert r["question"] == {
        "id": "theme",
        "text": "어떤 소재에 관심이 있나요?",  # L8: 소재 질문 (id 는 theme 그대로)
        "options": TOPICS,
        "multiple": True,
    }


def test_선택지는_설문_목록과_같음():
    # L8: 스토리 11 · 소재 12 (버튼 ID). 원본 CSV 와의 대조는 test_survey_v4.py
    assert len(MOODS) == 11 and len(TOPICS) == 12
    assert MOODS[0] == "SB01" and TOPICS[-1] == "MB12"


# ---------- 판단 규칙 ----------


def test_건너뛴_질문은_다시_묻지_않음(client):
    r = _ask(client, "재미있는 책", [_answer("mood", skipped=True)]).json()
    assert r["question"]["id"] == "theme"  # mood 를 다시 묻지 않음


def test_둘_다_건너뛰면_끝(client):
    r = _ask(client, "재미있는 책", [_answer("mood", skipped=True), _answer("theme", skipped=True)]).json()
    assert r["needs_clarification"] is False
    assert r["asked"] == 2


def test_theme_먼저_답해도_mood는_물음(client):
    r = _ask(client, "재미있는 책", [_answer("theme", ["MB02"])]).json()
    assert r["question"]["id"] == "mood"
    assert r["asked"] == 1


def test_직접_입력의_단어도_이미_말한_것으로_봄(client):
    r = _ask(client, "재미있는 책", [_answer("mood", text="모험이 가득한 이야기")]).json()
    assert r["needs_clarification"] is False  # "모험" → theme 은 이미 말함


def test_고른_선택지의_글자는_보지_않음(client):
    # 원문 + 직접 입력만 본다 (결정기록 L3 Q5)
    # L8: 스토리 버튼 SB02 의 글자에 theme 단어 "사랑"이 들어 있어도, 고른 선택지는 보지 않음
    #     (L8.1 주석만 고침: 지금 SB02 글자는 "만남·연애·이별". 검사 내용은 그대로)
    r = _ask(client, "재미있는 책", [_answer("mood", ["SB02"])]).json()
    assert r["question"]["id"] == "theme"


def test_답이_2개면_판단기와_상관없이_끝(client):
    """판단기가 질문을 더 주더라도 router 가 최대 2번을 지킨다"""
    from app.main import app
    from app.preferences import CLARIFY_QUESTIONS

    class AlwaysAsk:
        def next_question(self, query, answers):
            return CLARIFY_QUESTIONS[0]

    original = app.state.clarifier
    app.state.clarifier = AlwaysAsk()
    try:
        r = _ask(client, "재미있는 책", [_answer("mood", skipped=True), _answer("theme", skipped=True)]).json()
        assert r["needs_clarification"] is False
        r1 = _ask(client, "재미있는 책", [_answer("mood", skipped=True)]).json()
        assert r1["needs_clarification"] is True  # 2개 미만이면 판단기 결과 그대로
    finally:
        app.state.clarifier = original


def test_mock_판단기_직접():
    c = MockClarifier()
    assert c.next_question("재미있는 책", []).id == "mood"
    assert c.next_question("힐링되는 책", []).id == "theme"
    assert c.next_question("힐링되는 가족 이야기", []) is None


def test_query_앞뒤_공백은_지우고_판단(client):
    r = _ask(client, "   마음이 편안해지는 성장 소설   ").json()
    assert r["needs_clarification"] is False


# ---------- 422: 서버가 다시 검사 ----------


@pytest.mark.parametrize("query", ["", "   ", NEWLINE + TAB, "가" * 501])
def test_query_규칙_위반_422(client, query):
    assert _ask(client, query, []).status_code == 422


def test_query_500자는_통과(client):
    assert _ask(client, "가" * 500, []).status_code == 200


def test_query_없으면_422(client):
    assert client.post(URL, json={"answers": []}).status_code == 422


def test_answers_3개면_422(client):
    answers = [_answer("mood", skipped=True), _answer("theme", skipped=True), _answer("mood", skipped=True)]
    assert _ask(client, "책", answers).status_code == 422


def test_같은_질문_두_번이면_422(client):
    answers = [_answer("mood", ["SB07"]), _answer("mood", skipped=True)]
    assert _ask(client, "책", answers).status_code == 422
    assert _ask(client, "책", answers[:1]).status_code == 200  # 한 번만 답하면 통과 (422 이유가 "두 번"임을 확인)


@pytest.mark.parametrize("question_id", ["genre", "MOOD", "", None, 1])
def test_모르는_question_id_422(client, question_id):
    assert _ask(client, "책", [_answer(question_id, skipped=True)]).status_code == 422


@pytest.mark.parametrize(
    "question_id, choices",
    [
        # L8 허락분: 값만 버튼 ID 로 (같은 뜻)
        ("mood", ["SB07", "SB07"]),  # 중복
        ("mood", ["SB12"]),  # 목록 밖 (없는 번호)
        ("mood", ["MB02"]),  # 다른 질문(theme)의 선택지
        ("theme", ["SB07"]),  # 다른 질문(mood)의 선택지
        ("theme", ["MB02 "]),  # 글자가 정확히 같아야 함
        ("theme", ["mb02"]),  # 대소문자도 같아야 함
        ("mood", ["따뜻하고 편안한 분위기"]),  # ID 가 아니라 화면 글자
        ("mood", ["warm_comforting"]),  # L8: 옛(L6~L7) 선택지 ID
        ("theme", ["family"]),  # L8: 옛(L6~L7) 선택지 ID
        ("mood", ["GB01"]),  # L8: 장르 버튼은 추가 질문 선택지가 아님
    ],
)
def test_choices_규칙_위반_422(client, question_id, choices):
    assert _ask(client, "책", [_answer(question_id, choices)]).status_code == 422


def test_choices_여러_개는_통과(client):
    r = _ask(client, "책", [_answer("mood", ["SB07", "SB10", "SB11"])])
    assert r.status_code == 200
    r = _ask(client, "책", [_answer("theme", ["MB02", "MB12"])])  # 마지막 선택지도 됨
    assert r.status_code == 200
    r = _ask(client, "책", [_answer("mood", ["SB01", "SB02", "SB03", "SB04"])])  # 추가 질문에는 3개 제한 없음 (L3 그대로)
    assert r.status_code == 200


@pytest.mark.parametrize(
    "text",
    [
        "가" * 101,  # 101자
        "첫 줄" + NEWLINE + "둘째 줄",  # 줄바꿈
        "탭" + TAB + "문자",  # 제어 문자
        "폭" + ZERO_WIDTH_SPACE + "없는 공백",  # 보이지 않는 서식 문자
        "방향" + RIGHT_TO_LEFT_OVERRIDE + "뒤집기",  # 글자 방향 뒤집기
        "줄" + LINE_SEPARATOR + "나눔",  # 줄 나눔 문자
        "문단" + PARAGRAPH_SEPARATOR + "나눔",  # 문단 나눔 문자
    ],
)
def test_text_규칙_위반_422(client, text):
    assert _ask(client, "책", [_answer("mood", text=text)]).status_code == 422


def test_text_100자는_통과_앞뒤_공백은_세지_않음(client):
    assert _ask(client, "책", [_answer("mood", text="가" * 100)]).status_code == 200
    assert _ask(client, "책", [_answer("mood", text="  " + "가" * 100 + "  ")]).status_code == 200


def test_text_공백뿐이고_선택도_없으면_422(client):
    # 공백뿐인 text 는 null 로 보고 → skipped=false 인데 선택·입력이 없음
    assert _ask(client, "책", [_answer("mood", text="   ")]).status_code == 422


def test_text_공백뿐이어도_선택이_있으면_통과(client):
    assert _ask(client, "책", [_answer("mood", ["SB07"], text="   ")]).status_code == 200


def test_text_공백뿐이고_건너뜀이면_통과(client):
    assert _ask(client, "책", [_answer("mood", text="   ", skipped=True)]).status_code == 200


@pytest.mark.parametrize(
    "answer",
    [
        _answer("mood", ["SB07"], skipped=True),  # 건너뛰었는데 선택 있음
        _answer("mood", text="편안한", skipped=True),  # 건너뛰었는데 입력 있음
        _answer("mood"),  # 건너뛰지 않았는데 아무것도 없음
    ],
)
def test_skipped_규칙_위반_422(client, answer):
    assert _ask(client, "책", [answer]).status_code == 422


@pytest.mark.parametrize("answers", ["mood", {"question_id": "mood"}, [1], [None]])
def test_answers_모양이_틀리면_422(client, answers):
    assert client.post(URL, json={"query": "책", "answers": answers}).status_code == 422


# ---------- 로그인 · 쿠키 · 출처 ----------


def test_로그인_없이_되고_쿠키를_만들지_않음(client):
    r = _ask(client, "재미있는 책", [])
    assert r.status_code == 200
    assert "set-cookie" not in r.headers


def test_다른_출처에서_불러도_403이_아님(client):
    r = client.post(URL, json={"query": "재미있는 책"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 200


def test_docs에_새_API가_보임(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/preferences/clarify" in paths


# ---------- 판단기 고르기 (CLARIFIER) ----------


def test_build_clarifier_mock():
    assert isinstance(build_clarifier("mock"), MockClarifier)
    assert isinstance(build_clarifier("  MOCK "), MockClarifier)


@pytest.mark.parametrize("name", ["azure", "", "mok"])
def test_build_clarifier_모르는_이름이면_오류(name):
    with pytest.raises(ValueError):
        build_clarifier(name)


def test_CLARIFIER가_없거나_비면_mock(monkeypatch):
    monkeypatch.delenv("CLARIFIER", raising=False)
    assert get_clarifier_name() == "mock"
    monkeypatch.setenv("CLARIFIER", "")
    assert get_clarifier_name() == "mock"


def test_CLARIFIER가_틀리면_서버가_켜지지_않음(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("CLARIFIER", "wrong")
    with pytest.raises(ValueError):
        with TestClient(app):
            pass
