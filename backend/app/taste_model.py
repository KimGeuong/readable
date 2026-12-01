"""취향 모델 약속(TasteModel) + 가짜 취향 모델(MockTasteModel) + 모델 응답 검사 (L4 3단계 → L5 3단계)

L5(11/26): 이름을 PM 노션 "API 입출력 명세(협의용 초안)" 7번에 맞췄다 (AI팀이 이 이름으로 개발).
  요청 TasteRequest → 취향 모델 → 응답(JSON 모양 dict) → check_taste_output() → TasteResponse

  요청: {query, genres, moods, topics, exclude_isbns(항상 []), top_k(50)}
    L9.2(12/01): AI팀과 합의한 규격에 맞춰 keywords → topics, exclude_genres → exclude_isbns 로 이름만 바꿈
    (값 · 순서 · 뜻은 그대로. 진짜 AI 호출부는 ai_taste.py)
  응답: {status, model_version, dataset_version, candidate_count,
         candidates: [{isbn13, preference_score, rank, matched_keywords(선택)}]}

  - genre(KDC) · 도서관(lib_codes)은 AI에 보내지 않는다. 추천기(ml_mock)가 받은 뒤 우리 규칙으로 거른다.
  - 걸린 시간(inference_ms)은 받지 않는다. 백엔드가 직접 잰다.

check_taste_output(): 모델 응답을 믿지 않고 한 번 더 보는 안전장치.
  하나라도 어기면 응답 **전체를 버리고** TasteOutputError 를 낸다 → router 가 503 (결정기록 L5 ③).
  오류에는 "어느 검사에 걸렸는지" 이름만 담는다 (받은 값은 담지 않음).

나중에 진짜 모델(Azure ML 등)을 붙일 때는 TasteModel 약속(candidates 메서드)을 지키는 클래스를 하나 만들면 된다.

⚠️ 검색 문장 · 답 · 설문 값은 로그에 남기지 않는다.
"""
import hashlib
import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app import crud
from app.preferences import BUTTONS_BY_ID, label_of
from app.recommender import filter_candidates, json_list

MAX_CANDIDATES = 50  # 후보는 최대 50권 (AI 규격 top_k)
KEYWORD_MAX_LENGTH = 20  # 일치 키워드 한 개 최대 글자 수 (넘으면 그 키워드만 뺌)
KEYWORD_MAX_COUNT = 5  # 책 한 권의 일치 키워드 최대 개수 (넘으면 앞 5개만)
ISBN_PATTERN = re.compile(r"[0-9]{13}")
STATUS_SUCCESS = "success"


# ---------------------------------------------------------------------------
# 약속 (노션 7번 요청 · 응답 모양)
# ---------------------------------------------------------------------------


@dataclass
class TasteRequest:
    """취향 모델에 보내는 것 (노션 7번 요청 그대로, to_json() 이 보내는 JSON)"""
    query: str  # 사용자가 쓴 원문 + 추가 질문의 직접 입력 글 (문장이 없으면 빈 글자 "", L6)
    genres: list[str] = field(default_factory=list)  # 장르 버튼 ID(GB…), 순서 = 순위 (L8)
    moods: list[str] = field(default_factory=list)  # 설문 스토리 버튼 ID(SB…) + 추가 질문 mood 답 (L8)
    topics: list[str] = field(default_factory=list)  # 설문 소재 버튼 ID(MB…) + 추가 질문 theme 답 (L8, L9.2 이름 바꿈)
    exclude_isbns: list[str] = field(default_factory=list)  # 재검색용. 이번엔 기능 없음 → 항상 [] (칸은 보냄, L9.2)
    top_k: int = MAX_CANDIDATES

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class TasteCandidate:
    """검사를 통과한 후보 책 한 권"""
    isbn13: str
    preference_score: float  # 0~1
    rank: int  # 1부터
    matched_keywords: list[str] = field(default_factory=list)  # 선택 칸 (노션에 없음, 우리가 제안)


@dataclass
class TasteResponse:
    """검사를 통과한 모델 응답"""
    status: str
    model_version: str
    dataset_version: str
    candidate_count: int
    candidates: list[TasteCandidate]  # rank 순서


