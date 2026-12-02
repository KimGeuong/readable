"""진짜 취향 AI 호출부 + 응답 검사 (L9.2 2단계)

AI팀과 합의한 규격 (12/01, 작업지시서 0)
  POST {IREAD_TASTE_API_URL}/recommend, 헤더 X-API-Key: {IREAD_API_KEY}
  요청: {"query": "…", "genres": [] 또는 ["GB0x"], "moods": [SB…] 0~3, "topics": [MB…] 0~3,
         "exclude_isbns": [], "top_k": 50}
  응답: {"results": [{"isbn13": "…", "taste_score": 0.93}, …]}  (점수 0~1, ISBN 중복 없음, 최대 top_k 권, 없으면 [])
  L9.5: top_k 는 1~100 (장르를 골랐을 때 첫 호출만 100, 나머지는 50)
  오류: 401 키 틀림 · 422 요청 값 오류 · 503 모델 준비 안 됨

이 파일이 하는 일
  1) 요청 JSON 만들기 (moods · topics 는 앞 3개만 — 김경 결정 12/01)
  2) HTTP 호출 (표준 라이브러리 urllib 만, 한 번 7초 제한, 응답 64KB 상한, 리다이렉트 · 프록시 안 씀)
  3) 응답 검사 (check_ai_output): 하나라도 어기면 **전체 거절** → TasteOutputError → router 가 503
  4) 호출 실패(401 · 422 · 503 · 시간 초과 · 연결 실패 …)도 TasteApiError(= TasteOutputError 의 한 종류) → 503
     가짜 AI(ml_mock)로 몰래 바꿔 보여 주지 않는다

⚠️ 로그에는 오류 종류 · 결과 권수 · 걸린 시간만. 검색 문장 · 키 · AI 응답 내용은 남기지 않는다.
"""
import json
import logging
import time
import urllib.error
import urllib.request
from http.client import HTTPException
from typing import Any

from app.config import TasteApiSettings
from app.taste_model import (
    MAX_CANDIDATES,
    STATUS_SUCCESS,
    TasteCandidate,
    TasteOutputError,
    TasteRequest,
    TasteResponse,
    _valid_isbn,
    _valid_score,
)

logger = logging.getLogger(__name__)

CALL_TIMEOUT_SECONDS = 7.0  # 한 번 호출 제한 시간 (연결 · 읽기 각각, 김경 결정 12/01)
TOTAL_TIMEOUT_SECONDS = 8.0  # 장르별 호출 전체 제한 시간 (3단계 병렬 호출에서 씀, 화면 제한 10초 안)
MAX_RESPONSE_BYTES = 64 * 1024  # 응답 크기 상한 (50권이면 약 3KB라서 넉넉함)
MAX_BUTTONS = 3  # AI 가 받는 moods · topics 최대 개수 (규격 0~3개)
# AI 규격의 top_k 최대 (1~100). L9.5: 장르를 골랐을 때 첫 호출은 100권 → 응답 검사 상한도 100
#   (taste_model.MAX_CANDIDATES 50 은 ml_mock · 가짜 모델용이라 그대로)
AI_MAX_TOP_K = 100
AI_VERSION_LABEL = "ai"  # AI 응답에는 버전 칸이 없어서, 로그용으로 이 이름을 씀


class TasteApiError(TasteOutputError):
    """취향 AI 호출 실패. 메시지는 오류 "종류"만 (주소 · 키 · 받은 내용은 넣지 않음)

    TasteOutputError 의 한 종류라서 router 의 503 처리가 그대로 잡는다 (router 수정 없음)
    """


# ---------------------------------------------------------------------------
# 1) 요청 만들기
# ---------------------------------------------------------------------------


def ai_request_json(request: TasteRequest) -> dict:
    """취향 모델 요청 → AI 규격 JSON

    moods · topics: 설문 → 추가 질문 답 순서로 합치고 중복을 뺀 목록(build_taste_request)에서 **앞 3개만**
      (AI 는 0~3개만 받음. 넘으면 422 → 503 이 되므로, 김경 결정 12/01. ml_mock 은 그대로 전부 씀)
    exclude_isbns: 재검색 기능이 없어서 늘 [] (칸은 보냄)
    """
    return {
        "query": request.query,
        "genres": list(request.genres),
        "moods": list(request.moods[:MAX_BUTTONS]),
        "topics": list(request.topics[:MAX_BUTTONS]),
        "exclude_isbns": [],
        "top_k": request.top_k,
    }


# ---------------------------------------------------------------------------
# 2) 응답 검사 (하나라도 어기면 전체 거절)
# ---------------------------------------------------------------------------


