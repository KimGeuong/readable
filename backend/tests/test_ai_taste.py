"""진짜 취향 AI 호출부 + 응답 검사 테스트 (L9.2 2단계)

진짜 AI · 인터넷에는 접속하지 않는다.
표준 라이브러리 http.server 로 내 PC(127.0.0.1) 안에 **가짜 AI 서버**를 띄워서,
테스트마다 상태 코드 · 응답 · 늦게 답하기를 정하고, 우리가 보낸 헤더 · 본문을 기록해 확인한다.
"""
import json
import logging
import math
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.ai_taste import (
    MAX_RESPONSE_BYTES,
    AiTasteClient,
    TasteApiError,
    ai_request_json,
    check_ai_output,
)
from app.config import TasteApiSettings, get_taste_api_settings
from app.main import app
from app.recommender import get_recommender
from app.taste_model import TasteOutputError, TasteRequest, build_taste_request

FAKE_KEY = "test-ai-key-not-real"  # 가짜 키 (진짜 키가 아님)
SECRET_QUERY = "비밀검색문장"  # 로그에 나오면 안 되는 검색 문장
B1, B2, B3 = "9791100000001", "9791100000002", "9791100000003"


def results(*pairs):
    """[(isbn13, 점수), …] → AI 응답 모양"""
    return {"results": [{"isbn13": i, "taste_score": s} for i, s in pairs]}


# ---------- 가짜 AI 서버 ----------


class FakeAi:
    """가짜 AI 서버의 상태: 테스트가 응답을 정하고, 받은 요청을 기록한다"""

    def __init__(self):
        self.status = 200
        self.body: object = results((B1, 0.9), (B2, 0.8))  # dict 면 JSON 으로, bytes 면 그대로 보냄
        self.delay = 0.0  # 답하기 전에 기다리는 초
        self.headers: dict[str, str] = {}  # 더 보낼 응답 헤더 (예: Location)
        self.requests: list[dict] = []  # 받은 요청 {path, headers, body}
        self.url = ""
        # L9.2 3단계: 요청마다 다르게 답하기 (예: 장르마다 다른 책 · 지연). 받은 본문 → (상태, 응답, 지연초)
        self.route = None


@pytest.fixture
def fake_ai():
    state = FakeAi()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            # 헤더 이름은 대소문자를 가리지 않는다 (HTTP 규칙, urllib 은 X-api-key 로 보냄) → 소문자로 모아 둠
            headers = {name.lower(): value for name, value in self.headers.items()}
            sent = json.loads(raw)
            state.requests.append({"path": self.path, "headers": headers, "body": sent})
            status, body, delay = state.route(sent) if state.route else (state.status, state.body, state.delay)
            if delay:
                time.sleep(delay)
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for name, value in state.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass  # 시간 초과 테스트: 우리 쪽이 먼저 연결을 끊은 경우

        def log_message(self, *args):
            pass  # 가짜 서버 접속 기록은 출력하지 않음

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)  # 포트 0 = 비어 있는 포트를 자동으로
    # poll_interval 0.05초: 끌 때 기다리는 시간 (기본 0.5초면 테스트마다 0.5초씩 늦어짐)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    state.url = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()
    server.server_close()


def client_for(url, timeout=2.0):
    return AiTasteClient(TasteApiSettings(base_url=url, api_key=FAKE_KEY), call_timeout=timeout)


def ask(fake_ai, request=None, timeout=2.0):
    return client_for(fake_ai.url, timeout).ask(request or TasteRequest(query=SECRET_QUERY))


def closed_port_url():
    """아무도 듣지 않는 포트 주소 (연결 실패용): 빈 포트를 받아 바로 닫는다"""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}"


# ---------- 정상 · 빈 결과 ----------


def test_정상_응답은_후보로_바뀜(fake_ai):
    response = ask(fake_ai)
    assert [(c.isbn13, c.preference_score, c.rank) for c in response.candidates] == [(B1, 0.9, 1), (B2, 0.8, 2)]
    assert response.candidate_count == 2
    assert all(c.matched_keywords == [] for c in response.candidates)  # AI 응답에는 키워드가 없음


def test_빈_결과는_200_빈_목록_그대로(fake_ai):
    fake_ai.body = {"results": []}
    response = ask(fake_ai)
    assert response.candidates == [] and response.candidate_count == 0