class TasteModel(Protocol):
    """취향 모델이 지켜야 할 약속. 응답은 JSON 모양 dict (진짜 모델은 받은 JSON 을 그대로 돌려줌)"""

    def candidates(self, db: Session, request: TasteRequest) -> dict: ...


def _unique(values) -> list[str]:
    """중복 제거, 처음 나온 순서 유지"""
    return list(dict.fromkeys(values))


def build_taste_request(
    query: str | None, answers: list[dict] | None = None, preferences: dict | None = None
) -> TasteRequest:
    """설문 + 추가 질문 답 → 취향 모델 요청 (작업지시서 1-3 → L6 작업지시서 0-2)

    - query: 원문 뒤에 건너뛰지 않은 답의 직접 입력 글을 띄어쓰기로 붙임.
             문장이 없으면 빈 글자 "" (L6: "취향 선택: …" 같은 만든 문장을 넣지 않는다)
    - genres: 설문 장르 버튼 ID, 순위 그대로
    - moods: 설문 moods(스토리 버튼 ID) + 추가 질문 mood 답(같은 ID 목록), 중복 제거 · 순서 유지
    - topics: 설문 topics(소재 버튼 ID) + 추가 질문 theme 답(같은 ID 목록), 중복 제거 · 순서 유지
    - exclude_isbns: 항상 [] / top_k: 50
    (진짜 AI 에 보낼 때 moods · topics 를 앞 3개로 줄이는 일은 ai_taste.py 가 한다 — ml_mock 은 그대로)
    """
    prefs = preferences or {}
    texts: list[str] = []
    mood_answers: list[str] = []
    theme_answers: list[str] = []
    for answer in answers or []:
        if answer.get("skipped"):
            continue
        choices = list(answer.get("choices") or [])
        if answer.get("question_id") == "mood":
            mood_answers.extend(choices)
        elif answer.get("question_id") == "theme":
            theme_answers.extend(choices)
        if answer.get("text"):
            texts.append(answer["text"])
    return TasteRequest(
        query=" ".join(part for part in [query or "", *texts] if part),  # 빈 부분은 빼고 이음 (앞 공백 없음)
        genres=list(prefs.get("genres") or []),
        moods=_unique([*(prefs.get("moods") or []), *mood_answers]),
        topics=_unique([*(prefs.get("topics") or []), *theme_answers]),
        exclude_isbns=[],
        top_k=MAX_CANDIDATES,
    )


# ---------------------------------------------------------------------------
# 모델 응답 검사 (하나라도 어기면 전체 거절)
# ---------------------------------------------------------------------------


class TasteOutputError(Exception):
    """모델 응답이 약속과 다름. 메시지는 걸린 검사 이름만 (받은 값은 넣지 않음)"""


def _is_int(value: Any) -> bool:
    # bool 은 파이썬에서 int 의 한 종류라서 따로 막는다 (True 가 1이 되지 않게)
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_isbn(value: Any) -> bool:
    return isinstance(value, str) and ISBN_PATTERN.fullmatch(value) is not None


def _valid_score(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and 0 <= value <= 1


def _non_empty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _clean_keywords(value: Any) -> list[str]:
    """matched_keywords: 없거나 null 이면 [], 글자 목록이 아니면 거절, 빈 글자 · 20자 넘는 것은 빼고 앞 5개"""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(k, str) for k in value):
        raise TasteOutputError("matched_keywords 가 글자 목록이 아님")
    kept = [k for k in value if k.strip() and len(k) <= KEYWORD_MAX_LENGTH]
    return kept[:KEYWORD_MAX_COUNT]


