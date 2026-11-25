"""취향 모델 약속(TasteModel) + 가짜 취향 모델(MockTasteModel) + 모델 출력 검사 (L4 3단계, 작업지시서 3-4 · 3-5)

ML팀 Endpoint와 같은 모양으로 약속을 정해 둔다.
  요청 TasteRequest  → 취향 모델 → 응답 TasteResponse (후보 최대 50권: isbn13 · 취향 점수 0~1 · 일치 키워드)
나중에 진짜 모델(Azure ML Online Endpoint 또는 FastAPI 추천 서버)을 붙일 때는
  TasteModel 약속을 지키는 클래스(candidates 메서드)를 하나 만들면 된다 (이번에는 만들지 않음).

check_taste_output(): 모델이 준 결과를 믿지 않고 한 번 더 보는 안전장치 (진짜 모델 대비).
  이상한 줄은 버리고, 버린 줄 "수"만 로그에 남긴다. 추천기(ml_mock, 4단계)가 부른다.

⚠️ 검색 문장 · 답 · 설문 값은 로그에 남기지 않는다 (작업지시서 1장 4번).
"""
import hashlib
import logging
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app import crud
from app.literature_rules import matches
from app.recommender import filter_candidates

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 50  # 후보는 최대 50권 (ML팀 규격)
KEYWORD_MAX_LENGTH = 20  # 키워드 한 개 최대 글자 수
KEYWORD_MAX_COUNT = 5  # 책 한 권의 키워드 최대 개수
ISBN_PATTERN = re.compile(r"[0-9]{13}")


# ---------------------------------------------------------------------------
# 약속 (ML팀 Endpoint 요청 · 응답 모양)
# ---------------------------------------------------------------------------


@dataclass
class TasteRequest:
    """취향 모델에 보내는 것"""
    query: str  # 사용자가 쓴 원문 (추가 질문 답을 합치기 전)
    answers: list[dict] = field(default_factory=list)  # [{question_id, choices, text, skipped}]
    preferences: dict | None = None  # {regions, forms, story_types, moods, topics} 또는 None
    genre: str | None = None
    lib_codes: list[str] | None = None
    max_candidates: int = MAX_CANDIDATES


@dataclass
class TasteItem:
    """후보 책 한 권. 진짜 모델은 JSON으로 주므로, 검사 전에는 칸의 모양을 믿지 않는다 (Any)"""
    isbn13: Any
    taste_score: Any  # 0~1
    keywords: Any = field(default_factory=list)  # 일치 키워드 [str]


@dataclass
class TasteResponse:
    """취향 모델이 돌려주는 것"""
    model_version: str
    inference_ms: int  # 모델이 계산하는 데 걸린 시간 (밀리초)
    items: list[TasteItem]  # 최대 50개, 점수 높은 순


class TasteModel(Protocol):
    """취향 모델이 지켜야 할 약속. Mock이든 진짜 모델이든 candidates()만 있으면 된다"""

    def candidates(self, db: Session, request: TasteRequest) -> TasteResponse: ...


# ---------------------------------------------------------------------------
# 모델 출력 검사 (진짜 모델 대비 안전장치)
# ---------------------------------------------------------------------------


def _valid_isbn(value: Any) -> bool:
    return isinstance(value, str) and ISBN_PATTERN.fullmatch(value) is not None


def _valid_score(value: Any) -> bool:
    # bool 은 파이썬에서 int 의 한 종류라서 따로 막는다 (True 가 1점이 되지 않게)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and 0 <= value <= 1


def _clean_keywords(value: Any) -> list[str]:
    """키워드는 문자열 · 20자 이하 · 앞에서 5개만 남긴다 (목록이 아니면 빈 목록)"""
    if not isinstance(value, (list, tuple)):
        return []
    kept = [k for k in value if isinstance(k, str) and k.strip() and len(k) <= KEYWORD_MAX_LENGTH]
    return kept[:KEYWORD_MAX_COUNT]


