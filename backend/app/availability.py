"""추천 책 대출 가능 여부: 캐시 · 하루 상한 · 재시도 · 중복 합치기 (L10 3단계)

새 API(GET /api/availability)가 부르는 곳. 책마다 이렇게 정한다 (작업지시서 2장, 결정기록 L10)
  1) 기능 꺼짐(키 없음)            → 모두 "상태 확인 불가"(unknown), 외부 호출 0
  2) 실데이터 추천 후보(LOW)가 아님 → unknown, 외부 호출 0  ([샘플] 책 · HIGH · DB 에 없는 ISBN)
  3) 캐시가 아직 유효(12시간)      → 그 값 그대로, 외부 호출 0
  4) 10분 안에 실패했던 책          → 이전 성공 값("이전 기준") 또는 unknown, 외부 호출 0
  5) 그 밖                          → 정보나루 호출 (하루 상한 · 재시도 · 중복 합치기)

정보나루 호출 규칙
  - 부르기 "전에" 하루 호출 수를 한 칸 올린다. 상한이면 부르지 않음 (재시도도 셈)
  - 시간 초과 · 연결 실패만 1번 다시 부름. 한 번 3초, 요청 전체 8초
  - 성공: 8칸 모두 저장. 실패: sync_status · last_attempt_at 만 (성공 값은 절대 덮어쓰지 않음)
  - 같은 ISBN 을 여러 요청이 동시에 물으면 외부 호출은 한 번만 (먼저 온 요청이 부르고, 나머지는 기다렸다 결과를 나눠 받음)
    → 서버 메모리의 잠금으로 함. uvicorn 프로세스가 1개라서 충분 (결정기록 L10 ⑧)

DB 는 요청 스레드에서만 쓴다 (DB 세션은 여러 스레드가 같이 쓰면 안 됨). 다른 스레드는 정보나루 HTTP 호출만 한다.
⚠️ 로그에는 권수 · 횟수 · 걸린 시간만. ISBN · 키는 남기지 않는다.
"""
import logging
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import as_utc, utc_now
from app.config import LibraryApiSettings
from app.library_api import (
    CALL_TIMEOUT_SECONDS,
    LOAN_LIB_CODE,
    YES_NO,
    BookExistResult,
    LibraryApiError,
    fetch_book_exist,
)
from app.models import AvailabilityCallCount, Book, BookAvailability
from app.recommender import SOURCE_GROUP_LOW

logger = logging.getLogger(__name__)

MAX_ISBNS = 5  # 한 요청에 물을 수 있는 최대 권수 (결과 카드 5장)
CACHE_HOURS = 12  # 성공 값 유효 시간 (결정기록 L10 ③)
FAIL_COOLDOWN_MINUTES = 10  # 실패한 책은 이 시간 동안 다시 부르지 않음 (결정기록 L10 ⑧)
MAX_ATTEMPTS = 2  # 처음 1번 + 재시도 1번 (시간 초과 · 연결 실패만, 결정기록 L10 ④)
TOTAL_TIMEOUT_SECONDS = 8.0  # 요청 전체 제한 시간 (화면 10초 안)
MIN_CALL_SECONDS = 0.05  # 남은 시간이 이보다 적으면 새로 부르지 않음
KST = timezone(timedelta(hours=9))  # 한국 시간 (서머타임 없음 → 고정 +9시간, 결정기록 L10 ⑤)

SYNC_SUCCESS = "success"
SYNC_FAILED = "failed"

# 화면에 보낼 상태 4가지
AVAILABLE = "available"  # 소장 Y · 대출 Y → 대출 가능 (조회 기준)
UNAVAILABLE = "unavailable"  # 소장 Y · 대출 N → 대출 불가 (조회 기준)
CHECK_HOLDING = "check_holding"  # 소장 N → 소장 확인 필요
UNKNOWN = "unknown"  # 결과 없음 → 상태 확인 불가


@dataclass(frozen=True)
class AvailabilityResult:
    """책 한 권의 답 (API 응답 한 줄)"""
    isbn13: str
    status: str
    checked_at: datetime | None  # 그 값을 정보나루에서 받은 시각 (UTC). unknown 이면 None
    stale: bool  # 이번에 새로 못 받고 이전 성공 값을 보여 주는 중이면 True ("그때 기준")


def unknown(isbn13: str) -> AvailabilityResult:
    return AvailabilityResult(isbn13=isbn13, status=UNKNOWN, checked_at=None, stale=False)


