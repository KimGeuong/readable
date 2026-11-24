"""API에서 주고받는 데이터의 '모양'을 정의하는 파일.

Pydantic 모델을 쓰면 FastAPI가 자동으로
- 요청 값 검사 (예: query가 없으면 422 에러)
- 응답 형식 맞추기
- /docs 문서 자동 생성
을 해준다.
"""
import re
import unicodedata
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# 검색 문장 최대 길이: 프론트 입력칸(maxLength=500)과 같다
QUERY_MAX_LENGTH = 500

# 검색 문장 규칙 (백엔드 보완 B1)
#   - strip_whitespace: 앞뒤 공백(스페이스·탭·줄바꿈·전각 공백)을 먼저 지운다 → "  모험  " 은 "모험" 으로 처리
#   - 지운 뒤 길이로 검사: 비었으면(공백만 보낸 경우 포함) 422, 500자를 넘으면 422
#   프론트도 같은 규칙으로 막지만, 다른 프로그램이 API를 직접 부를 때를 위해 서버에서도 검사한다
QueryText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=QUERY_MAX_LENGTH),
]


class Holding(BaseModel):
    """어떤 도서관이 이 책을 가지고 있는지"""
    lib_code: str
    homepage: str


class RecommendRequest(BaseModel):
    """POST /api/recommend 요청 본문"""
    query: QueryText = Field(
        ..., description="읽고 싶은 책에 대한 설명 (필수, 앞뒤 공백을 뺀 1~500자)"
    )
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


# ---------------------------------------------------------------------------
# 로그인 L1: 회원가입 · 로그인 (작업지시서 3-1 입력 규칙)
#   화면도 같은 규칙으로 미리 안내하지만, API를 직접 부르는 경우를 위해 서버가 반드시 검사한다.
# ---------------------------------------------------------------------------

LOGIN_ID_MIN, LOGIN_ID_MAX = 4, 20
PASSWORD_MIN, PASSWORD_MAX = 8, 64
NICKNAME_MIN, NICKNAME_MAX = 2, 20

# 아이디: 영어 소문자 a-z 와 숫자 0-9 만 (\d·isdigit 은 전각·아랍 숫자도 받아서 쓰지 않음)
LOGIN_ID_PATTERN = re.compile(r"[a-z0-9]{4,20}")

# 닉네임에 쓸 수 없는 문자 종류 (유니코드 분류, 결정기록 11/24 질문 4)
#   Cc = 제어 문자 (줄바꿈 \n, 탭 \t 등)
#   Cf = 보이지 않는 서식 문자 (폭 없는 공백 U+200B, 글자 방향을 뒤집는 U+202E 등)
#   Zl, Zp = 줄 나눔 · 문단 나눔 문자 (U+2028, U+2029)
NICKNAME_FORBIDDEN_CATEGORIES = {"Cc", "Cf", "Zl", "Zp"}


def is_valid_login_id(value: str) -> bool:
    """아이디 규칙: 영어 소문자·숫자만 4~20자 (처음부터 끝까지 전체 일치)"""
    return LOGIN_ID_PATTERN.fullmatch(value) is not None


class SignupRequest(BaseModel):
    """POST /api/auth/signup 요청 본문 (비밀번호 확인 칸은 화면에서만 비교하고 보내지 않음)"""
    login_id: str = Field(..., description="아이디: 영어 소문자·숫자 4~20자")
    # 비밀번호는 앞뒤 공백을 지우지 않는다 (입력한 그대로 해시)
    password: str = Field(
        ..., min_length=PASSWORD_MIN, max_length=PASSWORD_MAX, description="비밀번호 8~64자"
    )
    # 닉네임은 앞뒤 공백을 지운 뒤 2~20자
    nickname: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=NICKNAME_MIN, max_length=NICKNAME_MAX)
    ] = Field(..., description="닉네임: 앞뒤 공백을 뺀 2~20자")

    @field_validator("login_id")
    @classmethod
    def _check_login_id(cls, value: str) -> str:
        if not is_valid_login_id(value):
            raise ValueError("아이디 규칙에 맞지 않음")
        return value

    @field_validator("nickname")
    @classmethod
    def _check_nickname(cls, value: str) -> str:
        if any(unicodedata.category(ch) in NICKNAME_FORBIDDEN_CATEGORIES for ch in value):
            raise ValueError("닉네임에 쓸 수 없는 문자")
        return value


class UserOut(BaseModel):
    """회원가입·로그인 성공 응답, /api/auth/me 의 user (비밀번호·세션 정보는 절대 넣지 않음)"""
    # 구글 회원(L2)은 아이디가 없어서 null. 아이디 회원의 응답은 전과 같다 (작업지시서 3-5)
    login_id: str | None
    nickname: str


class LoginRequest(BaseModel):
    """POST /api/auth/login 요청 본문

    아이디·비밀번호의 규칙(길이·글자 종류)은 여기서 검사하지 않는다.
    규칙에 안 맞는 값도 422가 아니라 "아이디 또는 비밀번호가 틀렸어요"(401)로 답한다 (결정기록 11/24 질문 3).
    칸이 없거나 글자가 아닌 값이면 422 (입력값 없는 문장).
    """
    login_id: str
    password: str
    remember: bool = Field(False, description="로그인 상태 유지 (체크하면 14일)")


class MeResponse(BaseModel):
    """GET /api/auth/me 응답: 로그인했으면 user, 아니면 null (로그인 안 한 것은 오류가 아님)"""
    user: UserOut | None


# ---------------------------------------------------------------------------
# 로그인 L1: 내 책장
# ---------------------------------------------------------------------------


class BookshelfAddRequest(BaseModel):
    """POST /api/bookshelf 요청 본문"""
    isbn13: str = Field(..., description="담을 책의 ISBN (0~9 숫자 13자리, 형식이 틀리면 404)")


class BookshelfBook(BaseModel):
    """내 책장의 책 한 권 (GET 목록의 한 줄, POST 담기 성공 응답)"""
    isbn13: str
    title: str
    authors: str
    publisher: str
    added_at: datetime = Field(..., description="담은 시각 (UTC, 예: 2026-11-24T03:00:00Z)")


class BookshelfResponse(BaseModel):
    """GET /api/bookshelf 응답: 최근에 담은 순"""
    books: list[BookshelfBook]


# ---------------------------------------------------------------------------
# 구글 로그인 L2
# ---------------------------------------------------------------------------


class GoogleEnabledResponse(BaseModel):
    """GET /api/auth/google/enabled 응답: 구글 로그인을 쓸 수 있는지만 (설정 값은 알려 주지 않음)"""
    enabled: bool = Field(..., description=".env 에 GOOGLE_… 설정 3개가 모두 있으면 true")
