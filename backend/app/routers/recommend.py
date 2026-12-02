"""추천 API

이 파일은 '연결'만 한다:
  1) 추천기(recommender.py)에게 isbn13 + 점수 목록을 받고
  2) DB(crud.py)에서 책 제목·소장 도서관을 채워서
  3) 약속한 응답 모양(schemas.py)으로 돌려준다.

L3(추가 질문·취향 설문)에서 추가한 것 — 선택 칸 answers · preferences 가 없으면 지금과 완전히 같다
  - answers: 원문 + 답을 합친 문장을 추천기에 넘긴다 (Recommender 약속은 그대로)
  - preferences(세부 장르 · 분위기 · 주제): 거르지 않고 칸 그대로 추천기에 넘긴다 (context)
    L5(11/26): 언어권·형식 거르기(literature_rules.py)는 설문에서 빠져서 삭제했다
  - 둘이 같이 오면 둘 다 추천기에 넘긴다
  - 기본 추천 이유(make_reason)는 원문 query 로 만든다 ([샘플] 책만, L9.3)
L9.3(12/02): 실데이터 책의 이유는 router 가 PM 문장 틀로 만든다 (app/reasons.py, 결정기록 L9.3 ①~⑦)
  - 재료: 책의 태그(book_tags, 해시태그와 같은 조회) · 장르 버튼 · 사용자가 직접 고른 버튼(설문 → 추가 질문 답)
  - reason = 카드 1문장, reason_detail = 상세 문장. 근거가 없으면 둘 다 "" (화면이 숨김). 추천기가 준 이유는 쓰지 않음
  - R09(의미 검색 문장)는 추천기가 semantic_reason=True(ai) 이고 입력 문장(원문 · 추가 질문 직접 입력)이 있을 때만
  - L9.4: R12(고른 취향 문장)는 semantic_reason=True(ai) 이고 고른 버튼(장르 · 스토리 · 소재)이 1개 이상일 때만
          (ml_mock · mock 은 진짜 AI 가 아니라서 R12 안 씀 → 근거 없으면 숨김 그대로)
  - [샘플] 책은 지금 그대로 (추천기 이유 또는 make_reason, reason_detail = null)
  ⚠️ 검색 문장·답·설문은 저장하지 않고 로그에도 남기지 않는다
L11.1(12/02): 같은 취향으로 다른 책 보기 (결정기록 L11.1 ①~④)
  - /api/recommend 응답 끝에 search_id · rounds_left 만 추가 (books 와 책 칸은 그대로)
  - POST /api/recommend/more {search_id}: 첫 추천의 후보(서버 메모리, app/search_store.py)에서 다음 책들
    → AI 를 다시 부르지 않는다. 책 → 응답 칸은 첫 추천과 같은 함수(_build_books)
  - 서버 메모리에는 검색 문장 원문을 넣지 않는다 ([샘플] 책 후보가 있을 때만 기존 [샘플] 기본 이유 문장)
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import crud
from app.covers import clean_cover_url
from app.db import get_db
from app.hashtags import get_book_tags, hashtags_from
from app.models import Book
from app.preferences import CLARIFY_QUESTIONS_BY_ID, label_of
from app.reasons import Selection, build_reason
from app.recommender import (
    SAMPLE_REASON_LABEL,
    Recommendation,
    RecommendContext,
    Recommender,
    get_recommender,
    json_list,
    reason_label,
)
from app.schemas import (
    ClarifyAnswer,
    RecommendedBook,
    RecommendMoreRequest,
    RecommendRequest,
    RecommendResponse,
)
from app.search_store import ReasonInputs, SearchStore, get_search_store
from app.taste_model import TasteOutputError, build_taste_request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

# 취향 모델 응답을 쓸 수 없을 때 (503). 서버 내부 내용은 넣지 않는다
SERVICE_UNAVAILABLE_MESSAGE = "추천을 잠시 사용할 수 없어요. 잠시 후 다시 시도해 주세요."
# L11.1: 기억이 없을 때 (404). 모르는 id · 시간 지남 · 다 씀 · 서버 재시작 모두 같은 문장 (어느 쪽인지 알려 주지 않음)
SEARCH_EXPIRED_MESSAGE = "처음부터 다시 검색해 주세요."


def make_reason(query: str, book: Book) -> str:
    """[임시] 추천 이유 문장. AI가 붙으면 더 구체적인 이유로 바뀔 예정

    L6 4단계: 문장 없이 취향만 보낸 요청이면 문장 대신 "고른 취향"으로 (빈 따옴표 '' 가 보이지 않게)
    L6 7단계: 실데이터 책이면 앞머리가 [샘플] 대신 [시험용] ([샘플] 책은 그대로)
    """
    return default_reason(query, reason_label(book.source_group))


def default_reason(query: str, label: str = SAMPLE_REASON_LABEL) -> str:
    """make_reason 의 문장 부분 (L11.1 에서 나눔, 문장 그대로). [샘플] 책 문장을 책 없이 미리 만들 때 쓴다"""
    if not query:
        return f"{label} 고른 취향에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"
    return f"{label} '{query}' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)"


def has_text(value: str | None) -> bool:
    """글자가 실제로 있는지: None, "", 공백만("   ", 탭·줄바꿈·전각 공백) 이면 False (백엔드 보완 B2)"""
    return bool(value and value.strip())


def build_recommender_query(query: str, answers: list[ClarifyAnswer]) -> str:
    """[임시] 추천기에 넘길 문장 = 원문 + 건너뛰지 않은 답마다 " / {질문 이름}: {고른 값들}, {직접 입력}"

    예) "재미있는 책 / 분위기: 밝고 유쾌한 / 이야기: 가족과 부모·자녀, 고양이 이야기"
    - 원문은 자르지 않는다 (500자를 넘어도 됨, 추천기 안에서만 쓰는 문장)
    - 답이 없거나 모두 건너뛰었으면 원문 그대로 → 추천 결과가 전과 같다
    - L6 4단계: 답의 선택지는 ID 로 오므로 화면 글자(label)로 바꿔 넣는다 (추천기 안에서만 쓰는 문장)
    """
    parts = [query]
    for answer in answers:
        if answer.skipped:
            continue
        values = [*(label_of(c) for c in answer.choices), *([answer.text] if answer.text else [])]
        parts.append(f"{CLARIFY_QUESTIONS_BY_ID[answer.question_id].name}: {', '.join(values)}")
    return " / ".join(parts)


@router.post("/recommend", response_model=RecommendResponse)
def recommend(
    req: RecommendRequest,
    db: Session = Depends(get_db),  # 요청마다 DB 세션을 자동으로 받음
    recommender: Recommender = Depends(get_recommender),  # 지금 쓸 추천기를 자동으로 받음
    store: SearchStore = Depends(get_search_store),  # L11.1: 후보 기억 (서버 메모리)
):
    # L6 4단계: 문장 없이 취향만 보낸 요청이면 원문은 빈 글자 "" (만든 문장을 넣지 않는다)
    query = req.query or ""
    recommender_query = build_recommender_query(query, req.answers)

    # L4: 원문 · 답 · 설문을 칸 그대로 추천기에 넘긴다 (mock 은 쓰지 않음 → 결과 그대로, ml_mock 이 씀)
    #     genres 는 받은 순서(= 순위) 그대로 들어간다
    context = RecommendContext(
        query=query,
        answers=[a.model_dump() for a in req.answers],
        preferences=req.preferences.model_dump() if req.preferences else None,
    )

    # L11.1: 추천기가 후보 묶음까지 줄 수 있으면(mock · ml_mock · ai) 함께 받는다. 결과(recs)는 recommend() 와 같다
    #        (테스트용 가짜 추천기처럼 recommend 만 있으면 지금처럼 — 기억하지 않음, 남은 횟수 0)
    recommend_pool = getattr(recommender, "recommend_pool", None)
    try:
        if recommend_pool is not None:
            recs, pool = recommend_pool(db, recommender_query, req.genre, req.lib_codes, req.top_k, context=context)
        else:
            recs = recommender.recommend(db, recommender_query, req.genre, req.lib_codes, req.top_k, context=context)
            pool = None
    except TasteOutputError:
        # L5: 취향 모델 응답이 약속과 다르면 전체를 버리고 503. 어떤 검사에 걸렸는지는 화면에 보이지 않는다
        raise HTTPException(status_code=503, detail=SERVICE_UNAVAILABLE_MESSAGE) from None

    # L9.3: 이유 재료 — 직접 고른 버튼(추천에 쓴 것과 같은 순서) · R09 를 쓸 수 있는지
    # L9.4: R12 를 쓸 수 있는지 (진짜 AI + 고른 버튼 1개 이상)
    taste_request = build_taste_request(context.query, context.answers, context.preferences)
    selection = Selection.from_request(taste_request)
    is_ai = getattr(recommender, "semantic_reason", False)
    reason_inputs = ReasonInputs(
        selection=selection,
        semantic=is_ai and bool(taste_request.query),
        taste=is_ai and selection.has_any(),
        sample_reason=default_reason(query),  # [샘플] 책 기본 문장 (원문 query, make_reason 과 같은 문장)
    )

    results = _build_books(db, recs, req.lib_codes, reason_inputs)

    # L11.1: 더 보여 줄 책이 있으면 후보를 기억하고 search_id 를 붙인다 (보여 준 책 = 추천기가 고른 책 모두)
    search_id, rounds_left = None, 0
    if pool is not None:
        search_id, rounds_left = store.start(pool, [r.isbn13 for r in recs], req.top_k, req.lib_codes, reason_inputs)
    return RecommendResponse(books=results, search_id=search_id, rounds_left=rounds_left)


@router.post("/recommend/more", response_model=RecommendResponse)
def recommend_more(
    req: RecommendMoreRequest,
    db: Session = Depends(get_db),
    store: SearchStore = Depends(get_search_store),
):
    """L11.1: 같은 취향으로 다른 책 보기 — 기억한 후보에서 이미 보여 준 책을 빼고 다음 책들 (결정기록 L11.1 ①④)

    AI · 정보나루 등 바깥 호출 없음 (DB 조회만). 기억이 없으면 404 (모르는 id · 시간 지남 · 다 씀 · 서버 재시작 모두 같은 응답)
    ⚠️ search_id 는 로그에 남기지 않는다
    """
    nxt = store.take_next(req.search_id)
    if nxt is None:
        raise HTTPException(status_code=404, detail=SEARCH_EXPIRED_MESSAGE)
    recs = [Recommendation(isbn13=isbn13, score=score, reason=nxt.reasons.get(isbn13)) for isbn13, score in nxt.picked]
    results = _build_books(db, recs, list(nxt.lib_codes) if nxt.lib_codes else None, nxt.reason_inputs)
    logger.info("같은 취향 다시 보기: %d권, 남은 횟수 %d", len(results), nxt.rounds_left)
    return RecommendResponse(
        books=results,
        search_id=req.search_id if nxt.rounds_left else None,
        rounds_left=nxt.rounds_left,
    )


def _build_books(db: Session, recs: list[Recommendation], lib_codes: list[str] | None,
                 reason_inputs: ReasonInputs) -> list[RecommendedBook]:
    """추천기가 고른 책 → 응답 칸 (책 정보 · 소장 · 해시태그 · 이유 · 표지). DB 조회만, 바깥 호출 없음

    L11.1: 첫 추천과 "같은 취향으로 다른 책 보기"가 같이 쓰려고 recommend() 에서 그대로 뺐다 (규칙 그대로)
    """
    isbns = [r.isbn13 for r in recs]
    books = crud.get_books(db, isbns)
    holdings = crud.get_holdings(db, isbns, lib_codes)
    tags = get_book_tags(db, isbns)  # L9.3: 해시태그와 이유가 같은 조회 결과를 씀
    hashtags = hashtags_from(tags)  # L9: 책마다 해시태그 (mock · ml_mock 모두 여기서 같은 함수로)

    results = []
    for r in recs:  # 추천기가 정한 순서(점수 순)를 그대로 유지
        book = books.get(r.isbn13)
        if book is None:
            continue  # 추천기가 DB에 없는 책을 주면 건너뜀 (AI 교체 대비 안전장치)
        if book.source_group is None:
            # [샘플] 책: 지금 그대로 — 추천기가 이유를 줬으면 글자 그대로, 없거나 공백뿐이면 기본 문장 (원문 query)
            reason = r.reason if has_text(r.reason) else reason_inputs.sample_reason
            reason_detail = None
        else:
            # 실데이터 책: PM 문장 틀 (근거가 없으면 둘 다 "" → 화면이 숨김)
            text = build_reason(book.isbn13, json_list(book.major_genre_ids_json), tags.get(r.isbn13, []),
                                reason_inputs.selection, reason_inputs.semantic, reason_inputs.taste)
            reason, reason_detail = text.short, text.detail
        results.append(
            RecommendedBook(
                isbn13=book.isbn13,
                title=book.title,
                score=r.score,
                reason=reason,
                holdings=holdings[r.isbn13],
                hashtags=hashtags.get(r.isbn13, []),
                cover_url=clean_cover_url(book.cover_image_url),  # L9.1: DB 원본을 정리해서 (못 쓰면 None)
                reason_detail=reason_detail,  # L9.3
            )
        )
    return results
