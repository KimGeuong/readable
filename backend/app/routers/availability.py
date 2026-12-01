"""추천 책 대출 가능 여부 API (L10 3단계, 결정기록 L10 ①)

GET /api/availability?isbn13=9788937460449,9791190000001  (쉼표로 1~5개)
  - 로그인 없이 됨 (검색 · 추천처럼). 추천 API 와 따로 불러서 추천이 이 조회를 기다리지 않음
  - 응답은 늘 200 (정보나루가 실패해도 "상태 확인 불가"). 입력이 틀렸을 때만 422
  - 키 · 정보나루 주소 · 오류 내용은 응답에 넣지 않는다
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import availability
from app.config import get_library_api_settings
from app.db import get_db
from app.routers.books import is_isbn13
from app.schemas import AvailabilityItem, AvailabilityResponse, ErrorResponse

router = APIRouter(prefix="/api")

# 입력이 틀렸을 때 문장 (보낸 값은 되돌려 주지 않음)
INVALID_DETAIL = "isbn13 은 13자리 숫자를 쉼표로 이어 1~5개 보내 주세요"
# 13자리 × 5개 + 쉼표 4개. 이보다 길면 나눠 보지도 않고 거절
MAX_PARAM_LENGTH = 13 * availability.MAX_ISBNS + (availability.MAX_ISBNS - 1)


def parse_isbns(raw: str) -> list[str]:
    """"a,b,c" → [a, b, c] (받은 순서, 중복은 하나로). 틀리면 422

    - 1~5개, 각각 0~9 숫자 13개 (공백 · 빈 칸 · 전각 숫자 거절)
    """
    if len(raw) > MAX_PARAM_LENGTH:
        raise HTTPException(status_code=422, detail=INVALID_DETAIL)
    parts = raw.split(",")
    if not 1 <= len(parts) <= availability.MAX_ISBNS or not all(is_isbn13(p) for p in parts):
        raise HTTPException(status_code=422, detail=INVALID_DETAIL)
    return list(dict.fromkeys(parts))  # 순서를 지키며 중복 제거


@router.get(
    "/availability",
    response_model=AvailabilityResponse,
    responses={422: {"model": ErrorResponse, "description": "isbn13 형식 · 개수가 틀림"}},
)
def get_availability(
    isbn13: str = Query(..., description="13자리 ISBN 1~5개를 쉼표로 이어서 (예: 9788937460449,9791190000001)"),
    db: Session = Depends(get_db),
):
    isbns = parse_isbns(isbn13)
    results = availability.lookup(db, isbns, get_library_api_settings())
    return AvailabilityResponse(
        items=[
            AvailabilityItem(isbn13=r.isbn13, status=r.status, checked_at=r.checked_at, stale=r.stale)
            for r in results
        ]
    )