def check_taste_output(raw: Any, limit: int = MAX_CANDIDATES) -> TasteResponse:
    """모델 응답(JSON 모양 dict)을 검사해서 TasteResponse 로 돌려준다. 하나라도 어기면 TasteOutputError

    - status == "success", model_version · dataset_version 은 빈 글자 아님
    - candidates 는 목록, 최대 limit(50)개, candidate_count == 실제 개수
    - isbn13: 13자리 숫자 글자, 중복 금지 / preference_score: 0~1 숫자 (bool · NaN · 무한대 거절)
    - rank: 모두 있으면 1부터 빠짐없이 1씩 증가하는 정수, 모두 없으면 받은 순서를 순위로 (임시, 결정기록 L5 ④)
      일부만 있으면 거절
    - matched_keywords: 선택 칸
    - 모르는 칸은 무시 (AI팀이 칸을 추가해도 안 깨지게)
    """
    if not isinstance(raw, dict):
        raise TasteOutputError("응답이 객체가 아님")
    if raw.get("status") != STATUS_SUCCESS:
        raise TasteOutputError("status 가 success 가 아님")
    if not _non_empty_text(raw.get("model_version")):
        raise TasteOutputError("model_version 이 없음")
    if not _non_empty_text(raw.get("dataset_version")):
        raise TasteOutputError("dataset_version 이 없음")

    candidates = raw.get("candidates")
    if not isinstance(candidates, list):
        raise TasteOutputError("candidates 가 목록이 아님")
    if len(candidates) > limit:
        raise TasteOutputError("candidates 가 최대 개수를 넘음")
    count = raw.get("candidate_count")
    if not _is_int(count) or count != len(candidates):
        raise TasteOutputError("candidate_count 가 실제 개수와 다름")

    if any(not isinstance(c, dict) for c in candidates):
        raise TasteOutputError("후보가 객체가 아님")
    with_rank = sum(1 for c in candidates if "rank" in c)
    if 0 < with_rank < len(candidates):
        raise TasteOutputError("rank 가 일부 후보에만 있음")

    kept: list[TasteCandidate] = []
    seen: set[str] = set()
    for position, c in enumerate(candidates, start=1):
        isbn13 = c.get("isbn13")
        if not _valid_isbn(isbn13):
            raise TasteOutputError("isbn13 이 13자리 숫자 글자가 아님")
        if isbn13 in seen:
            raise TasteOutputError("isbn13 이 중복됨")
        seen.add(isbn13)
        score = c.get("preference_score")
        if not _valid_score(score):
            raise TasteOutputError("preference_score 가 0~1 숫자가 아님")
        rank = c.get("rank", position)
        if not _is_int(rank) or rank != position:
            raise TasteOutputError("rank 가 1부터 빠짐없이 증가하지 않음")
        kept.append(TasteCandidate(isbn13, float(score), rank, _clean_keywords(c.get("matched_keywords"))))

    return TasteResponse(
        status=STATUS_SUCCESS,
        model_version=raw["model_version"],
        dataset_version=raw["dataset_version"],
        candidate_count=count,
        candidates=kept,
    )


# ---------------------------------------------------------------------------
# 가짜 취향 모델 (정해진 규칙)
# ---------------------------------------------------------------------------

# 키워드 사전: 한 곳에만 둔다. 책의 키워드는 이 순서로 정렬된다
# (장르 이름이 아니라 키워드 단어라서 L5에서 바꾸지 않음. "판타지" ⊂ "판타지·무협"처럼 부분 글자로 찾음)
MOCK_KEYWORDS = (
    "성장", "위로", "따뜻", "잔잔", "힐링", "가족", "우정", "사랑", "이별", "추리",
    "미스터리", "판타지", "모험", "일상", "여행", "바다", "고양이", "역사", "긴장", "유쾌",
    "희망", "상처", "회복", "관계", "꿈",
)
MOCK_MODEL_VERSION = "mock-taste-0.1"
MOCK_DATASET_VERSION = "mock"
KEYWORD_BONUS = 0.15  # 키워드 하나당 더하는 점수


def asked_words(request: TasteRequest) -> list[str]:
    """물어본 단어: query(원문 + 직접 입력) · genres · moods · topics 에 들어 있는 사전 단어

    부분 글자로 찾는다 ("판타지" ⊂ "판타지·모험", "성장" ⊂ "성장·인생")
    L8 2단계: genres · moods · topics 모두 버튼 ID 라서 화면 글자(label)로 바꿔서 찾는다
    """
    labels = [label_of(v) for v in [*request.genres, *request.moods, *request.topics]]
    text = " ".join([request.query, *labels])
    return [k for k in MOCK_KEYWORDS if k in text]


