"""L10 2단계: 정보나루 설정 · 새 표 2개 · bookExist 호출 + 응답 검사 테스트

진짜 정보나루에는 접속하지 않는다. 내 PC 안에 가짜 정보나루 서버(파이썬 기본 http.server)를 띄워 시험한다
(test_ai_taste.py 의 가짜 AI 서버와 같은 방식).
"""
import json
import logging
import socket
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, inspect

from app.config import LibraryApiSettings, get_library_api_settings
from app.library_api import (
    LOAN_LIB_CODE,
    BookExistResult,
    LibraryApiError,
    book_exist_url,
    check_book_exist,
    fetch_book_exist,
)
from app.main import app
from scripts.create_tables import create_missing_tables

FAKE_KEY = "test-data4library-key-not-real"  # 가짜 키 (진짜 키가 아님). 로그 · 오류에 나오면 안 됨
ISBN = "9788937460449"


def ok_body(has_book="Y", loan_available="Y"):
    """정보나루 정상 응답 모양 (작업지시서 0, 12/01 VM 에서 확인한 모양)"""
    return {"response": {"request": {"isbn13": ISBN, "libCode": LOAN_LIB_CODE},
                         "result": {"hasBook": has_book, "loanAvailable": loan_available}}}


# ---------- 가짜 정보나루 서버 ----------


class FakeLibrary:
    """가짜 정보나루 서버의 상태: 테스트가 응답을 정하고, 받은 요청을 기록한다"""

    def __init__(self):
        self.status = 200
        self.body: object = ok_body()  # dict 면 JSON 으로, bytes 면 그대로 보냄
        self.delay = 0.0
        self.headers: dict[str, str] = {}
        self.requests: list[dict] = []  # 받은 요청 {path, query, accept}
        self.url = ""
        self.like_real_accept = True  # 진짜 정보나루처럼 Accept: application/json 에 406