def test_점수_경계값_0과_1_정수도_통과(fake_ai):
    fake_ai.body = results((B1, 1), (B2, 0), (B3, 0.5))
    assert [c.preference_score for c in ask(fake_ai).candidates] == [1.0, 0.0, 0.5]


def test_모르는_칸은_무시(fake_ai):
    fake_ai.body = {"results": [{"isbn13": B1, "taste_score": 0.7, "debug": "x"}], "model": "v2"}
    assert [c.isbn13 for c in ask(fake_ai).candidates] == [B1]


# ---------- 보내는 요청 (주소 · 키 헤더 · 본문) ----------


def test_주소는_recommend_키는_X_API_Key_헤더로(fake_ai):
    ask(fake_ai)
    sent = fake_ai.requests[0]
    assert sent["path"] == "/recommend"
    assert sent["headers"]["x-api-key"] == FAKE_KEY
    assert sent["headers"]["content-type"] == "application/json"


def test_요청_본문은_AI_규격_6칸_그대로(fake_ai):
    request = build_taste_request(
        "따뜻한 성장 소설", [], {"genres": ["GB05"], "moods": ["SB07"], "topics": ["MB02"]})
    ask(fake_ai, request)
    assert fake_ai.requests[0]["body"] == {
        "query": "따뜻한 성장 소설", "genres": ["GB05"], "moods": ["SB07"], "topics": ["MB02"],
        "exclude_isbns": [], "top_k": 50,
    }


def test_moods_topics는_합친_뒤_앞_3개만_보냄():
    """김경 결정(12/01): 설문 3개 + 추가 질문 답을 합치면 3개를 넘을 수 있음 → 설문 먼저, 앞 3개만 (AI 는 0~3개)"""
    request = build_taste_request("책", [
        {"question_id": "mood", "choices": ["SB01", "SB02"], "text": None, "skipped": False},
        {"question_id": "theme", "choices": ["MB09", "MB10"], "text": None, "skipped": False},
    ], {"genres": [], "moods": ["SB07", "SB08"], "topics": ["MB02", "MB03", "MB04"]})
    assert request.moods == ["SB07", "SB08", "SB01", "SB02"]  # ml_mock 은 그대로 전부 씀
    body = ai_request_json(request)
    assert body["moods"] == ["SB07", "SB08", "SB01"]
    assert body["topics"] == ["MB02", "MB03", "MB04"]


def test_exclude_isbns는_늘_빈_목록():
    body = ai_request_json(TasteRequest(query="책", exclude_isbns=["9791100000009"]))
    assert body["exclude_isbns"] == []


# ---------- AI 오류 → TasteApiError (router 가 503) ----------


@pytest.mark.parametrize("status, kind", [
    (401, "키 틀림(401)"), (422, "요청 값 오류(422)"), (503, "모델 준비 안 됨(503)"), (500, "HTTP 오류(500)"),
])
def test_AI_오류_상태는_거절(fake_ai, status, kind):
    fake_ai.status = status
    fake_ai.body = {"detail": "AI 쪽 오류 내용"}
    with pytest.raises(TasteApiError) as caught:
        ask(fake_ai)
    assert str(caught.value) == kind


def test_200이_아닌_성공_상태도_거절(fake_ai):
    fake_ai.status = 202
    with pytest.raises(TasteApiError, match="HTTP 오류"):
        ask(fake_ai)


def test_리다이렉트는_따라가지_않음(fake_ai):
    fake_ai.status = 302
    fake_ai.headers = {"Location": fake_ai.url + "/other"}
    with pytest.raises(TasteApiError, match="리다이렉트"):
        ask(fake_ai)
    assert [r["path"] for r in fake_ai.requests] == ["/recommend"]  # 다른 주소로 다시 부르지 않음


def test_시간_초과(fake_ai):
    fake_ai.delay = 0.6
    started = time.perf_counter()
    with pytest.raises(TasteApiError, match="시간 초과"):
        ask(fake_ai, timeout=0.2)
    assert time.perf_counter() - started < 0.5  # 제한 시간에 맞춰 포기함 (끝까지 기다리지 않음)


def test_연결_실패():
    # 윈도우는 닫힌 포트도 약 2초 동안 다시 시도한 뒤 거절한다 → 제한 시간을 넉넉히 5초로
    with pytest.raises(TasteApiError, match="연결 실패"):
        client_for(closed_port_url(), timeout=5.0).ask(TasteRequest(query="책"))


