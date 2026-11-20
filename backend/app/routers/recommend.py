"""추천 API (1단계: 고정된 가짜 결과를 돌려주는 Mock)

3단계에서 실제 추천 로직을 별도 모듈로 분리할 예정이다.
지금은 '응답 형식'을 먼저 확정하는 것이 목적이다.
"""
from fastapi import APIRouter

from app import mock_data
from app.routers.books import get_holdings
from app.schemas import RecommendedBook, RecommendRequest, RecommendResponse

router = APIRouter(prefix="/api")


@router.post("/recommend", response_model=RecommendResponse)
def recommend(req: RecommendRequest):
    results = []
    for i, book in enumerate(mock_data.BOOKS):
        holdings = get_holdings(book["isbn13"])
        # 도서관 코드가 주어졌으면 그 도서관 소장 정보만 남긴다
        if req.lib_codes:
            holdings = [h for h in holdings if h.lib_code in req.lib_codes]
        results.append(
            RecommendedBook(
                isbn13=book["isbn13"],
                title=book["title"],
                score=round(0.9 - i * 0.1, 2),  # 가짜 점수
                reason=f"[샘플] '{req.query}'와(과) 관련 있어 보이는 책입니다",
                holdings=holdings,
            )
        )
    return RecommendResponse(books=results[: req.top_k])
