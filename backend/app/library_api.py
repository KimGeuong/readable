"""정보나루 bookExist(도서관별 도서 소장 여부 · 대출 가능 여부) 호출부 + 응답 검사 (L10 2단계)

규격 (작업지시서 0, 12/01 VM 에서 실제 확인)
  GET https://data4library.kr/api/bookExist?authKey=<키>&libCode=111467&isbn13=<13자리>&format=json
  응답: {"response": {"request": {...}, "result": {"hasBook": "Y", "loanAvailable": "Y"}}}
  오류 형식은 아직 확인 전 → HTTP 200 이어도 result 가 없거나 값이 Y/N 이 아니면 **실패**로 본다
  loanAvailable 은 "조회일 전날" 대출 상태 (정보나루 2020 공지) → 화면에 "실시간"이라고 쓰지 않음

이 파일이 하는 일 (ai_taste.py 와 같은 틀)
  1) 주소 만들기 (키는 주소의 ? 뒤에 들어감 → 이 주소는 절대 로그 · 오류 메시지에 넣지 않는다)
  2) HTTP 호출 (표준 라이브러리 urllib 만, 한 번 3초 제한, 응답 16KB 상한, 리다이렉트 · 프록시 안 씀)
  3) 응답 검사 (check_book_exist): hasBook · loanAvailable 이 둘 다 "Y"/"N" 이 아니면 실패
  실패는 모두 LibraryApiError. 메시지는 오류 "종류"만, retryable = 시간 초과 · 연결 실패만 True
  (재시도 · 하루 호출 수 · 캐시는 3단계 app/availability.py 에서)

⚠️ 로그에는 오류 종류 · 걸린 시간만. 키 · 주소 · 받은 내용은 남기지 않는다.
"""
import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any
from urllib.parse import urlencode

from app.taste_model import _valid_isbn

logger = logging.getLogger(__name__)

BOOK_EXIST_URL = "https://data4library.kr/api/bookExist"
LOAN_LIB_CODE = "111467"  # 정보나루 도서관 코드 (마포중앙도서관, 작업지시서 0)
CALL_TIMEOUT_SECONDS = 3.0  # 한 번 호출 제한 시간 (연결 · 읽기 각각, 결정기록 L10 ④)
MAX_RESPONSE_BYTES = 16 * 1024  # 응답 크기 상한 (정상 응답은 200바이트 정도라서 넉넉함)
YES_NO = ("Y", "N")


class LibraryApiError(Exception):
    """정보나루 호출 실패. 메시지는 오류 "종류"만 (주소 · 키 · 받은 내용은 넣지 않음)

    retryable: 다시 불러 볼 가치가 있는 실패인지 (시간 초과 · 연결 실패만 True, 김경 결정 12/02)
    """

    def __init__(self, kind: str, retryable: bool = False):
        super().__init__(kind)
        self.kind = kind
        self.retryable = retryable


@dataclass(frozen=True)
class BookExistResult:
    """검사를 통과한 조회 결과 (둘 다 "Y" 또는 "N")"""
    has_book: str
    loan_available: str


# ---------------------------------------------------------------------------
# 1) 주소 만들기
# ---------------------------------------------------------------------------


def book_exist_url(api_key: str, isbn13: str, lib_code: str = LOAN_LIB_CODE, base_url: str = BOOK_EXIST_URL) -> str:
    """부를 주소. 값은 urlencode 가 안전하게 바꿔 넣는다 (글자를 이어 붙이지 않음)

    ⚠️ 키가 들어 있는 주소라서 돌려받은 값을 로그 · 오류 메시지 · 응답에 넣으면 안 된다
    isbn13 은 13자리 숫자 글자만 받는다 (이상한 값이 주소에 섞이지 않게)
    """
    if not _valid_isbn(isbn13):
        raise ValueError("isbn13 은 13자리 숫자 글자여야 합니다.")
    query = urlencode({"authKey": api_key, "libCode": lib_code, "isbn13": isbn13, "format": "json"})
    return f"{base_url}?{query}"


# ---------------------------------------------------------------------------
# 2) 응답 검사
# ---------------------------------------------------------------------------


