"""L10 3단계: 대출 가능 여부 API — 캐시 · 하루 상한 · 재시도 · 실패 쉼 · 중복 합치기

진짜 정보나루에는 접속하지 않는다. app.availability 가 부르는 fetch_book_exist 를 가짜 함수로 바꿔치기해서
"몇 번 불렸는지"와 "무엇을 돌려줄지"를 테스트가 정한다. 시각도 가짜 시계로 바꿔서 "12시간 뒤"를 기다리지 않는다.
"""
import logging
import threading
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import availability
from app.availability import (
    AVAILABLE,
    CHECK_HOLDING,
    UNAVAILABLE,
    UNKNOWN,
    InflightCalls,
    calls_today,
    kst_day,
    lookup,
    reserve_call,
    status_of,
)
from app.clock import as_utc
from app.config import LibraryApiSettings
from app.db import Base, get_db
from app.library_api import LOAN_LIB_CODE, BookExistResult, LibraryApiError
from app.main import app
from app.models import AvailabilityCallCount, Book, BookAvailability
from scripts.seed_sample import seed

FAKE_KEY = "test-data4library-key-not-real"
L1, L2, L3, L4, L5, L6 = (f"979110000000{i}" for i in range(1, 7))  # 실데이터 추천 후보(LOW)
HIGH = "9791100000099"  # 실데이터 인기 책 (추천 제외)
SAMPLE = "9790000000001"  # [샘플] 책
MISSING = "9791199999999"  # DB 에 없는 책
T0 = datetime(2026, 12, 2, 1, 0, 0, tzinfo=timezone.utc)  # 한국 시간 12/2 10:00


# ---------- 가짜 시계 · 가짜 정보나루 ----------


class Clock:
    def __init__(self, now=T0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class FakeFetch:
    """가짜 fetch_book_exist. answers[isbn] = 차례로 돌려줄 값 목록 (BookExistResult 또는 예외). 비면 Y/Y"""

    def __init__(self):
        self.calls: list[tuple[str, str, float]] = []  # (키, ISBN, 제한 시간)
        self.answers: dict[str, list] = {}
        self.delay = 0.0
        self.lock = threading.Lock()

    def __call__(self, api_key, isbn13, timeout):
        with self.lock:
            self.calls.append((api_key, isbn13, timeout))
            queue = self.answers.get(isbn13) or []
            answer = queue.pop(0) if queue else BookExistResult("Y", "Y")
        if self.delay:
            time.sleep(self.delay)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def isbns(self):
        return [isbn for _key, isbn, _t in self.calls]


def timeout_error():
    return LibraryApiError("시간 초과", retryable=True)


def http_error():
    return LibraryApiError("HTTP 오류(500)")


# ---------- 테스트 DB · API ----------


def add_real_books(db):
    for isbn in (L1, L2, L3, L4, L5, L6):
        db.add(Book(isbn13=isbn, title="실데이터 책", source_group="LOW"))
    db.add(Book(isbn13=HIGH, title="인기 책", source_group="HIGH"))
    db.commit()


@pytest.fixture
def factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False)
    with TestSession() as db:
        seed(db)
        add_real_books(db)
    return TestSession


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(availability, "utc_now", c)
    return c


@pytest.fixture
def fake(monkeypatch):
    f = FakeFetch()
    monkeypatch.setattr(availability, "fetch_book_exist", f)
    return f