def test_응답이_너무_크면_거절(fake_ai):
    fake_ai.body = b'{"results": [], "pad": "' + b"x" * MAX_RESPONSE_BYTES + b'"}'
    with pytest.raises(TasteOutputError, match="응답이 너무 큼"):
        ask(fake_ai)


@pytest.mark.parametrize("body", [b"not json", b"\xff\xfe", b""])
def test_JSON이_아니면_거절(fake_ai, body):
    fake_ai.body = body
    with pytest.raises(TasteOutputError, match="JSON 이 아님"):
        ask(fake_ai)


def test_AI_오류는_TasteOutputError의_한_종류라서_router가_503():
    assert issubclass(TasteApiError, TasteOutputError)


def test_API_AI_호출이_실패하면_503_내용은_숨김(client):
    class Broken:
        def recommend(self, *args, **kwargs):
            raise TasteApiError("키 틀림(401)")

    app.dependency_overrides[get_recommender] = lambda: Broken()
    r = client.post("/api/recommend", json={"query": "모험"})
    assert r.status_code == 503
    assert r.json() == {"detail": "추천을 잠시 사용할 수 없어요. 잠시 후 다시 시도해 주세요."}
    assert "401" not in r.text and "Traceback" not in r.text


# ---------- 응답 검사 (모양 · ISBN · 점수 · 중복 · 개수) ----------


@pytest.mark.parametrize("raw, check", [
    ([], "응답이 객체가 아님"),
    ("results", "응답이 객체가 아님"),
    ({}, "results 가 목록이 아님"),
    ({"results": None}, "results 가 목록이 아님"),
    ({"results": {"isbn13": B1}}, "results 가 목록이 아님"),
    ({"results": [B1]}, "후보가 객체가 아님"),
    ({"results": [{"taste_score": 0.5}]}, "isbn13 이 13자리"),
])
def test_거절_모양이_틀림(raw, check):
    with pytest.raises(TasteOutputError, match=check):
        check_ai_output(raw)


@pytest.mark.parametrize("isbn13", [
    "979110000000", "97911000000011", 9791100000001, "979110000000X", "９７９１１００００００００１", " 9791100000001", None,
])
def test_거절_isbn13이_13자리_숫자_글자가_아님(isbn13):
    with pytest.raises(TasteOutputError, match="isbn13 이 13자리"):
        check_ai_output({"results": [{"isbn13": isbn13, "taste_score": 0.5}]})


@pytest.mark.parametrize("score", [-0.01, 1.01, 2, "0.5", True, False, None, math.nan, math.inf, [0.5]])
def test_거절_점수가_0에서_1_숫자가_아님(score):
    with pytest.raises(TasteOutputError, match="taste_score 가 0~1"):
        check_ai_output({"results": [{"isbn13": B1, "taste_score": score}]})


def test_거절_점수가_없음():
    with pytest.raises(TasteOutputError, match="taste_score 가 0~1"):
        check_ai_output({"results": [{"isbn13": B1}]})


def test_거절_isbn13_중복():
    with pytest.raises(TasteOutputError, match="중복"):
        check_ai_output(results((B1, 0.9), (B2, 0.8), (B1, 0.7)))


def test_거절_50권_넘음_50권은_통과():
    fifty = [(f"97911{i:08d}", 0.5) for i in range(50)]
    assert check_ai_output(results(*fifty)).candidate_count == 50
    with pytest.raises(TasteOutputError, match="최대 개수"):
        check_ai_output(results(*fifty, ("9791199999999", 0.5)))


def test_하나라도_틀리면_전체_거절(fake_ai):
    """앞 두 권이 맞아도 세 번째가 틀리면 결과 전체를 버림 (일부만 쓰지 않음, L5 와 같은 방식)"""
    fake_ai.body = results((B1, 0.9), (B2, 0.8), (B3, 1.5))
    with pytest.raises(TasteOutputError):
        ask(fake_ai)


def test_NaN이_든_JSON도_거절(fake_ai):
    """파이썬 json 은 NaN 글자를 숫자로 읽는다 → 점수 검사에서 막힘"""
    fake_ai.body = b'{"results": [{"isbn13": "9791100000001", "taste_score": NaN}]}'
    with pytest.raises(TasteOutputError, match="taste_score"):
        ask(fake_ai)