def check_book_exist(raw: Any) -> BookExistResult:
    """정보나루 응답(JSON 을 읽은 값)을 검사한다. 어기면 LibraryApiError (재시도 안 함)

    - raw · response · result 가 모두 객체
    - result.hasBook · result.loanAvailable 이 둘 다 "Y" 또는 "N" (소문자 · 공백 · 빈 글자 · 숫자 모두 실패)
    - 모르는 칸은 무시
    오류 메시지에는 "어느 검사에 걸렸는지"만 (받은 값은 넣지 않음)
    """
    if not isinstance(raw, dict):
        raise LibraryApiError("응답이 객체가 아님")
    response = raw.get("response")
    if not isinstance(response, dict):
        raise LibraryApiError("response 가 객체가 아님")
    result = response.get("result")
    if not isinstance(result, dict):
        raise LibraryApiError("result 가 없음")
    has_book = result.get("hasBook")
    loan_available = result.get("loanAvailable")
    if has_book not in YES_NO or loan_available not in YES_NO:
        raise LibraryApiError("hasBook · loanAvailable 이 Y/N 이 아님")
    return BookExistResult(has_book=has_book, loan_available=loan_available)


# ---------------------------------------------------------------------------
# 3) HTTP 호출
# ---------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """리다이렉트(3xx)를 따라가지 않는다 → 키가 든 주소가 다른 곳으로 가지 않게. 3xx 는 오류로"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# ProxyHandler({}): 컴퓨터의 프록시 설정을 쓰지 않는다 (키가 프록시를 거치지 않게, ai_taste.py 와 같음)
_OPENER = urllib.request.build_opener(_NoRedirect(), urllib.request.ProxyHandler({}))


def _status_kind(status: int) -> str:
    if 300 <= status < 400:
        return f"리다이렉트({status})"
    return f"HTTP 오류({status})"


def _is_timeout(error: BaseException) -> bool:
    """시간 초과인지 (urllib 은 연결 중이면 URLError 안에, 읽는 중이면 TimeoutError 그대로 낸다)"""
    reason = getattr(error, "reason", None)
    return isinstance(error, TimeoutError) or isinstance(reason, TimeoutError)


def fetch_book_exist(
    api_key: str,
    isbn13: str,
    timeout: float = CALL_TIMEOUT_SECONDS,
    base_url: str = BOOK_EXIST_URL,
) -> BookExistResult:
    """정보나루를 **한 번** 부르고 검사한 결과를 돌려준다. 실패하면 LibraryApiError

    base_url 은 테스트에서 가짜 서버 주소를 넣을 때만 바꾼다 (요청에서 주소를 받지 않음)
    `from None`: 원래 예외(주소가 든 HTTPError 등)를 오류 내용에 이어 붙이지 않는다
    """
    started = time.perf_counter()
    # Accept 는 */* (5단계 실제 확인 12/02): "application/json" 을 보내면 정보나루가 406(Not Acceptable, text/html)으로 거절,
    #   */* 이면 200 (application/json). JSON 인지는 아래에서 직접 검사
    request = urllib.request.Request(
        book_exist_url(api_key, isbn13, base_url=base_url),
        method="GET",
        headers={"Accept": "*/*"},
    )
    try:
        try:
            with _OPENER.open(request, timeout=timeout) as response:
                if response.status != 200:
                    raise LibraryApiError(_status_kind(response.status))
                data = response.read(MAX_RESPONSE_BYTES + 1)  # 상한보다 1바이트만 더 읽어 보고 넘으면 거절
        except urllib.error.HTTPError as error:  # 4xx · 5xx · 따라가지 않은 3xx
            error.close()
            raise LibraryApiError(_status_kind(error.code)) from None
        except LibraryApiError:
            raise
        except (urllib.error.URLError, OSError, HTTPException) as error:  # 시간 초과 · 연결 실패 · 연결 끊김
            kind = "시간 초과" if _is_timeout(error) else "연결 실패"
            raise LibraryApiError(kind, retryable=True) from None

        if len(data) > MAX_RESPONSE_BYTES:
            raise LibraryApiError("응답이 너무 큼")
        try:
            raw = json.loads(data)
        except ValueError:  # JSON 이 아니거나 UTF-8 이 아님
            raise LibraryApiError("응답이 JSON 이 아님") from None
        result = check_book_exist(raw)
    except LibraryApiError as error:
        # 오류 종류만 남긴다. 키 · 주소 · ISBN · 응답 내용은 남기지 않음
        logger.warning("정보나루 호출 실패 (%s), %dms", error.kind, int((time.perf_counter() - started) * 1000))
        raise
    logger.info("정보나루 응답 받음, %dms", int((time.perf_counter() - started) * 1000))
    return result