def cue_words(request: TasteRequest) -> list[str]:
    """고른 장르 · 스토리 · 소재 버튼의 태그 단어 (L6 cue_terms 자리, 작업지시서 L8 0-4), 고른 순서 · 중복 제거

    태그 단어 = 버튼에 붙은 표준 태그의 canonical_tag + query_aliases + book_aliases (standard_tags.py)
    책 키워드 · 소개에 이 단어가 있으면 그 취향과 맞는 책. L8 4단계: 장르 버튼의 태그 단어도 (예: GB02 미스터리 · 본격 추리)
    """
    words: list[str] = []
    for button_id in [*request.genres, *request.moods, *request.topics]:
        button = BUTTONS_BY_ID.get(button_id)
        if button:
            words.extend(button.words())
    return _unique(words)


def book_text(book) -> str:
    """취향 단어를 찾을 책 글자: 제목 + 소개 + 키워드 (L6: 실데이터 책은 keywords_merged_json 도)"""
    return " ".join([book.title, book.description, *json_list(book.keywords_merged_json)])


def base_taste_score(query: str, isbn13: str) -> float:
    """[가짜] 0.30~0.70 고정값: query + isbn13 의 SHA-256 첫 바이트로 만든다 (같은 입력이면 항상 같은 값)

    앞에 "taste|"를 붙여 mock 추천기의 fake_score 와 같은 값이 나오지 않게 한다 (결정기록 11/26 L4 1단계)
    """
    digest = hashlib.sha256(f"taste|{query}|{isbn13}".encode("utf-8")).digest()
    return 0.30 + (digest[0] / 255) * 0.40


class MockTasteModel:
    """규칙 기반 가짜 취향 모델 (진짜 모델이 오기 전까지, 같은 입력이면 항상 같은 결과)

    진짜 모델처럼 노션 7번 JSON 모양 dict 를 돌려준다 → 같은 검사(check_taste_output)를 거친다.
    """

    def candidates(self, db: Session, request: TasteRequest) -> dict:
        # 1) 후보: 소장 + 인기 제외 + HIGH 제외 (KDC genre · 도서관은 AI에 보내지 않으므로 여기서 거르지 않음 → 추천기가 거름)
        isbns = filter_candidates(db, None, None, None)
        books = crud.get_books(db, isbns)
        # L6 5단계: 장르를 골랐으면 그중 하나라도 가진 책만 (API 규격 v3 "선택 장르 OR 탐색").
        #   L8 4단계: 책의 장르 = 장르 버튼 칸(major_genre_ids_json, 도서 마스터 major_1~3). 세부 장르 14개 칸은 보지 않음
        #   장르 버튼 칸이 없는 샘플 책은 이때 빠진다 (장르 채우기도 고른 장르가 없는 책은 넣지 않음)
        if request.genres:
            wanted = set(request.genres)
            isbns = [i for i in isbns if wanted & set(json_list(books[i].major_genre_ids_json))]

        # 2) 책마다 일치 키워드 · 점수 (사전 단어 + 고른 버튼의 태그 단어)
        words = _unique([*asked_words(request), *cue_words(request)])
        scored = []
        for isbn13 in isbns:
            text = book_text(books[isbn13])
            keywords = [w for w in words if w in text][:KEYWORD_MAX_COUNT]
            score = min(1.0, base_taste_score(request.query, isbn13) + KEYWORD_BONUS * len(keywords))
            scored.append((round(score, 2), isbn13, keywords))

        # 3) 점수 높은 순 (같으면 isbn 순), 최대 50개, rank 1부터
        scored.sort(key=lambda row: (-row[0], row[1]))
        limit = min(max(request.top_k, 0), MAX_CANDIDATES)
        candidates = [
            {"isbn13": isbn13, "preference_score": score, "rank": rank, "matched_keywords": keywords}
            for rank, (score, isbn13, keywords) in enumerate(scored[:limit], start=1)
        ]
        return {
            "status": STATUS_SUCCESS,
            "model_version": MOCK_MODEL_VERSION,
            "dataset_version": MOCK_DATASET_VERSION,
            "candidate_count": len(candidates),
            "candidates": candidates,
        }
