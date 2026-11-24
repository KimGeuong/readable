"""구글 로그인(L2) 6단계: 접속 로그에서 구글 로그인 주소의 값(code·state) 가리기"""
import logging

import pytest

import app.main  # noqa: F401  (앱을 불러오면 필터가 달린다)
from app.log_filter import ACCESS_LOGGER_NAME, RedactGoogleQueryFilter, install_access_log_filter, redact_path

FAKE_CODE = "4/0AbCdEf-fake-code"
FAKE_STATE = "fake-state-value"


def _access_record(path: str) -> logging.LogRecord:
    """uvicorn 이 만드는 접속 로그 한 줄과 같은 모양"""
    return logging.LogRecord(
        name=ACCESS_LOGGER_NAME,
        level=logging.INFO,
        pathname=__file__,
        lineno=0,
        msg='%s - "%s %s HTTP/%s" %d',
        args=("172.18.0.1:5000", "GET", path, "1.1", 302),
        exc_info=None,
    )


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (f"/api/auth/google/callback?code={FAKE_CODE}&state={FAKE_STATE}", "/api/auth/google/callback?(가림)"),
        ("/api/auth/google/callback?error=access_denied&state=x", "/api/auth/google/callback?(가림)"),
        ("/api/auth/google/start?remember=1", "/api/auth/google/start?(가림)"),
        ("/api/auth/google/enabled", "/api/auth/google/enabled"),  # ? 가 없으면 그대로
        ("/api/books/9790000000001", "/api/books/9790000000001"),  # 다른 주소는 그대로
        ("/api/recommend?x=1", "/api/recommend?x=1"),
    ],
)
def test_redact_path(path, expected):
    assert redact_path(path) == expected


def test_filter_hides_code_and_state_in_access_log():
    record = _access_record(f"/api/auth/google/callback?code={FAKE_CODE}&state={FAKE_STATE}")
    assert RedactGoogleQueryFilter().filter(record) is True  # 줄은 남김
    message = record.getMessage()
    assert FAKE_CODE not in message and FAKE_STATE not in message
    assert message == '172.18.0.1:5000 - "GET /api/auth/google/callback?(가림) HTTP/1.1" 302'


def test_filter_keeps_other_lines():
    record = _access_record("/api/books/9790000000001")
    RedactGoogleQueryFilter().filter(record)
    assert record.getMessage() == '172.18.0.1:5000 - "GET /api/books/9790000000001 HTTP/1.1" 302'


def test_filter_ignores_other_shapes():
    """모양이 다른 로그(인자 없음 등)는 건드리지 않고 그대로 남긴다"""
    record = logging.LogRecord(ACCESS_LOGGER_NAME, logging.INFO, __file__, 0, "서버 시작", None, None)
    assert RedactGoogleQueryFilter().filter(record) is True
    assert record.getMessage() == "서버 시작"


def test_filter_is_installed_once_on_uvicorn_access_logger():
    install_access_log_filter()  # 여러 번 불러도
    install_access_log_filter()
    filters = [f for f in logging.getLogger(ACCESS_LOGGER_NAME).filters if isinstance(f, RedactGoogleQueryFilter)]
    assert len(filters) == 1


def test_logged_line_through_logger_is_redacted(caplog):
    """실제로 uvicorn.access 로거로 남긴 줄에도 code 가 없다"""
    logger = logging.getLogger(ACCESS_LOGGER_NAME)
    with caplog.at_level(logging.INFO, logger=ACCESS_LOGGER_NAME):
        logger.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:1", "GET",
                    f"/api/auth/google/callback?code={FAKE_CODE}&state={FAKE_STATE}", "1.1", 302)
    assert FAKE_CODE not in caplog.text
    assert "/api/auth/google/callback?(가림)" in caplog.text