def status_of(has_book: str | None, loan_available: str | None) -> str:
    """정보나루 값 2개 → 상태 4가지. Y/N 이 아니면 unknown (실패를 "대출 불가"로 보이지 않게)"""
    if has_book == "N":
        return CHECK_HOLDING
    if has_book == "Y" and loan_available == "Y":
        return AVAILABLE
    if has_book == "Y" and loan_available == "N":
        return UNAVAILABLE
    return UNKNOWN


def kst_day(now: datetime) -> date:
    """하루 호출 수를 세는 날짜 = 한국 시간 날짜 (KST 0시에 바뀜)"""
    return as_utc(now).astimezone(KST).date()


# ---------------------------------------------------------------------------
# 캐시 표 읽기 · 쓰기
# ---------------------------------------------------------------------------


def _has_success(row: BookAvailability | None) -> bool:
    """한 번이라도 성공한 값이 있는지"""
    return (
        row is not None
        and row.checked_at is not None
        and row.has_book in YES_NO
        and row.loan_available in YES_NO
    )


def is_fresh(row: BookAvailability | None, now: datetime) -> bool:
    """성공 값이 아직 유효한지 (expires_at 이 지금보다 뒤)"""
    return _has_success(row) and row.expires_at is not None and as_utc(row.expires_at) > now


def is_cooling_down(row: BookAvailability | None, now: datetime) -> bool:
    """마지막 시도가 실패였고 10분이 안 지났는지 (서버를 다시 켜도 DB 값이라 유지됨)"""
    return (
        row is not None
        and row.sync_status == SYNC_FAILED
        and now - as_utc(row.last_attempt_at) < timedelta(minutes=FAIL_COOLDOWN_MINUTES)
    )


def from_row(isbn13: str, row: BookAvailability | None, stale: bool) -> AvailabilityResult:
    """캐시 줄 → 답. 성공 값이 없으면 unknown"""
    if not _has_success(row):
        return unknown(isbn13)
    return AvailabilityResult(
        isbn13=isbn13,
        status=status_of(row.has_book, row.loan_available),
        checked_at=as_utc(row.checked_at),
        stale=stale,
    )


def load_row(db: Session, isbn13: str, fresh_read: bool = False) -> BookAvailability | None:
    """캐시 한 줄. fresh_read=True 면 이 세션이 들고 있던 값 대신 DB 에서 다시 읽음"""
    options = {"populate_existing": True} if fresh_read else {}
    return db.get(BookAvailability, (isbn13, LOAN_LIB_CODE), **options)


def _upsert(db: Session, isbn13: str, apply) -> None:
    """줄이 없으면 만들고 있으면 고친 뒤 저장. 동시에 같은 줄을 만들면(드묾) 다시 읽어서 고침"""
    for _ in range(2):
        row = load_row(db, isbn13, fresh_read=True)
        if row is None:
            row = BookAvailability(isbn13=isbn13, lib_code=LOAN_LIB_CODE)
            db.add(row)
        apply(row)
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
    raise RuntimeError("대출 상태 저장 실패")


def save_success(db: Session, isbn13: str, result: BookExistResult, checked_at: datetime) -> None:
    """성공: 8칸 모두 갱신"""
    def apply(row: BookAvailability) -> None:
        row.has_book = result.has_book
        row.loan_available = result.loan_available
        row.checked_at = checked_at
        row.expires_at = checked_at + timedelta(hours=CACHE_HOURS)
        row.sync_status = SYNC_SUCCESS
        row.last_attempt_at = checked_at

    _upsert(db, isbn13, apply)


def save_failure(db: Session, isbn13: str, attempted_at: datetime) -> None:
    """실패: sync_status · last_attempt_at 만. 성공 값(has_book · loan_available · checked_at · expires_at)은 그대로"""
    def apply(row: BookAvailability) -> None:
        row.sync_status = SYNC_FAILED
        row.last_attempt_at = attempted_at
    _upsert(db, isbn13, apply)


# ---------------------------------------------------------------------------
# 하루 호출 수
# ---------------------------------------------------------------------------