@pytest.fixture
def key_on(monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_API_KEY", FAKE_KEY)


@pytest.fixture
def api(factory, clock, fake, key_on):
    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def ask(api, *isbns, expect=200):
    r = api.get("/api/availability", params={"isbn13": ",".join(isbns)})
    assert r.status_code == expect, r.text
    return r.json()


def items(api, *isbns):
    return {i["isbn13"]: i for i in ask(api, *isbns)["items"]}


def row(factory, isbn):
    with factory() as db:
        return db.get(BookAvailability, (isbn, LOAN_LIB_CODE))


def count_today(factory, clock):
    with factory() as db:
        return calls_today(db, clock())


# ---------- 순수 규칙 ----------


@pytest.mark.parametrize("has_book, loan, status", [
    ("Y", "Y", AVAILABLE), ("Y", "N", UNAVAILABLE), ("N", "N", CHECK_HOLDING), ("N", "Y", CHECK_HOLDING),
    (None, None, UNKNOWN), ("Y", None, UNKNOWN), ("y", "Y", UNKNOWN), ("Y", "", UNKNOWN),
])
def test_상태_4가지(has_book, loan, status):
    assert status_of(has_book, loan) == status


def test_하루는_한국_시간_0시에_바뀜():
    assert kst_day(datetime(2026, 12, 1, 14, 59, 59, tzinfo=timezone.utc)) == date(2026, 12, 1)
    assert kst_day(datetime(2026, 12, 1, 15, 0, 0, tzinfo=timezone.utc)) == date(2026, 12, 2)


def test_InflightCalls_먼저_온_요청만_부를_사람():
    calls = InflightCalls()
    first, lead1 = calls.claim(L1)
    second, lead2 = calls.claim(L1)
    other, lead3 = calls.claim(L2)
    assert (lead1, lead2, lead3) == (True, False, True)
    assert second is first and other is not first
    calls.finish(L1, first, availability.FAILED)
    assert second.result(timeout=0) is availability.FAILED  # 기다리던 쪽도 같은 결과
    _, lead_again = calls.claim(L1)
    assert lead_again is True  # 끝난 뒤에는 다시 부를 수 있음


# ---------- 입력 검사 ----------


@pytest.mark.parametrize("raw", [
    "", "978893746044", "97889374604490", "a" * 13, "９７８８９３７４６０４４９",
    f"{L1},", f",{L1}", f"{L1},,{L2}", f" {L1}", f"{L1} ", f"{L1};{L2}",
    ",".join([L1, L2, L3, L4, L5, L6]),  # 6개
    "1" * 200,
])
def test_입력이_틀리면_422_보낸_값은_안_돌려줌(api, fake, raw):
    r = api.get("/api/availability", params={"isbn13": raw})
    assert r.status_code == 422
    assert r.json() == {"detail": "isbn13 은 13자리 숫자를 쉼표로 이어 1~5개 보내 주세요"}
    assert fake.calls == []


def test_isbn13_칸이_없으면_422(api):
    assert api.get("/api/availability").status_code == 422


def test_5개는_통과_순서_그대로_중복은_하나로(api, fake):
    data = ask(api, L3, L1, L3, L2, L1)
    assert [i["isbn13"] for i in data["items"]] == [L3, L1, L2]
    assert sorted(fake.isbns()) == sorted([L3, L1, L2])


# ---------- 기능 꺼짐 · 부르지 않는 책 ----------


def test_키가_없으면_모두_상태_확인_불가_외부_호출_0(factory, clock, fake, monkeypatch):
    monkeypatch.delenv("DATA4LIBRARY_API_KEY", raising=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            data = ask(c, L1, L2)
    finally:
        app.dependency_overrides.clear()
    assert data == {"items": [
        {"isbn13": L1, "status": "unknown", "checked_at": None, "stale": False},
        {"isbn13": L2, "status": "unknown", "checked_at": None, "stale": False},
    ]}
    assert fake.calls == []
    assert count_today(factory, clock) == 0


def test_샘플_인기_없는_책은_부르지_않고_unknown(api, fake, factory, clock):
    got = items(api, SAMPLE, HIGH, MISSING)
    assert {i: got[i]["status"] for i in got} == {SAMPLE: "unknown", HIGH: "unknown", MISSING: "unknown"}
    assert fake.calls == []
    assert count_today(factory, clock) == 0
    assert row(factory, SAMPLE) is None


# ---------- 정상 · 캐시 ----------


def test_정상_응답_4가지_상태와_조회_시각(api, fake):
    fake.answers = {L1: [BookExistResult("Y", "Y")], L2: [BookExistResult("Y", "N")], L3: [BookExistResult("N", "N")]}
    data = ask(api, L1, L2, L3)
    assert data["items"] == [
        {"isbn13": L1, "status": "available", "checked_at": "2026-12-02T01:00:00Z", "stale": False},
        {"isbn13": L2, "status": "unavailable", "checked_at": "2026-12-02T01:00:00Z", "stale": False},
        {"isbn13": L3, "status": "check_holding", "checked_at": "2026-12-02T01:00:00Z", "stale": False},
    ]
    assert all(key == FAKE_KEY and t <= 3.0 for key, _isbn, t in fake.calls)  # 키는 정보나루 호출에만, 한 번 3초 이하


def test_성공하면_8칸_모두_저장(api, factory):
    ask(api, L1)
    saved = row(factory, L1)
    assert (saved.has_book, saved.loan_available, saved.sync_status) == ("Y", "Y", "success")
    assert as_utc(saved.checked_at) == T0
    assert as_utc(saved.last_attempt_at) == T0
    assert as_utc(saved.expires_at) == T0 + timedelta(hours=12)


def test_캐시가_유효하면_외부_호출_0(api, fake, clock, factory):
    ask(api, L1, L2)
    clock.advance(hours=11, minutes=59)
    data = items(api, L1, L2)
    assert len(fake.calls) == 2  # 두 번째 요청은 부르지 않음
    assert data[L1] == {"isbn13": L1, "status": "available", "checked_at": "2026-12-02T01:00:00Z", "stale": False}
    assert count_today(factory, clock) == 2


def test_12시간이_지나면_다시_부름(api, fake, clock):
    ask(api, L1)
    clock.advance(hours=12, seconds=1)
    fake.answers = {L1: [BookExistResult("Y", "N")]}
    data = items(api, L1)
    assert len(fake.calls) == 2
    assert data[L1]["status"] == "unavailable"
    assert data[L1]["checked_at"] == "2026-12-02T13:00:01Z"


# ---------- 실패: 이전 값 유지 · 덮어쓰지 않음 ----------


def test_실패하면_이전_성공_값을_그때_기준으로_보이고_덮어쓰지_않음(api, fake, clock, factory):
    fake.answers = {L1: [BookExistResult("Y", "N")]}
    ask(api, L1)
    clock.advance(hours=13)
    fake.answers = {L1: [http_error()]}
    data = items(api, L1)
    # 실패를 "대출 불가"로 만든 게 아니라, 이전 성공 값(대출 불가)을 이전 시각 기준으로 보여 줌
    assert data[L1] == {"isbn13": L1, "status": "unavailable", "checked_at": "2026-12-02T01:00:00Z", "stale": True}
    saved = row(factory, L1)
    assert (saved.has_book, saved.loan_available) == ("Y", "N")  # 성공 값 그대로
    assert as_utc(saved.checked_at) == T0
    assert as_utc(saved.expires_at) == T0 + timedelta(hours=12)
    assert saved.sync_status == "failed"
    assert as_utc(saved.last_attempt_at) == T0 + timedelta(hours=13)


def test_한번도_성공_못하면_상태_확인_불가_성공칸은_null(api, fake, factory):
    fake.answers = {L1: [http_error()]}
    data = items(api, L1)
    assert data[L1] == {"isbn13": L1, "status": "unknown", "checked_at": None, "stale": False}
    saved = row(factory, L1)
    assert (saved.has_book, saved.loan_available, saved.checked_at, saved.expires_at) == (None, None, None, None)
    assert saved.sync_status == "failed"
    assert as_utc(saved.last_attempt_at) == T0


def test_실패_후_10분은_다시_부르지_않음(api, fake, clock):
    fake.answers = {L1: [http_error()]}
    ask(api, L1)
    clock.advance(minutes=9, seconds=59)
    assert items(api, L1)[L1]["status"] == "unknown"
    assert len(fake.calls) == 1
    clock.advance(seconds=2)  # 10분 지남
    assert items(api, L1)[L1]["status"] == "available"
    assert len(fake.calls) == 2


def test_실패_쉼은_서버를_다시_켜도_유지(api, fake, clock, factory):
    """쉼은 서버 메모리가 아니라 DB 의 last_attempt_at 으로 판단 → 같은 DB 로 새 서버(TestClient)를 켜도 유지"""
    fake.answers = {L1: [http_error()]}
    ask(api, L1)
    with TestClient(app) as restarted:  # 서버 다시 시작
        clock.advance(minutes=5)
        assert items(restarted, L1)[L1]["status"] == "unknown"
    assert len(fake.calls) == 1


# ---------- 재시도 ----------


def test_시간_초과는_1번_다시_불러서_성공(api, fake, clock, factory):
    fake.answers = {L1: [timeout_error(), BookExistResult("Y", "Y")]}
    data = items(api, L1)
    assert data[L1]["status"] == "available"
    assert fake.isbns() == [L1, L1]
    assert count_today(factory, clock) == 2  # 재시도도 셈
    assert row(factory, L1).sync_status == "success"


def test_연결_실패도_다시_부르지만_최대_1번(api, fake, clock, factory):
    fake.answers = {L1: [LibraryApiError("연결 실패", retryable=True)] * 3}
    data = items(api, L1)
    assert data[L1]["status"] == "unknown"
    assert fake.isbns() == [L1, L1]  # 처음 1번 + 재시도 1번
    assert count_today(factory, clock) == 2
    assert row(factory, L1).sync_status == "failed"


@pytest.mark.parametrize("error", [
    LibraryApiError("HTTP 오류(500)"), LibraryApiError("응답이 JSON 이 아님"),
    LibraryApiError("hasBook · loanAvailable 이 Y/N 이 아님"), LibraryApiError("리다이렉트(302)"),
])
def test_시간_초과_연결_실패가_아니면_다시_부르지_않음(api, fake, error):
    fake.answers = {L1: [error]}
    ask(api, L1)
    assert fake.isbns() == [L1]


def test_예상_못한_오류도_실패로_처리_화면은_200(api, fake, factory):
    fake.answers = {L1: [RuntimeError(FAKE_KEY)]}
    r = api.get("/api/availability", params={"isbn13": L1})
    assert r.status_code == 200
    assert r.json()["items"][0]["status"] == "unknown"
    assert FAKE_KEY not in r.text
    assert row(factory, L1).sync_status == "failed"


# ---------- 하루 상한 ----------


def test_하루_상한에_닿으면_더_부르지_않음(api, fake, clock, factory, monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", "2")
    data = items(api, L1, L2, L3)
    assert len(fake.calls) == 2
    assert sorted(i["status"] for i in data.values()) == ["available", "available", "unknown"]
    assert count_today(factory, clock) == 2
    # 상한으로 못 부른 책은 실패 기록도 남기지 않음 (부르지 않았으니까)
    not_called = next(i for i in (L1, L2, L3) if i not in fake.isbns())
    assert row(factory, not_called) is None


def test_상한에서는_재시도도_하지_않음(api, fake, clock, factory, monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", "1")
    fake.answers = {L1: [timeout_error(), BookExistResult("Y", "Y")]}
    assert items(api, L1)[L1]["status"] == "unknown"
    assert fake.isbns() == [L1]
    assert count_today(factory, clock) == 1


def test_한국_시간_0시가_지나면_다시_부를_수_있음(api, fake, clock, factory, monkeypatch):
    monkeypatch.setenv("DATA4LIBRARY_DAILY_LIMIT", "1")
    clock.now = datetime(2026, 12, 2, 14, 59, 0, tzinfo=timezone.utc)  # 한국 12/2 23:59
    ask(api, L1, L2)
    assert len(fake.calls) == 1
    clock.advance(minutes=1)  # 한국 12/3 0:00
    ask(api, L1, L2)
    assert len(fake.calls) == 2
    with factory() as db:
        counts = {c.day: c.call_count for c in db.scalars(select(AvailabilityCallCount))}
    assert counts == {date(2026, 12, 2): 1, date(2026, 12, 3): 1}


def test_reserve_call_상한까지만_허락(factory, clock):
    with factory() as db:
        results = [reserve_call(db, 3, clock()) for _ in range(5)]
        assert results == [True, True, True, False, False]
        assert calls_today(db, clock()) == 3


# ---------- 전체 제한 시간 ----------


def test_전체_제한_시간이_지나면_기다리지_않고_실패로(factory, clock, fake):
    fake.delay = 0.6
    settings = LibraryApiSettings(daily_limit=400, api_key=FAKE_KEY)
    started = time.perf_counter()
    with factory() as db:
        result = lookup(db, [L1, L2], settings, total_timeout=0.2)
    assert time.perf_counter() - started < 0.5
    assert [r.status for r in result] == [UNKNOWN, UNKNOWN]
    assert row(factory, L1).sync_status == "failed"


def test_재시도_때_제한_시간은_남은_시간_이하(factory, clock, fake):
    fake.answers = {L1: [timeout_error(), BookExistResult("Y", "Y")]}
    settings = LibraryApiSettings(daily_limit=400, api_key=FAKE_KEY)
    with factory() as db:
        lookup(db, [L1], settings, total_timeout=1.0)
    assert [t for _k, _i, t in fake.calls][0] <= 1.0
    assert all(t <= 1.0 for _k, _i, t in fake.calls)


# ---------- 같은 ISBN 동시 요청 = 외부 1번 ----------


def test_같은_ISBN_동시_요청은_외부_호출_1번(tmp_path, clock):
    """요청 A 가 정보나루를 부르는 중에 요청 B 가 같은 ISBN 을 물으면, B 는 부르지 않고 A 의 결과를 받는다

    두 요청이 각자 DB 연결을 쓰도록 파일 DB 를 쓴다 (실제 서버처럼)
    """
    engine = create_engine(f"sqlite:///{tmp_path / 'avail.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session_ = sessionmaker(bind=engine, autoflush=False)
    with Session_() as db:
        add_real_books(db)

    started = threading.Event()
    release = threading.Event()
    calls = []

    def slow_fetch(api_key, isbn13, timeout):
        calls.append(isbn13)
        started.set()
        release.wait(5)
        return BookExistResult("Y", "N")

    settings = LibraryApiSettings(daily_limit=400, api_key=FAKE_KEY)
    inflight = InflightCalls()
    answers = {}

    def run(name):
        with Session_() as db:
            answers[name] = lookup(db, [L1], settings, fetch=slow_fetch, inflight=inflight)

    a = threading.Thread(target=run, args=("A",))
    a.start()
    assert started.wait(5)  # A 가 부르는 중
    b = threading.Thread(target=run, args=("B",))
    b.start()
    time.sleep(0.2)  # B 가 같은 ISBN 을 물을 시간
    release.set()
    a.join(5)
    b.join(5)

    assert calls == [L1]  # 외부 호출 1번
    assert answers["A"][0].status == answers["B"][0].status == UNAVAILABLE
    assert answers["B"][0].stale is False
    with Session_() as db:
        assert calls_today(db, clock()) == 1
    engine.dispose()


# ---------- 키 · 로그 · 추천 API ----------


def test_응답과_로그에_키_ISBN이_없음(api, fake, caplog):
    fake.answers = {L2: [http_error()]}
    with caplog.at_level(logging.DEBUG):
        r = api.get("/api/availability", params={"isbn13": f"{L1},{L2}"})
    assert FAKE_KEY not in r.text
    assert FAKE_KEY not in caplog.text
    # 우리 코드(app.…)의 로그에는 ISBN 도 남기지 않음 (테스트 도구 httpx 가 남기는 요청 주소 줄은 제외)
    ours = "\n".join(rec.getMessage() for rec in caplog.records if rec.name.startswith("app."))
    assert L1 not in ours and L2 not in ours
    assert "대출 조회: 2권, 외부 호출 2번" in ours


def test_추천_API는_정보나루를_부르지_않고_응답_칸도_그대로(api, fake):
    """추천은 대출 조회를 기다리지 않는다 (화면이 새 API 를 따로 부름)"""
    r = api.post("/api/recommend", json={"query": "모험"})
    assert r.status_code == 200
    assert fake.calls == []
    for book in r.json()["books"]:
        assert not {"status", "stale", "checked_at", "availability"} & set(book)


def test_docs에_새_API와_422(api):
    spec = api.get("/openapi.json").json()
    assert "422" in spec["paths"]["/api/availability"]["get"]["responses"]
