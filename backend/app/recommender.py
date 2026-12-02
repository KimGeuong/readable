"""추천 모듈: "어떤 책을, 몇 점으로 추천할지"만 결정한다.

약속(인터페이스): recommend(...)는 [Recommendation(isbn13, score, reason?), ...] 를 점수 높은 순으로 돌려준다.
- 책 제목, 소장 도서관, 응답 모양 만들기는 router(routers/recommend.py)가 한다.
- 어떤 추천기를 쓸지는 .env 의 RECOMMENDER 값으로 고른다 (build_recommender).
- 추천기는 서버가 켜질 때 한 번만 만들어 app.state 에 보관한다 (main.py의 lifespan).

나중에 AI 추천기를 붙일 때:
  1) Recommender 약속을 지키는 클래스를 만들고 (AI 결과를 filter_candidates로 거르기)
  2) build_recommender()에 RECOMMENDER 이름 하나를 추가하면 된다.
"""
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from fastapi import Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.genre_fill import DEFAULT_GENRE_FILL, Candidate, pick_candidates
from app.models import Book, Holding, PopularitySnapshot

SOURCE_GROUP_LOW = "LOW"  # 실데이터 추천 후보
SOURCE_GROUP_HIGH = "HIGH"  # 실데이터 인기 책 (추천 제외)

# 추천 이유 앞머리 (L6 7단계, 김경 요청 11/30): 가짜 책은 [샘플], 실데이터 책은 [시험용]
#   실데이터 책은 진짜 책이지만 추천 점수 · 이유는 아직 가짜(Mock)라서 "샘플 책"이 아니라 "시험 중인 추천"임을 보이려고
SAMPLE_REASON_LABEL = "[샘플]"
TRIAL_REASON_LABEL = "[시험용]"


def reason_label(source_group: str | None) -> str:
    """책의 source_group 으로 추천 이유 앞머리를 고른다 (없으면 [샘플] 책)"""
    return SAMPLE_REASON_LABEL if source_group is None else TRIAL_REASON_LABEL


def json_list(value: str | None) -> list[str]:
    """books 의 JSON 배열 글자 칸(장르 · 키워드) → 글자 목록. 비었거나(샘플 책) 깨졌으면 빈 목록

    책 로더가 넣을 때 이미 검사했지만, 추천 중에 한 권 때문에 전체가 멈추지 않게 한 번 더 조심한다
    """
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except ValueError:
        return []
    return [v for v in parsed if isinstance(v, str)] if isinstance(parsed, list) else []


@dataclass
class Recommendation:
    """추천 결과 한 건: 책 번호와 점수 (+ 추천 이유는 선택)"""
    isbn13: str
    score: float
    reason: str | None = None  # 추천기가 이유를 주면 사용, 없으면 router가 기본 문장을 붙임


@dataclass
class RecommendContext:
    """추천기에 "칸으로" 넘기는 요청 내용 (L4 작업지시서 3-7, 선택 인자)

    query(합친 문장)와 별도로, ML 규격 추천기가 원문 · 답 · 설문을 칸 그대로 쓸 수 있게 한다.
    MockRecommender 는 받기만 하고 쓰지 않는다 → 결과가 전과 같다.
    """
    query: str  # 원문 (추가 질문 답을 합치기 전)
    answers: list[dict] = field(default_factory=list)  # [{question_id, choices, text, skipped}]
    preferences: dict | None = None  # {genres, moods, topics} 또는 None (genres 순서 = 순위)


@dataclass(frozen=True)
class CandidatePool:
    """L11.1: 추천기가 점수까지 매긴 후보 전체 + 다시 고를 때 필요한 재료 (결정기록 L11.1 ②)

    "같은 취향으로 다른 책 보기"는 AI 를 다시 부르지 않고, 이 묶음에서 이미 보여 준 책만 빼고 다시 고른다.
    검색 문장 원문은 넣지 않는다. reasons 에는 [샘플] 책에 추천기가 준 이유만 들어간다 (실데이터 책은 router 가 만듦)
    """
    scored: tuple[Candidate, ...]  # (isbn13, 최종 점수) — 규칙(소장 · 인기 제외 · 수요)을 통과한 후보 전체
    genres_of: Mapping[str, Sequence[str]] = field(default_factory=dict)  # 책마다 장르 버튼
    selected: tuple[str, ...] = ()  # 고른 장르 (순서 = 순위). 없으면 점수 순
    genre_fill: str = DEFAULT_GENRE_FILL
    reasons: Mapping[str, str] = field(default_factory=dict)  # [샘플] 책: 추천기가 준 이유
    sample_isbns: frozenset[str] = frozenset()  # [샘플] 책 (기본 이유가 검색 문장을 씀)

    def pick(self, shown: set[str] | frozenset[str], top_k: int) -> list[Candidate]:
        """이미 보여 준 책을 빼고 top_k 권 — 첫 추천과 같은 함수(pick_candidates)로"""
        rest = [c for c in self.scored if c[0] not in shown]
        return pick_candidates(rest, self.genres_of, list(self.selected), top_k, self.genre_fill)


