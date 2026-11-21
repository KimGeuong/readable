"""API에서 주고받는 데이터의 '모양'을 정의하는 파일.

Pydantic 모델을 쓰면 FastAPI가 자동으로
- 요청 값 검사 (예: query가 없으면 422 에러)
- 응답 형식 맞추기
- /docs 문서 자동 생성
을 해준다.
"""
from pydantic import BaseModel, ConfigDict, Field


class Holding(BaseModel):
    """어떤 도서관이 이 책을 가지고 있는지"""
    lib_code: str
    homepage: str


class RecommendRequest(BaseModel):
    """POST /api/recommend 요청 본문"""
    query: str = Field(..., min_length=1, description="읽고 싶은 책에 대한 설명 (필수)")
    genre: str | None = Field(None, description="장르 (선택)")
    lib_codes: list[str] | None = Field(None, description="도서관 코드 목록 (선택)")
    top_k: int = Field(5, ge=1, le=50, description="추천 받을 책 수 (기본 5)")


class RecommendedBook(BaseModel):
    isbn13: str
    title: str
    score: float
    reason: str
    holdings: list[Holding]


class RecommendResponse(BaseModel):
    books: list[RecommendedBook]


class BookDetail(BaseModel):
    """GET /api/books/{isbn13} 응답: 책 소개 + 소장 목록"""
    isbn13: str
    title: str
    authors: str
    publisher: str
    description: str
    holdings: list[Holding]


class ErrorResponse(BaseModel):
    """에러 응답 모양 (예: 404일 때 {"detail": "책을 찾을 수 없습니다"})"""
    detail: str


class Library(BaseModel):
    # DB에서 꺼낸 객체(models.Library)를 그대로 이 모양으로 바꿀 수 있게 허용
    model_config = ConfigDict(from_attributes=True)

    lib_code: str
    name: str
    address: str
    homepage: str
