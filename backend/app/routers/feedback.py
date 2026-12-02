"""추천 반응 API (L11.2): 이 책의 내 반응 조회 · 저장(바꿈) · 취소

- 회원 전용: 로그인 안 하면 401 "로그인이 필요해요" (내 서재 API 와 같은 require_user)
- 주소에 회원 번호를 받지 않는다 → 쿠키의 회원 것만 보고 바꾼다 (남의 반응은 볼 수도 바꿀 수도 없음)
- PUT · DELETE 는 요청 출처 검사(app/origin_check.py)를 먼저 통과해야 한다
- ISBN 형식이 틀리거나 없는 책은 404 "책을 찾을 수 없습니다" (내 서재 · 상세 API 와 같은 규칙)
- 422 는 새 API 끼리 같은 모양 {"detail": "입력한 내용을 확인해 주세요"}
- 반응은 저장만 한다. 추천 순위 · 점수에는 쓰지 않는다 (작업지시서 0장 5)
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_crud, crud
from app.config import get_recommender_name
from app.db import get_db
from app.models import Book, User
from app.routers.auth import _INVALID_INPUT_RESPONSE, HideInputValidationRoute
from app.routers.books import NOT_FOUND_DETAIL, is_isbn13
from app.routers.bookshelf import _LOGIN_REQUIRED_RESPONSE, require_user
from app.schemas import ErrorResponse, FeedbackPutRequest, FeedbackResponse

router = APIRouter(prefix="/api/feedback", route_class=HideInputValidationRoute)

_NOT_FOUND_RESPONSE = {
    "model": ErrorResponse,
    "description": "ISBN 형식이 틀렸거나 없는 책",
    "content": {"application/json": {"example": {"detail": NOT_FOUND_DETAIL}}},
}


def _find_book(db: Session, isbn13: str) -> Book:
    """형식이 틀린 번호는 DB 를 찾지 않고 404, 없는 책도 404 (같은 문장)"""
    if not is_isbn13(isbn13):
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    book = crud.get_book(db, isbn13)
    if book is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    return book


@router.get(
    "/{isbn13}",
    response_model=FeedbackResponse,
    responses={401: _LOGIN_REQUIRED_RESPONSE, 404: _NOT_FOUND_RESPONSE},
)
def get_my_feedback(isbn13: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """이 책의 내 반응 (남기지 않았으면 reaction 이 null)"""
    _find_book(db, isbn13)
    item = auth_crud.get_feedback(db, user.id, isbn13)
    if item is None:
        return FeedbackResponse(isbn13=isbn13, reaction=None, displayed_rank=None)
    return FeedbackResponse(isbn13=isbn13, reaction=item.reaction, displayed_rank=item.displayed_rank)


@router.put(
    "/{isbn13}",
    response_model=FeedbackResponse,
    responses={401: _LOGIN_REQUIRED_RESPONSE, 404: _NOT_FOUND_RESPONSE, 422: _INVALID_INPUT_RESPONSE},
)
def put_my_feedback(
    isbn13: str,
    req: FeedbackPutRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """반응 저장 · 바꿈 (둘 다 200). 같은 요청을 두 번 보내도 결과가 같다 (멱등)"""
    book = _find_book(db, isbn13)
    user_id = user.id  # rollback 뒤에도 쓰려고 미리 꺼내 둠
    recommender = get_recommender_name()  # 누른 때 서버의 RECOMMENDER (mock · ml_mock · ai)
    try:
        item = auth_crud.save_feedback(db, user_id, book, req.reaction, req.displayed_rank, recommender)
        db.commit()
    except IntegrityError:
        # 같은 책에 거의 동시에 두 번 눌러 다른 요청이 먼저 새 줄을 만든 경우:
        # 되감고 다시 저장하면 이번엔 그 줄을 찾아 바꾼다 → 고유 키 덕분에 줄은 하나뿐
        db.rollback()
        item = auth_crud.save_feedback(db, user_id, book, req.reaction, req.displayed_rank, recommender)
        db.commit()
    return FeedbackResponse(isbn13=isbn13, reaction=item.reaction, displayed_rank=item.displayed_rank)


@router.delete("/{isbn13}", status_code=204, responses={401: _LOGIN_REQUIRED_RESPONSE})
def delete_my_feedback(isbn13: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """반응 취소. 남긴 반응이 없어도(형식이 틀린 번호 포함) 204 (내 서재 빼기와 같음)"""
    auth_crud.delete_feedback(db, user.id, isbn13)
    db.commit()
    return Response(status_code=204)