class Recommender(Protocol):
    """추천기가 지켜야 할 약속. Mock이든 AI든 이 모양의 recommend()만 있으면 된다."""

    def recommend(
        self,
        db: Session,
        query: str,
        genre: str | None,
        lib_codes: list[str] | None,
        top_k: int,
        *,
        context: RecommendContext | None = None,  # L4: 선택 인자 (없으면 query 만 보고 추천)
    ) -> list[Recommendation]: ...


# ---------------------------------------------------------------------------
# 공통 규칙: 어떤 추천기를 쓰든 "빌릴 수 있는 숨은 책"만 남긴다
# ---------------------------------------------------------------------------

# 장르 이름 → KDC(한국십진분류) 앞자리
GENRE_TO_KDC = {
    "총류": "0", "철학": "1", "종교": "2", "사회과학": "3", "자연과학": "4", "과학": "4",
    "기술과학": "5", "예술": "6", "언어": "7", "문학": "8", "역사": "9",
    # 별칭: 사람들이 자주 쓰는 문학의 하위 장르 이름도 문학(8)으로 처리
    "소설": "8", "시": "8", "에세이": "8", "수필": "8",
}


def genre_to_kdc_prefix(genre: str) -> str | None:
    """'문학' → '8', '81' → '81' (숫자는 그대로). 모르는 장르면 None"""
    g = genre.strip()
    if g.isdigit():
        return g
    return GENRE_TO_KDC.get(g)


def filter_candidates(
    db: Session,
    isbns: list[str] | None,
    genre: str | None,
    lib_codes: list[str] | None,
    *,
    sample_only: bool = False,
) -> list[str]:
    """후보 책 중에서 우리 규칙을 통과한 책 번호만 돌려준다.

    규칙
      1) 소장 중인 책만 (lib_codes가 오면 그 도서관에 있는 책만)
      2) 인기 목록(popularity_snapshots)에 있는 책은 제외
      3) genre가 오면 kdc 앞자리로 필터 (모르는 장르면 빈 결과)
      4) L6 5단계: 실데이터 HIGH 책(인기, source_group='HIGH')은 제외 (결정기록 L6 ⑤)
      5) L6 5단계: sample_only=True 면 샘플 책(source_group 없음)만 — 기본 mock 추천기용 (결정기록 L6 ⑦)

    isbns
      - None  : DB의 모든 책을 후보로 (Mock 추천기)
      - 목록  : 그 책들만 검사 (AI가 준 후보를 거를 때). 돌려줄 때 원래 순서를 유지한다.
    """
    if isbns is not None and not isbns:
        return []

    # 소장 중인 책 번호 목록 (서브쿼리: 쿼리 안에 들어가는 쿼리)
    held = select(Holding.isbn13)
    if lib_codes:
        held = held.where(Holding.lib_code.in_(lib_codes))

    # 인기 목록에 있는 책 번호 목록
    popular = select(PopularitySnapshot.isbn13)

    stmt = select(Book.isbn13).where(
        Book.isbn13.in_(held),
        Book.isbn13.not_in(popular),
        # NULL(샘플) 은 "!= 'HIGH'" 비교가 참이 아니라서 따로 허용한다
        or_(Book.source_group.is_(None), Book.source_group != SOURCE_GROUP_HIGH),
    )
    if sample_only:
        stmt = stmt.where(Book.source_group.is_(None))

    if genre:
        prefix = genre_to_kdc_prefix(genre)
        if prefix is None:
            return []  # 모르는 장르 → 추천 없음
        stmt = stmt.where(Book.kdc.startswith(prefix))

    if isbns is None:
        return list(db.scalars(stmt.order_by(Book.isbn13)))

    stmt = stmt.where(Book.isbn13.in_(isbns))
    passed = set(db.scalars(stmt))
    return [i for i in isbns if i in passed]  # 들어온 순서 그대로