@pytest.fixture
def fake_library():
    state = FakeLibrary()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parts = urlsplit(self.path)
            state.requests.append({"path": parts.path, "query": parse_qs(parts.query), "accept": self.headers.get("Accept")})
            # L10 5단계: 진짜 정보나루처럼 Accept: application/json 이면 406 (12/02 실제 확인)
            if state.like_real_accept and self.headers.get("Accept") == "application/json":
                body = b"<html>406</html>"
                self.send_response(406)
                self.send_header("Content-Type", "text/html;charset=UTF-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if state.delay:
                time.sleep(state.delay)
            body = state.body if isinstance(state.body, bytes) else json.dumps(state.body).encode()
            try:
                self.send_response(state.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for name, value in state.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass  # 시간 초과 테스트: 우리 쪽이 먼저 연결을 끊은 경우

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    state.url = f"http://127.0.0.1:{server.server_port}/api/bookExist"
    yield state
    server.shutdown()
    server.server_close()


def fetch(fake, timeout=2.0):
    return fetch_book_exist(FAKE_KEY, ISBN, timeout=timeout, base_url=fake.url)


def closed_port_url():
    """아무도 듣지 않는 포트 주소 (연결 실패용)"""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}/api/bookExist"


def error_text(error: BaseException) -> str:
    """예외를 사람이 볼 수 있는 모든 모양으로 (str · repr · 화면에 찍히는 traceback 전체)"""
    return str(error) + repr(error) + "".join(traceback.format_exception(error))


# ---------- 설정 ----------


def test_설정_없으면_꺼짐_상한_400():
    settings = get_library_api_settings()
    assert settings == LibraryApiSettings(daily_limit=400, api_key="")
    assert settings.enabled is False


def test_설정_키가_있으면_켜짐_앞뒤_공백은_뗌(monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_API_KEY", f"  {FAKE_KEY}  ")
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", " 500 ")
    settings = get_library_api_settings()
    assert settings.enabled is True
    assert settings.api_key == FAKE_KEY
    assert settings.daily_limit == 500


def test_설정_repr에_키가_안_보임(monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_API_KEY", FAKE_KEY)
    settings = get_library_api_settings()
    assert FAKE_KEY not in repr(settings)
    assert FAKE_KEY not in str(settings)


@pytest.mark.parametrize("value", ["1", "30000", "400"])
def test_설정_상한_경계값은_통과(monkeypatch, value):
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", value)
    assert get_library_api_settings().daily_limit == int(value)


@pytest.mark.parametrize("value", ["0", "30001", "-1", "+5", "abc", "4e2", "1.5", "４００", "1 0"])
def test_설정_상한이_이상하면_오류_값은_안_넣음(monkeypatch, value):
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", value)
    with pytest.raises(ValueError) as caught:
        get_library_api_settings()
    # 메시지는 늘 같은 문장 (넣은 값은 들어가지 않음)
    assert str(caught.value) == "DATA4LIBRARY_DAILY_LIMIT 는 1~30000 사이 정수여야 합니다."


@pytest.mark.parametrize("key", ["abc def", "키한글", "abc\tdef"])
def test_설정_키에_이상한_글자가_있으면_오류_키는_안_넣음(monkeypatch, key):
    monkeypatch.setenv("DATA4LIBRARY_API_KEY", key)
    with pytest.raises(ValueError, match="DATA4LIBRARY_API_KEY") as caught:
        get_library_api_settings()
    assert key not in str(caught.value)


def test_서버_시작_키가_없어도_정상():
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200


def test_서버_시작_상한이_이상하면_멈춤(monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", "0")
    with pytest.raises(ValueError, match="DATA4LIBRARY_DAILY_LIMIT"), TestClient(app):
        pass


# ---------- 새 표 2개 ----------


def test_새_표_2개의_칸_비워둘수있는지_기본키():
    engine = create_engine("sqlite://")
    create_missing_tables(engine)
    insp = inspect(engine)

    def nullable(table):
        return {c["name"]: c["nullable"] for c in insp.get_columns(table)}

    # PM 노션 5장 8칸. 성공 값 · 성공 시각은 비워 둘 수 있음 (한 번도 성공 못 한 책)
    assert nullable("book_availability") == {
        "isbn13": False, "lib_code": False,
        "has_book": True, "loan_available": True, "checked_at": True, "expires_at": True,
        "sync_status": False, "last_attempt_at": False,
    }
    assert insp.get_pk_constraint("book_availability")["constrained_columns"] == ["isbn13", "lib_code"]
    assert insp.get_foreign_keys("book_availability") == []  # books · libraries 에 연결하지 않음 (결정기록 L10 ②)

    assert nullable("availability_call_counts") == {"day": False, "call_count": False, "updated_at": False}
    assert insp.get_pk_constraint("availability_call_counts")["constrained_columns"] == ["day"]


def test_서버를_켜는_것만으로는_새_표가_생기지_않음():
    """L8 규칙: 표는 scripts/create_tables 로만. 서버가 켜지는 동안 나가는 SQL 에 CREATE TABLE 이 없어야 함"""
    schema_sql: list[str] = []

    def spy(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith(("CREATE TABLE", "ALTER TABLE")):
            schema_sql.append(statement.split("(")[0].strip())

    event.listen(Engine, "before_cursor_execute", spy)
    try:
        with TestClient(app):
            pass
    finally:
        event.remove(Engine, "before_cursor_execute", spy)
    assert schema_sql == []


# ---------- 주소 만들기 ----------


def test_주소에는_정해진_4칸만():
    url = book_exist_url(FAKE_KEY, ISBN)
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://data4library.kr/api/bookExist"
    assert parse_qs(parts.query) == {
        "authKey": [FAKE_KEY], "libCode": ["111467"], "isbn13": [ISBN], "format": ["json"],
    }


@pytest.mark.parametrize("isbn13", ["978893746044", "97889374604490", "978893746044x", "９７８８９３７４６０４４９", "9788937460449&a=b", None])
def test_주소_ISBN이_13자리_숫자가_아니면_만들지_않음(isbn13):
    with pytest.raises(ValueError):
        book_exist_url(FAKE_KEY, isbn13)


# ---------- 응답 검사 ----------


@pytest.mark.parametrize("has_book, loan_available", [("Y", "Y"), ("Y", "N"), ("N", "N"), ("N", "Y")])
def test_검사_Y와_N은_그대로(has_book, loan_available):
    assert check_book_exist(ok_body(has_book, loan_available)) == BookExistResult(has_book, loan_available)


def test_검사_모르는_칸은_무시():
    body = ok_body()
    body["response"]["result"]["extra"] = 1
    body["response"]["other"] = "x"
    assert check_book_exist(body) == BookExistResult("Y", "Y")


@pytest.mark.parametrize("raw", [
    None, [], "Y",
    {},
    {"response": None},
    {"response": {"request": {}}},  # result 없음
    {"response": {"error": "인증키 오류"}},  # 오류 모양 (확인 전 → 실패로)
    {"response": {"result": []}},
    {"response": {"result": {}}},
    {"response": {"result": {"hasBook": "Y"}}},  # loanAvailable 없음
    {"response": {"result": {"loanAvailable": "Y"}}},  # hasBook 없음
])
def test_검사_모양이_틀리면_실패(raw):
    with pytest.raises(LibraryApiError) as caught:
        check_book_exist(raw)
    assert caught.value.retryable is False


@pytest.mark.parametrize("value", ["y", "n", " Y", "Y ", "", "YES", "1", 1, True, None, ["Y"]])
def test_검사_Y_N이_아니면_실패(value):
    """작업지시서 2단계 "점검을 점검하기" 대상: Y/N 검사 줄을 빼면 이 테스트들이 실패해야 함"""
    for raw in (ok_body(has_book=value), ok_body(loan_available=value)):
        with pytest.raises(LibraryApiError, match="Y/N"):
            check_book_exist(raw)


# ---------- HTTP 호출 (가짜 정보나루 서버) ----------


def test_정상_응답(fake_library):
    fake_library.body = ok_body("Y", "N")
    assert fetch(fake_library) == BookExistResult("Y", "N")


def test_요청은_GET_한_번_정해진_칸(fake_library):
    fetch(fake_library)
    assert len(fake_library.requests) == 1
    assert fake_library.requests[0]["query"] == {
        "authKey": [FAKE_KEY], "libCode": ["111467"], "isbn13": [ISBN], "format": ["json"],
    }


def test_Accept는_application_json이_아님_진짜_정보나루는_406(fake_library):
    """L10 5단계 실제 확인(12/02): Accept: application/json 을 보내면 정보나루가 406 → 15권 모두 실패했음.
    가짜 서버도 진짜처럼 406 을 주게 해 두고, 우리 코드가 성공하는지 + 보낸 Accept 가 무엇인지 확인"""
    assert fetch(fake_library) == BookExistResult("Y", "Y")
    assert fake_library.requests[0]["accept"] == "*/*"


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500, 503])
def test_HTTP_오류는_실패_재시도_안함(fake_library, status):
    fake_library.status = status
    with pytest.raises(LibraryApiError, match=str(status)) as caught:
        fetch(fake_library)
    assert caught.value.retryable is False


def test_200이_아닌_성공_상태도_실패(fake_library):
    fake_library.status = 204
    fake_library.body = b""
    with pytest.raises(LibraryApiError):
        fetch(fake_library)


def test_리다이렉트는_따라가지_않음(fake_library):
    fake_library.status = 302
    fake_library.headers = {"Location": fake_library.url + "?moved=1"}
    with pytest.raises(LibraryApiError, match="리다이렉트") as caught:
        fetch(fake_library)
    assert caught.value.retryable is False
    assert len(fake_library.requests) == 1  # 옮긴 주소로 다시 가지 않음 (키가 다른 곳으로 가지 않게)


def test_시간_초과는_재시도_가능(fake_library):
    fake_library.delay = 0.6
    started = time.perf_counter()
    with pytest.raises(LibraryApiError, match="시간 초과") as caught:
        fetch(fake_library, timeout=0.2)
    assert caught.value.retryable is True
    assert time.perf_counter() - started < 0.55  # 응답을 기다리지 않고 제한 시간에 포기


def test_연결_실패는_재시도_가능():
    # 윈도우는 닫힌 포트도 약 2초 동안 다시 시도한 뒤 거절한다 → 제한 시간을 넉넉히 5초로 (test_ai_taste 와 같음)
    with pytest.raises(LibraryApiError, match="연결 실패") as caught:
        fetch_book_exist(FAKE_KEY, ISBN, timeout=5.0, base_url=closed_port_url())
    assert caught.value.retryable is True


def test_응답이_너무_크면_실패(fake_library):
    fake_library.body = b"{" + b" " * (20 * 1024) + b"}"
    with pytest.raises(LibraryApiError, match="너무 큼"):
        fetch(fake_library)


@pytest.mark.parametrize("body", [b"not json", b"\xff\xfe", b"", b"<html>error</html>"])
def test_JSON이_아니면_실패(fake_library, body):
    fake_library.body = body
    with pytest.raises(LibraryApiError, match="JSON") as caught:
        fetch(fake_library)
    assert caught.value.retryable is False


def test_HTTP_200인데_result가_없으면_실패(fake_library):
    fake_library.body = {"response": {"error": "잘못된 요청"}}
    with pytest.raises(LibraryApiError, match="result"):
        fetch(fake_library)


def test_HTTP_200인데_Y_N이_아니면_실패(fake_library):
    fake_library.body = ok_body(has_book="unknown")
    with pytest.raises(LibraryApiError, match="Y/N"):
        fetch(fake_library)


# ---------- 키가 로그 · 오류 문장에 나오지 않음 ----------


def _failure_cases(fake):
    """(이름, 가짜 서버를 실패하게 바꾸는 함수, 부를 주소)"""
    def http_500():
        fake.status = 500

    def redirect():
        fake.status = 302
        fake.headers = {"Location": fake.url}

    def not_json():
        fake.body = b"<html>" + FAKE_KEY.encode() + b"</html>"  # 받은 내용에 키가 섞여 와도 남기지 않음

    def bad_shape():
        fake.body = {"response": {"error": FAKE_KEY}}

    def timeout():
        fake.delay = 0.5

    return [("500", http_500, fake.url), ("redirect", redirect, fake.url), ("not json", not_json, fake.url),
            ("bad shape", bad_shape, fake.url), ("timeout", timeout, fake.url),
            ("connect", lambda: None, closed_port_url())]


def test_실패해도_키_주소가_오류_로그에_안_나옴(fake_library, caplog):
    for name, make_fail, url in _failure_cases(fake_library):
        fake_library.status, fake_library.body, fake_library.delay, fake_library.headers = 200, ok_body(), 0.0, {}
        make_fail()
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            with pytest.raises(LibraryApiError) as caught:
                fetch_book_exist(FAKE_KEY, ISBN, timeout=0.2, base_url=url)
        text = error_text(caught.value)
        assert FAKE_KEY not in text, name
        assert "authKey" not in text, name
        assert ISBN not in text, name
        assert FAKE_KEY not in caplog.text, name
        assert "authKey" not in caplog.text, name
        assert ISBN not in caplog.text, name
        assert "정보나루 호출 실패" in caplog.text, name  # 종류는 남김


def test_성공_로그에도_키_ISBN이_안_나옴(fake_library, caplog):
    with caplog.at_level(logging.DEBUG):
        fetch(fake_library)
    assert "정보나루 응답 받음" in caplog.text
    assert FAKE_KEY not in caplog.text
    assert ISBN not in caplog.text