def check_ai_output(raw: Any, limit: int = MAX_CANDIDATES) -> TasteResponse:
    """AI 응답(JSON 을 읽은 값)을 검사해서 TasteResponse 로 돌려준다. 하나라도 어기면 TasteOutputError

    - 객체이고 results 는 목록, 최대 limit(50)개
    - 후보마다: 객체, isbn13 은 13자리 숫자 글자, taste_score 는 0~1 숫자 (bool · NaN · 무한대 · 글자 거절)
    - isbn13 중복 금지
    - 모르는 칸은 무시 (AI팀이 칸을 추가해도 안 깨지게)
    - 순서는 검사하지 않는다 (추천기가 점수로 다시 정렬함). rank 는 받은 순서대로 1부터 붙임
    오류 메시지에는 "어느 검사에 걸렸는지"만 (받은 값은 넣지 않음, L5 와 같은 방식)
    """
    if not isinstance(raw, dict):
        raise TasteOutputError("응답이 객체가 아님")
    results = raw.get("results")
    if not isinstance(results, list):
        raise TasteOutputError("results 가 목록이 아님")
    if len(results) > limit:
        raise TasteOutputError("results 가 최대 개수를 넘음")

    kept: list[TasteCandidate] = []
    seen: set[str] = set()
    for position, item in enumerate(results, start=1):
        if not isinstance(item, dict):
            raise TasteOutputError("후보가 객체가 아님")
        isbn13 = item.get("isbn13")
        if not _valid_isbn(isbn13):
            raise TasteOutputError("isbn13 이 13자리 숫자 글자가 아님")
        if isbn13 in seen:
            raise TasteOutputError("isbn13 이 중복됨")
        seen.add(isbn13)
        score = item.get("taste_score")
        if not _valid_score(score):
            raise TasteOutputError("taste_score 가 0~1 숫자가 아님")
        kept.append(TasteCandidate(isbn13=isbn13, preference_score=float(score), rank=position))

    return TasteResponse(
        status=STATUS_SUCCESS,
        model_version=AI_VERSION_LABEL,
        dataset_version=AI_VERSION_LABEL,
        candidate_count=len(kept),
        candidates=kept,
    )


# ---------------------------------------------------------------------------
# 3) HTTP 호출
# ---------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """리다이렉트(다른 주소로 가라는 3xx 응답)를 따라가지 않는다 → 키가 다른 곳으로 가지 않게. 3xx 는 오류로"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# ProxyHandler({}): 컴퓨터의 프록시 설정을 쓰지 않는다 (키가 프록시를 거치지 않고, 테스트 결과가 PC마다 같게)
_OPENER = urllib.request.build_opener(_NoRedirect(), urllib.request.ProxyHandler({}))

# AI 가 보낸 HTTP 오류 상태 → 로그에 남길 오류 종류
_STATUS_KIND = {401: "키 틀림(401)", 422: "요청 값 오류(422)", 503: "모델 준비 안 됨(503)"}


def _status_kind(status: int) -> str:
    if status in _STATUS_KIND:
        return _STATUS_KIND[status]
    if 300 <= status < 400:
        return f"리다이렉트({status})"
    return f"HTTP 오류({status})"


def _is_timeout(error: BaseException) -> bool:
    """시간 초과인지 (urllib 은 연결 중이면 URLError 안에, 읽는 중이면 TimeoutError 그대로 낸다)"""
    reason = getattr(error, "reason", None)
    return isinstance(error, TimeoutError) or isinstance(reason, TimeoutError)


def post_recommend(settings: TasteApiSettings, payload: dict, timeout: float = CALL_TIMEOUT_SECONDS) -> Any:
    """AI 에 한 번 POST 하고 받은 JSON 을 읽어 돌려준다. 실패하면 TasteApiError / TasteOutputError

    주소는 .env 값(settings)만 쓴다 (요청에서 주소를 받지 않음)
    """
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        settings.recommend_url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", "X-API-Key": settings.api_key},
    )
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            if response.status != 200:
                raise TasteApiError(_status_kind(response.status))
            data = response.read(MAX_RESPONSE_BYTES + 1)  # 상한보다 1바이트만 더 읽어 보고 넘으면 거절
    except urllib.error.HTTPError as error:  # 4xx · 5xx · 따라가지 않은 3xx
        error.close()
        raise TasteApiError(_status_kind(error.code)) from None
    except TasteApiError:
        raise
    except (urllib.error.URLError, OSError, HTTPException) as error:  # 시간 초과 · 연결 실패 · 연결 끊김
        raise TasteApiError("시간 초과" if _is_timeout(error) else "연결 실패") from None

    if len(data) > MAX_RESPONSE_BYTES:
        raise TasteOutputError("응답이 너무 큼")
    try:
        return json.loads(data)
    except ValueError:  # JSON 이 아니거나 UTF-8 이 아님
        raise TasteOutputError("응답이 JSON 이 아님") from None


class AiTasteClient:
    """진짜 취향 AI 한 번 부르기 = 요청 만들기 → HTTP 호출 → 응답 검사

    DB 를 쓰지 않는다 → 3단계에서 장르별로 동시에(스레드) 불러도 안전
    """

    def __init__(self, settings: TasteApiSettings, call_timeout: float = CALL_TIMEOUT_SECONDS):
        self.settings = settings
        self.call_timeout = call_timeout

    def ask(self, request: TasteRequest) -> TasteResponse:
        started = time.perf_counter()
        try:
            raw = post_recommend(self.settings, ai_request_json(request), self.call_timeout)
            response = check_ai_output(raw, limit=min(max(request.top_k, 0), AI_MAX_TOP_K))
        except TasteOutputError as error:
            # 오류 종류(검사 이름)만 남긴다. 문장 · 키 · 응답 내용은 남기지 않음
            logger.warning("취향 AI 호출 실패 (%s), %dms", error, int((time.perf_counter() - started) * 1000))
            raise
        logger.info("취향 AI 응답: %d권, %dms", response.candidate_count, int((time.perf_counter() - started) * 1000))
        return response