def check_taste_output(items: list[TasteItem], limit: int = MAX_CANDIDATES) -> list[TasteItem]:
    """모델이 준 후보를 검사해서 쓸 수 있는 줄만 돌려준다 (작업지시서 3-4)

    - 버리는 줄: isbn13이 13자리 숫자 글자가 아님 · 점수가 숫자가 아니거나 0~1 밖 · 앞에서 이미 나온 isbn13
    - 앞에서부터 limit(50)개만 (검사를 통과한 줄 기준)
    - 키워드: 문자열 · 20자 이하 · 최대 5개만 남김
    - 로그에는 개수만 (isbn · 점수 · 키워드 값은 남기지 않음)
    """
    kept: list[TasteItem] = []
    seen: set[str] = set()
    dropped = 0
    for item in items:
        if not _valid_isbn(item.isbn13) or not _valid_score(item.taste_score) or item.isbn13 in seen:
            dropped += 1
            continue
        seen.add(item.isbn13)
        kept.append(TasteItem(item.isbn13, float(item.taste_score), _clean_keywords(item.keywords)))

    cut = max(len(kept) - limit, 0)
    if dropped or cut:
        logger.warning("취향 모델 출력 검사: 받은 %d줄 중 버린 줄 %d개, %d개를 넘어 자른 줄 %d개",
                       len(items), dropped, limit, cut)
    return kept[:limit]


# ---------------------------------------------------------------------------
# 가짜 취향 모델 (정해진 규칙, 작업지시서 3-5)
# ---------------------------------------------------------------------------

# 키워드 사전: 한 곳에만 둔다. 책의 키워드는 이 순서로 정렬된다
MOCK_KEYWORDS = (
    "성장", "위로", "따뜻", "잔잔", "힐링", "가족", "우정", "사랑", "이별", "추리",
    "미스터리", "판타지", "모험", "일상", "여행", "바다", "고양이", "역사", "긴장", "유쾌",
    "희망", "상처", "회복", "관계", "꿈",
)
MOCK_MODEL_VERSION = "mock-taste-0.1"
KEYWORD_BONUS = 0.15  # 키워드 하나당 더하는 점수


def asked_words(request: TasteRequest) -> list[str]:
    """물어본 단어: 원문 + 건너뛰지 않은 답(선택 · 직접 입력) + 설문의 이야기 유형 · 분위기 · 주제에 들어 있는 사전 단어

    언어권 · 형식은 단어가 아니라 거르기 조건이라 넣지 않는다. 부분 글자로 찾는다 ("따뜻" ⊂ "따뜻하고 잔잔한")
    """
    parts = [request.query]
    for answer in request.answers:
        if answer.get("skipped"):
            continue
        parts.extend(answer.get("choices") or [])
        if answer.get("text"):
            parts.append(answer["text"])
    prefs = request.preferences or {}
    for group in ("story_types", "moods", "topics"):
        parts.extend(prefs.get(group) or [])
    text = " ".join(parts)
    return [k for k in MOCK_KEYWORDS if k in text]


def base_taste_score(query: str, isbn13: str) -> float:
    """[가짜] 0.30~0.70 고정값: 원문 + isbn13 의 SHA-256 첫 바이트로 만든다 (같은 입력이면 항상 같은 값)

    앞에 "taste|"를 붙여 mock 추천기의 fake_score 와 같은 값이 나오지 않게 한다 (결정기록 11/26 L4 1단계)
    """
    digest = hashlib.sha256(f"taste|{query}|{isbn13}".encode("utf-8")).digest()
    return 0.30 + (digest[0] / 255) * 0.40


class MockTasteModel:
    """규칙 기반 가짜 취향 모델 (진짜 모델이 오기 전까지, 같은 입력이면 항상 같은 결과)"""

    def candidates(self, db: Session, request: TasteRequest) -> TasteResponse:
        started = time.perf_counter()

        # 1) 후보: 소장 + 인기 제외 + 장르 (Mock 추천기와 같은 규칙)
        isbns = filter_candidates(db, None, request.genre, request.lib_codes)
        books = crud.get_books(db, isbns)

        # 2) 언어권 · 형식을 골랐으면 kdc 임시 규칙으로 거름
        prefs = request.preferences or {}
        regions, forms = prefs.get("regions") or [], prefs.get("forms") or []
        if regions or forms:
            isbns = [i for i in isbns if matches(books[i].kdc, regions, forms)]

        # 3) 책마다 키워드 · 점수
        words = asked_words(request)
        items = []
        for isbn13 in isbns:
            book = books[isbn13]
            book_text = f"{book.title} {book.description}"
            keywords = [w for w in words if w in book_text][:KEYWORD_MAX_COUNT]
            score = min(1.0, base_taste_score(request.query, isbn13) + KEYWORD_BONUS * len(keywords))
            items.append(TasteItem(isbn13, round(score, 2), keywords))

        # 4) 점수 높은 순 (같으면 isbn 순), 최대 50개
        items.sort(key=lambda item: (-item.taste_score, item.isbn13))
        limit = min(max(request.max_candidates, 0), MAX_CANDIDATES)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return TasteResponse(model_version=MOCK_MODEL_VERSION, inference_ms=elapsed_ms, items=items[:limit])