def reserve_call(db: Session, daily_limit: int, now: datetime) -> bool:
    """정보나루를 한 번 부르기 "전에" 하루 호출 수를 한 칸 올린다. 상한이면 False (부르면 안 됨)

    상한 검사와 올리기를 SQL 한 문장(UPDATE … WHERE call_count < 상한)으로 해서,
    여러 요청이 동시에 와도 상한을 넘지 않는다. 그날 줄이 없으면 0 으로 만든 뒤 다시 시도
    """
    day = kst_day(now)
    for _ in range(2):
        result = db.execute(
            update(AvailabilityCallCount)
            .where(AvailabilityCallCount.day == day, AvailabilityCallCount.call_count < daily_limit)
            .values(call_count=AvailabilityCallCount.call_count + 1, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:
            db.commit()
            return True
        exists = db.scalar(select(AvailabilityCallCount.day).where(AvailabilityCallCount.day == day))
        db.commit()
        if exists is not None:
            return False  # 그날 줄은 있는데 못 올림 = 상한
        try:
            db.add(AvailabilityCallCount(day=day, call_count=0, updated_at=now))
            db.commit()
        except IntegrityError:  # 다른 요청이 먼저 만들었음 → 다시 UPDATE
            db.rollback()
    return False


def calls_today(db: Session, now: datetime) -> int:
    """오늘(KST) 정보나루를 부른 횟수 (확인용)"""
    return db.scalar(
        select(AvailabilityCallCount.call_count).where(AvailabilityCallCount.day == kst_day(now))
    ) or 0


# ---------------------------------------------------------------------------
# 같은 ISBN 동시 요청 합치기
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Outcome:
    """먼저 온 요청이 나눠 주는 결과. result 가 None 이면 실패(또는 상한 · 시간 초과)"""
    result: BookExistResult | None
    checked_at: datetime | None


FAILED = _Outcome(result=None, checked_at=None)


class InflightCalls:
    """지금 정보나루를 부르는 중인 ISBN 목록 (서버 메모리)

    claim(): 처음 온 요청은 "부를 사람"(True), 같은 ISBN 으로 뒤에 온 요청은 같은 Future 를 받아 기다림(False)
    finish(): 부른 사람이 결과를 넣으면 기다리던 요청이 모두 같은 결과를 받는다
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._calls: dict[str, Future] = {}

    def claim(self, isbn13: str) -> tuple[Future, bool]:
        with self._lock:
            future = self._calls.get(isbn13)
            if future is not None:
                return future, False
            future = Future()
            self._calls[isbn13] = future
            return future, True

    def finish(self, isbn13: str, future: Future, outcome: _Outcome) -> None:
        with self._lock:
            if self._calls.get(isbn13) is future:
                del self._calls[isbn13]
        if not future.done():
            future.set_result(outcome)


_INFLIGHT = InflightCalls()


# ---------------------------------------------------------------------------
# 정보나루 부르기 (재시도 · 전체 제한 시간)
# ---------------------------------------------------------------------------


def _call_leaders(db, isbns, settings, fetch, deadline, counter) -> dict[str, _Outcome]:
    """이 요청이 "부를 사람"이 된 ISBN 들을 동시에 부른다. DB 는 이 함수(요청 스레드)에서만 씀"""
    outcomes: dict[str, _Outcome] = {}
    pending: dict[Future, tuple[str, int]] = {}  # 부르는 중 → (ISBN, 몇 번째 시도)
    executor = ThreadPoolExecutor(max_workers=MAX_ISBNS)

    def start(isbn13: str, attempt: int) -> bool:
        remaining = deadline - time.monotonic()
        if remaining < MIN_CALL_SECONDS:
            return False
        if not reserve_call(db, settings.daily_limit, utc_now()):
            counter["limit"] += 1
            return False
        counter["calls"] += 1
        timeout = min(CALL_TIMEOUT_SECONDS, remaining)
        pending[executor.submit(fetch, settings.api_key, isbn13, timeout)] = (isbn13, attempt)
        return True

    try:
        for isbn13 in isbns:
            # 기다리는 사이 다른 요청이 막 저장했을 수 있음 → DB 에서 다시 읽어 유효하면 부르지 않음
            row = load_row(db, isbn13, fresh_read=True)
            if is_fresh(row, utc_now()):
                outcomes[isbn13] = _Outcome(
                    BookExistResult(row.has_book, row.loan_available), as_utc(row.checked_at)
                )
            elif not start(isbn13, 1):
                outcomes[isbn13] = FAILED  # 상한 · 시간 없음: 부르지 않았으니 실패 기록도 남기지 않음

        while pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            done, _ = wait(list(pending), timeout=remaining, return_when=FIRST_COMPLETED)
            for future in done:
                isbn13, attempt = pending.pop(future)
                try:
                    result = future.result()
                except LibraryApiError as error:
                    if error.retryable and attempt < MAX_ATTEMPTS and start(isbn13, attempt + 1):
                        continue  # 다시 부르는 중
                    save_failure(db, isbn13, utc_now())
                    outcomes[isbn13] = FAILED
                except Exception as error:  # 예상 못 한 오류도 실패로 (종류 이름만 남김)
                    logger.warning("정보나루 호출 중 예상 못 한 오류 (%s)", type(error).__name__)
                    save_failure(db, isbn13, utc_now())
                    outcomes[isbn13] = FAILED
                else:
                    checked_at = utc_now()
                    save_success(db, isbn13, result, checked_at)
                    outcomes[isbn13] = _Outcome(result, checked_at)

        # 전체 제한 시간 안에 못 끝난 호출: 실패로 기록 (나중에 답이 와도 쓰지 않음)
        for isbn13, _attempt in pending.values():
            counter["timeout"] += 1
            save_failure(db, isbn13, utc_now())
            outcomes[isbn13] = FAILED
    finally:
        # 끝나지 않은 HTTP 호출을 기다리지 않음 (각 호출은 자기 제한 시간 3초 안에 스스로 끝남)
        executor.shutdown(wait=False, cancel_futures=True)
    return outcomes


def _answer(isbn13: str, outcome: _Outcome, row: BookAvailability | None) -> AvailabilityResult:
    """결과 → 답. 실패면 이전 성공 값("이전 기준") 또는 unknown (실패를 "대출 불가"로 보이지 않음)"""
    if outcome.result is not None:
        return AvailabilityResult(
            isbn13=isbn13,
            status=status_of(outcome.result.has_book, outcome.result.loan_available),
            checked_at=outcome.checked_at,
            stale=False,
        )
    return from_row(isbn13, row, stale=True)


def lookup(
    db: Session,
    isbns: list[str],
    settings: LibraryApiSettings,
    *,
    fetch=None,
    inflight: InflightCalls | None = None,
    total_timeout: float = TOTAL_TIMEOUT_SECONDS,
) -> list[AvailabilityResult]:
    """ISBN 목록(검사 · 중복 제거된 1~5개)의 대출 상태. 순서는 받은 순서 그대로"""
    if not settings.enabled:
        return [unknown(isbn13) for isbn13 in isbns]  # 키 없음 = 기능 꺼짐, 외부 호출 0

    fetch = fetch or fetch_book_exist
    inflight = inflight or _INFLIGHT
    started = time.monotonic()
    deadline = started + total_timeout
    counter = {"calls": 0, "limit": 0, "timeout": 0}
    now = utc_now()

    # 실데이터 추천 후보(LOW)만 부를 수 있음
    callable_isbns = set(db.scalars(
        select(Book.isbn13).where(Book.isbn13.in_(isbns), Book.source_group == SOURCE_GROUP_LOW)
    ))
    answers: dict[str, AvailabilityResult] = {}
    to_fetch: list[str] = []
    for isbn13 in isbns:
        if isbn13 not in callable_isbns:
            answers[isbn13] = unknown(isbn13)
            continue
        row = load_row(db, isbn13)
        if is_fresh(row, now):
            answers[isbn13] = from_row(isbn13, row, stale=False)
        elif is_cooling_down(row, now):
            answers[isbn13] = from_row(isbn13, row, stale=True)
        else:
            to_fetch.append(isbn13)

    # 같은 ISBN 을 다른 요청이 부르는 중이면 기다리고, 아니면 이 요청이 부른다
    leaders: dict[str, Future] = {}
    followers: dict[str, Future] = {}
    for isbn13 in to_fetch:
        future, is_leader = inflight.claim(isbn13)
        (leaders if is_leader else followers)[isbn13] = future

    outcomes: dict[str, _Outcome] = {}
    try:
        if leaders:
            outcomes = _call_leaders(db, list(leaders), settings, fetch, deadline, counter)
    finally:
        for isbn13, future in leaders.items():  # 오류가 나도 기다리는 요청이 멈추지 않게 꼭 결과를 넣음
            inflight.finish(isbn13, future, outcomes.get(isbn13, FAILED))

    for isbn13 in leaders:
        answers[isbn13] = _answer(isbn13, outcomes.get(isbn13, FAILED), load_row(db, isbn13, fresh_read=True))
    for isbn13, future in followers.items():
        try:
            outcome = future.result(timeout=max(0.0, deadline - time.monotonic()))
        except FutureTimeoutError:
            outcome = FAILED
        answers[isbn13] = _answer(isbn13, outcome, load_row(db, isbn13, fresh_read=True))

    logger.info(
        "대출 조회: %d권, 외부 호출 %d번 (함께 기다림 %d, 상한으로 못 부름 %d, 전체 시간 초과 %d), %dms",
        len(isbns), counter["calls"], len(followers), counter["limit"], counter["timeout"],
        int((time.monotonic() - started) * 1000),
    )
    return [answers[isbn13] for isbn13 in isbns]
