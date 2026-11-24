"""접속 로그에서 구글 로그인 주소의 값 가리기 (구글 로그인 L2 6단계)

문제: uvicorn(서버 실행기)은 요청마다 접속 로그를 한 줄 남기는데, 주소의 ? 뒤 값까지 그대로 적는다.
  예) "GET /api/auth/google/callback?code=4/0Ab…&state=… HTTP/1.1" 302
  구글이 돌려보내는 code·state 가 docker compose logs 에 그대로 남는다.
  (code 는 한 번만 쓸 수 있고 PKCE 로 보호되지만, CLAUDE.md "구글 관련 값은 로그에 남기지 않는다")

해결: uvicorn 접속 로그("uvicorn.access")에 필터를 달아, /api/auth/google/ 주소면 ? 뒤를 "(가림)"으로 바꾼다.
  예) "GET /api/auth/google/callback?(가림) HTTP/1.1" 302
  - 주소·상태 코드는 그대로 남아서 "구글에서 돌아왔고 302로 보냈다"는 것은 확인할 수 있다.
  - 다른 주소의 로그는 바꾸지 않는다.

logging.Filter: 로그 한 줄이 출력되기 직전에 거치는 검문소. 내용을 바꾸거나 출력을 막을 수 있다.
"""
import logging

ACCESS_LOGGER_NAME = "uvicorn.access"
REDACTED_PATH_PREFIX = "/api/auth/google/"
REDACTED_MARK = "(가림)"


def redact_path(path: str) -> str:
    """구글 로그인 주소면 ? 뒤를 가린다 (다른 주소는 그대로)"""
    if path.startswith(REDACTED_PATH_PREFIX) and "?" in path:
        return path.split("?", 1)[0] + "?" + REDACTED_MARK
    return path


class RedactGoogleQueryFilter(logging.Filter):
    """uvicorn 접속 로그의 주소 칸에서 구글 로그인 값 가리기

    uvicorn 접속 로그 한 줄의 재료(record.args) = (접속한 주소, 방식, 요청 주소, HTTP 버전, 상태 코드).
    세 번째 "요청 주소"만 바꾼다.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            redacted = redact_path(args[2])
            if redacted != args[2]:
                record.args = args[:2] + (redacted,) + args[3:]
        return True  # 줄 자체는 항상 남긴다 (가리기만 함)


def install_access_log_filter() -> None:
    """uvicorn 접속 로그에 필터 달기 (여러 번 불러도 한 번만 달림)"""
    logger = logging.getLogger(ACCESS_LOGGER_NAME)
    if not any(isinstance(f, RedactGoogleQueryFilter) for f in logger.filters):
        logger.addFilter(RedactGoogleQueryFilter())