# ---------- 로그: 문장 · 키 · 응답 내용 없음 ----------


def test_로그에는_권수_시간만_문장_키_응답_없음(fake_ai, caplog):
    with caplog.at_level(logging.DEBUG):
        ask(fake_ai)
    assert "취향 AI 응답: 2권" in caplog.text
    for secret in [SECRET_QUERY, FAKE_KEY, B1, "0.9"]:
        assert secret not in caplog.text


@pytest.mark.parametrize("status", [401, 422, 503])
def test_실패_로그에는_오류_종류만(fake_ai, caplog, status):
    fake_ai.status = status
    fake_ai.body = {"detail": "AI 쪽 비밀 내용"}
    with caplog.at_level(logging.DEBUG), pytest.raises(TasteApiError) as caught:
        ask(fake_ai)
    assert f"취향 AI 호출 실패 ({caught.value})" in caplog.text
    for secret in [SECRET_QUERY, FAKE_KEY, "AI 쪽 비밀 내용", fake_ai.url]:
        assert secret not in caplog.text and secret not in str(caught.value)


def test_검사_거절_로그에는_검사_이름만(fake_ai, caplog):
    fake_ai.body = results((B1, 0.9), (B1, 0.8))
    with caplog.at_level(logging.DEBUG), pytest.raises(TasteOutputError):
        ask(fake_ai)
    assert "취향 AI 호출 실패 (isbn13 이 중복됨)" in caplog.text
    assert B1 not in caplog.text and SECRET_QUERY not in caplog.text


# ---------- 설정 (.env 의 IREAD_TASTE_API_URL · IREAD_API_KEY) ----------


def set_ai_env(monkeypatch, url="http://127.0.0.1:8100", key=FAKE_KEY):
    if url is not None:
        monkeypatch.setenv("IREAD_TASTE_API_URL", url)
    if key is not None:
        monkeypatch.setenv("IREAD_API_KEY", key)


def test_설정_정상_끝_슬래시는_뗌(monkeypatch):
    set_ai_env(monkeypatch, url="  https://ai.example.com/api/  ")
    settings = get_taste_api_settings()
    assert settings.base_url == "https://ai.example.com/api"
    assert settings.recommend_url == "https://ai.example.com/api/recommend"
    assert settings.api_key == FAKE_KEY


@pytest.mark.parametrize("url, key, missing", [
    (None, None, "IREAD_TASTE_API_URL, IREAD_API_KEY"),
    ("http://127.0.0.1:8100", None, "IREAD_API_KEY"),
    (None, FAKE_KEY, "IREAD_TASTE_API_URL"),
    ("   ", FAKE_KEY, "IREAD_TASTE_API_URL"),
])
def test_설정이_빠지면_오류_이름만(monkeypatch, url, key, missing):
    set_ai_env(monkeypatch, url=url, key=key)
    with pytest.raises(ValueError) as caught:
        get_taste_api_settings()
    assert f"비어 있는 칸: {missing}" in str(caught.value)
    assert FAKE_KEY not in str(caught.value)


@pytest.mark.parametrize("url", [
    "ftp://127.0.0.1", "127.0.0.1:8100", "http://:8100", "http://user:pw@ai.example.com", "http://ai.example.com?x=1",
    "http://ai.example.com/#a", "http://ai.example .com", "http://ai.example.com:port", "file:///etc/passwd",
])
def test_설정_주소_규칙을_어기면_오류(monkeypatch, url):
    set_ai_env(monkeypatch, url=url)
    with pytest.raises(ValueError, match="IREAD_TASTE_API_URL") as caught:
        get_taste_api_settings()
    assert url not in str(caught.value)  # 넣은 값은 메시지에 넣지 않음


@pytest.mark.parametrize("key", ["키값", "abc def", "abc\tdef"])
def test_설정_키에_쓸_수_없는_글자면_오류(monkeypatch, key):
    set_ai_env(monkeypatch, key=key)
    with pytest.raises(ValueError, match="IREAD_API_KEY") as caught:
        get_taste_api_settings()
    assert key not in str(caught.value)


def test_설정을_출력해도_키는_안_보임(monkeypatch):
    set_ai_env(monkeypatch)
    settings = get_taste_api_settings()
    assert FAKE_KEY not in repr(settings) and FAKE_KEY not in str(settings)
