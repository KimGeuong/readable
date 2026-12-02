"""같은 취향으로 다른 책 보기 (L11.1): 첫 추천의 후보를 서버 메모리에 잠시 기억한다 (결정기록 L11.1 ②③)

흐름
  1) 첫 추천(/api/recommend): 추천기가 점수까지 매긴 후보 묶음(CandidatePool)을 받아 start() 로 기억 → search_id
     - 보여 준 책을 빼고 더 고를 책이 없으면 기억하지 않는다 (search_id 없음, 남은 횟수 0)
  2) 다시 보기(/api/recommend/more): take_next(search_id) — 잠금 안에서 한 번에
       꺼내기 → 이미 보여 준 책 빼기 → 고르기(첫 추천과 같은 함수) → 보여 준 목록에 추가 → 남은 횟수 줄이기
     - 남은 횟수가 0 이 되거나 더 고를 책이 없으면 바로 지운다
  AI · 정보나루 등 바깥 호출은 하지 않는다 (DB 조회는 router 가 잠금 밖에서)

한도
  - 보관 시간 30분 (만든 때부터) · 최대 500개 (넘으면 가장 오래된 것부터 버림) · 최대 3번
  - 서버 프로세스 하나(uvicorn 1개)의 메모리라서 서버를 다시 켜면 모두 사라진다
    ⚠️ workers 를 늘리거나 서버를 여러 대로 늘리면 다시 설계해야 한다 (Redis 같은 공용 저장소)

보안
  - search_id = secrets.token_urlsafe(32) (256비트 무작위, 회원 정보와 무관) → 맞혀서 찾을 수 없다
  - 검색 문장 원문 · 추가 질문 직접 입력 · 회원 정보는 기억하지 않는다
    ([샘플] 책이 후보에 있을 때만 기존 규칙상 검색 문장이 들어간 [샘플] 기본 이유 문장을 기억)
  - ⚠️ search_id 와 검색 문장은 로그에 남기지 않는다
"""
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace

from fastapi import Request

from app.genre_fill import Candidate
from app.reasons import Selection
from app.recommender import CandidatePool

TTL_SECONDS = 30 * 60  # 보관 시간 30분
MAX_ENTRIES = 500  # 최대 개수 (넘으면 오래된 것부터 버림)
MAX_ROUNDS = 3  # "같은 취향으로 다른 책 보기" 최대 횟수
SEARCH_ID_BYTES = 32  # token_urlsafe(32) → 43글자 (요청 검사 규칙은 schemas.SEARCH_ID_PATTERN)


@dataclass(frozen=True)
class ReasonInputs:
    """이유 문장 재료 (router 가 첫 추천 때 만든 것 그대로 다시 씀)"""
    selection: Selection  # 사용자가 직접 고른 버튼 ID (장르 · 스토리 · 소재)
    semantic: bool  # R09 를 쓸 수 있는지 (진짜 AI + 입력 문장)
    taste: bool  # R12 를 쓸 수 있는지 (진짜 AI + 고른 버튼)
    sample_reason: str = ""  # [샘플] 책 기본 이유 (기존 make_reason 문장). [샘플] 책이 없으면 기억하지 않음 ("")


@dataclass
class _Entry:
    pool: CandidatePool
    top_k: int
    lib_codes: tuple[str, ...] | None
    reason_inputs: ReasonInputs
    created_at: float
    shown: set[str]  # 지금까지 보여 준 ISBN (서버가 직접 쌓음 — 화면이 보낸 목록을 믿지 않음)
    rounds_left: int = MAX_ROUNDS


@dataclass(frozen=True)
class NextRound:
    """다시 고른 결과 한 번"""
    picked: list[Candidate]  # (isbn13, 최종 점수) — 점수 순
    rounds_left: int  # 이번 뒤에 남은 횟수 (0 이면 끝 → 기억도 지움)
    reasons: dict[str, str]  # [샘플] 책: 추천기가 준 이유
    lib_codes: tuple[str, ...] | None
    reason_inputs: ReasonInputs


class SearchStore:
    """search_id → 후보 묶음 · 보여 준 책 · 남은 횟수 (서버 메모리, 잠금으로 한 번에 하나씩)"""

    def __init__(self, ttl_seconds: float = TTL_SECONDS, max_entries: int = MAX_ENTRIES,
                 clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl_seconds
        self._max = max_entries
        self._clock = clock  # 테스트에서 시간을 흘려 보려고 바꿔 끼울 수 있게
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, _Entry] = OrderedDict()  # 넣은 순서 = 만든 순서 (오래된 것이 앞)

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def start(self, pool: CandidatePool, shown: list[str], top_k: int, lib_codes: list[str] | None,
              reason_inputs: ReasonInputs) -> tuple[str | None, int]:
        """첫 추천 뒤: 더 고를 책이 있으면 기억하고 (search_id, 3), 없으면 기억하지 않고 (None, 0)"""
        shown_set = set(shown)
        if not pool.pick(shown_set, top_k):
            return None, 0
        if not pool.sample_isbns:
            reason_inputs = replace(reason_inputs, sample_reason="")  # 쓸 일이 없는 문장은 기억하지 않음
        search_id = secrets.token_urlsafe(SEARCH_ID_BYTES)
        entry = _Entry(pool=pool, top_k=top_k, lib_codes=tuple(lib_codes) if lib_codes else None,
                       reason_inputs=reason_inputs, created_at=self._clock(), shown=shown_set)
        with self._lock:
            self._drop_expired()
            self._entries[search_id] = entry
            while len(self._entries) > self._max:
                self._entries.popitem(last=False)  # 가장 오래된 것부터 버림
        return search_id, MAX_ROUNDS

    def take_next(self, search_id: str) -> NextRound | None:
        """다음 top_k 권. 기억이 없으면(모르는 id · 시간 지남 · 다 씀 · 서버 재시작) None"""
        with self._lock:
            self._drop_expired()
            entry = self._entries.get(search_id)
            if entry is None:
                return None
            picked = entry.pool.pick(entry.shown, entry.top_k)
            entry.shown.update(isbn13 for isbn13, _ in picked)
            entry.rounds_left -= 1
            if entry.rounds_left <= 0 or not entry.pool.pick(entry.shown, entry.top_k):
                del self._entries[search_id]  # 끝 → 바로 지움 (다시 부르면 기억 없음)
                rounds_left = 0
            else:
                rounds_left = entry.rounds_left
            return NextRound(picked=picked, rounds_left=rounds_left, reasons=dict(entry.pool.reasons),
                             lib_codes=entry.lib_codes, reason_inputs=entry.reason_inputs)

    def _drop_expired(self) -> None:
        """보관 시간이 지난 것을 앞(오래된 것)에서부터 지운다 (잠금 안에서만 부름)"""
        now = self._clock()
        while self._entries:
            oldest_id, oldest = next(iter(self._entries.items()))
            if now - oldest.created_at < self._ttl:
                break
            del self._entries[oldest_id]


def get_search_store(request: Request) -> SearchStore:
    """API 요청마다 '서버가 켜질 때 만들어 둔' 기억 저장소를 꺼내 준다 (main.py lifespan)

    lifespan 없이 앱을 쓰는 경우(일부 테스트)를 위해, 없으면 그때 하나 만든다
    """
    store = getattr(request.app.state, "search_store", None)
    if store is None:
        store = request.app.state.search_store = SearchStore()
    return store