# ---------------------------------------------------------------------------
# 추천기들
# ---------------------------------------------------------------------------

def fake_score(query: str, isbn13: str) -> float:
    """[가짜 점수] 질문+ISBN으로 0.50~0.99 사이 숫자를 만든다.

    같은 질문이면 항상 같은 점수가 나오도록(테스트하기 쉽게) 해시를 사용.
    책 내용과는 아무 관계 없는 임시 점수다.
    """
    digest = hashlib.sha256(f"{query}|{isbn13}".encode("utf-8")).digest()
    return round(0.50 + (digest[0] / 255) * 0.49, 2)


class MockRecommender:
    """규칙 기반 임시 추천기: 규칙을 통과한 책 전부에 가짜 점수를 매겨 top_k개"""

    def recommend(self, db, query, genre, lib_codes, top_k, *, context=None):
        return self.recommend_pool(db, query, genre, lib_codes, top_k, context=context)[0]

    def recommend_pool(self, db, query, genre, lib_codes, top_k, *, context=None):
        """L11.1: recommend 와 같은 결과 + 후보 묶음 (recommend 는 이 결과의 앞부분 → 동작 그대로)"""
        # context(L4)는 받기만 하고 쓰지 않는다 → 결과가 전과 완전히 같다
        # L6: 샘플 책만 (실데이터를 같은 DB에 넣어도 ui-check 결과가 그대로, 결정기록 L6 ⑦)
        isbns = filter_candidates(db, None, genre, lib_codes, sample_only=True)
        recs = [Recommendation(isbn13=i, score=fake_score(query, i)) for i in isbns]
        # 점수 높은 순, 점수가 같으면 ISBN 순 (항상 같은 순서가 나오게)
        recs.sort(key=lambda r: (-r.score, r.isbn13))
        # 다시 고를 때는 장르를 안 고른 것으로(점수 순) — 위 정렬과 같은 규칙
        pool = CandidatePool(scored=tuple((r.isbn13, r.score) for r in recs), sample_isbns=frozenset(isbns))
        return recs[:top_k], pool


def build_recommender(name: str) -> Recommender:
    """RECOMMENDER 이름으로 추천기를 만든다. 서버가 켜질 때 한 번만 호출된다.

    모르는 이름이면 서버가 아예 켜지지 않게 에러를 낸다 (잘못된 설정을 빨리 발견).
    """
    name = name.strip().lower()
    if name == "mock":
        return MockRecommender()
    if name == "ml_mock":
        # L4: ML 규격 Mock 추천기 (취향 × TASTE_WEIGHT + 수요 × DEMAND_WEIGHT).
        # 함수 안에서 불러오는 이유: 그 파일들이 이 파일(filter_candidates 등)을 불러 쓰므로, 위에서 부르면 서로 불러오는 문제가 생김
        from app.config import get_genre_fill, get_score_weights
        from app.ml_mock_recommender import MlMockRecommender
        from app.taste_model import MockTasteModel

        taste_weight, demand_weight = get_score_weights()
        # L6 5단계: 장르 채우기 방식(GENRE_FILL, 기본 split)을 추천기에 연결
        return MlMockRecommender(MockTasteModel(), taste_weight, demand_weight, genre_fill=get_genre_fill())
    if name == "ai":
        # L9.2: 진짜 취향 AI. IREAD_TASTE_API_URL · IREAD_API_KEY 중 하나라도 없거나 틀리면 여기서 오류 → 서버가 켜지지 않음
        from app.ai_recommender import AiRecommender
        from app.ai_taste import AiTasteClient
        from app.config import get_genre_fill, get_score_weights, get_taste_api_settings

        client = AiTasteClient(get_taste_api_settings())
        taste_weight, demand_weight = get_score_weights()
        return AiRecommender(client, taste_weight, demand_weight, genre_fill=get_genre_fill())
    raise ValueError(f"알 수 없는 RECOMMENDER 값입니다: {name!r} (사용 가능: mock, ml_mock, ai)")


def get_recommender(request: Request) -> Recommender:
    """API 요청마다 '서버가 켜질 때 만들어 둔' 추천기를 꺼내 준다 (새로 만들지 않음)."""
    return request.app.state.recommender
