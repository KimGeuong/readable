"""추가 질문 판단 API (L3 작업지시서 3-4)

POST /api/preferences/clarify — 문장 검색 뒤 "질문을 더 할지"를 서버가 판단한다.
  - 로그인 불필요, 쿠키를 쓰지 않음 (/api/recommend 와 같은 취급)
  - 출처 검사(origin_check.py) 대상이 아님: /api/auth/ · /api/bookshelf 밖이라 자동으로 빠짐
  - 입력 검사는 schemas.ClarifyRequest (위반 → 422)
  - ⚠️ 검색 문장·답은 저장하지 않고 로그에도 남기지 않는다
"""
from fastapi import APIRouter, Depends

from app.clarifier import Clarifier, get_clarifier
from app.preferences import MAX_QUESTIONS
from app.schemas import ClarifyQuestion, ClarifyRequest, ClarifyResponse

router = APIRouter(prefix="/api/preferences")


@router.post("/clarify", response_model=ClarifyResponse)
def clarify(req: ClarifyRequest, clarifier: Clarifier = Depends(get_clarifier)):
    asked = len(req.answers)
    # 답이 이미 2개면 판단기에 묻지 않고 항상 "그만" (판단기가 바뀌어도 최대 2번을 지키려고)
    question = None if asked >= MAX_QUESTIONS else clarifier.next_question(req.query, req.answers)
    if question is None:
        return ClarifyResponse(needs_clarification=False, asked=asked, max_questions=MAX_QUESTIONS, question=None)
    return ClarifyResponse(
        needs_clarification=True,
        asked=asked,
        max_questions=MAX_QUESTIONS,
        question=ClarifyQuestion(id=question.id, text=question.text, options=list(question.options), multiple=True),
    )
