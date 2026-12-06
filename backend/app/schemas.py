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
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.preferences import (
    ANSWER_TEXT_MAX,
    CLARIFY_QUESTIONS_BY_ID,
    MAX_QUESTIONS,
    PREFERENCE_GROUPS,
)

# L11.1: search_id 모양 = secrets.token_urlsafe(32) 결과 43글자 (app/search_store.py). 다르면 422
SEARCH_ID_PATTERN = r"^[A-Za-z0-9_-]{43}$"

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


# ---------------------------------------------------------------------------
# 추가 질문·취향 설문 L3 (작업지시서 3-3 · 3-4)
#   화면도 같은 규칙으로 막지만, API를 직접 부르는 경우를 위해 서버가 다시 검사한다 (위반 → 422).
#   ⚠️ 여기서 검사하는 값(검색 문장·답·설문)은 로그에 남기지 않는다.
# ---------------------------------------------------------------------------

def _no_duplicates(values: list[str]) -> bool:
    return len(values) == len(set(values))


class ClarifyAnswer(BaseModel):
    """추가 질문에 대한 답 하나

    - choices: 고른 선택지 ID (그 질문의 선택지 안의 값만, 중복 금지. L8: mood = 스토리 버튼 SB…, theme = 소재 버튼 MB…)
    - text: 직접 입력 (선택). 앞뒤 공백을 지운 뒤 1~100자, 비면 null. 줄바꿈·제어·보이지 않는 서식 문자 금지
    - skipped: "잘 모르겠어요/상관없어요" → true 면 choices 는 비고 text 는 null
    """
    question_id: Literal["mood", "theme"] = Field(..., description="질문 id: mood 또는 theme")
    choices: list[str] = Field(default_factory=list, description="고른 선택지 (여러 개)")
    text: str | None = Field(None, description="직접 입력 (선택, 앞뒤 공백을 뺀 1~100자)")
    skipped: bool = Field(False, description="건너뛰었으면 true")

    @field_validator("text")
    @classmethod
    def _check_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None  # 공백뿐이면 "입력 안 함"
        if len(value) > ANSWER_TEXT_MAX:
            raise ValueError("직접 입력은 100자까지")
        # 닉네임과 같은 금지 문자 규칙 (NICKNAME_FORBIDDEN_CATEGORIES 는 이 파일 아래쪽, 검사할 때 읽음)
        if any(unicodedata.category(ch) in NICKNAME_FORBIDDEN_CATEGORIES for ch in value):
            raise ValueError("직접 입력에 쓸 수 없는 문자")
        return value

    @model_validator(mode="after")
    def _check_answer(self) -> "ClarifyAnswer":
        options = CLARIFY_QUESTIONS_BY_ID[self.question_id].options
        if not _no_duplicates(self.choices):
            raise ValueError("같은 선택지를 두 번 고름")
        if any(choice not in options for choice in self.choices):
            raise ValueError("그 질문의 선택지가 아님")
        if self.skipped:
            if self.choices or self.text is not None:
                raise ValueError("건너뛴 답에는 선택·입력이 없어야 함")
        elif not self.choices and self.text is None:
            raise ValueError("선택이나 직접 입력이 하나 이상 있어야 함")
        return self


def _check_answer_list(answers: list[ClarifyAnswer]) -> list[ClarifyAnswer]:
    if not _no_duplicates([a.question_id for a in answers]):
        raise ValueError("같은 질문에 두 번 답함")
    return answers


# 답 목록: 0~2개, 같은 질문 두 번 금지 (clarify · recommend 가 같이 씀)
AnswerList = Annotated[
    list[ClarifyAnswer],
    Field(max_length=MAX_QUESTIONS),
    AfterValidator(_check_answer_list),
]


class Preferences(BaseModel):
    """취향 설문에서 고른 값 (3묶음, L5 11/26 → L6 설문 v3 → L8 취향 버튼 30개)

    - 칸 이름은 API 약속이라 그대로, 값만 버튼 ID (L8 1단계 C-1)
    - genres: 장르 버튼 ID(GB01~GB07) 0~3개, 순서 = 순위 (0번째가 1순위, 받은 순서 그대로 둔다)
    - moods: 스토리 버튼 ID(SB01~SB11) 0~3개 / topics: 소재 버튼 ID(MB01~MB12) 0~3개 (칸을 안 보내면 빈 목록)
    - 장르 0개도 된다. "셋 합 1개 이상"은 RecommendRequest 가 문장과 함께 본다
    - 모르는 묶음 이름(옛 regions · forms · story_types 포함)은 422 (extra="forbid")
    - 값은 preferences.py 목록 안에서만 (옛 14장르 이름 · 분위기 · 주제 ID · 화면 글자도 422), 중복 금지
    - 오류 메시지(msg)에는 사용자가 보낸 값을 넣지 않는다 (input 칸은 FastAPI 기본 그대로, 결정기록 L8 ③)
    """
    model_config = ConfigDict(extra="forbid")

    genres: list[str] = Field(default_factory=list, description="장르 버튼 ID (0~3개, 순서 = 순위, 예: GB01)")
    moods: list[str] = Field(default_factory=list, description="스토리 버튼 ID (0~3개, 예: SB01)")
    topics: list[str] = Field(default_factory=list, description="소재 버튼 ID (0~3개, 예: MB01)")

    @model_validator(mode="after")
    def _check_values(self) -> "Preferences":
        for key, group in PREFERENCE_GROUPS.items():
            values: list[str] = getattr(self, key)
            if not _no_duplicates(values):
                raise ValueError("같은 항목을 두 번 고름")
            if any(v not in group.options for v in values):
                raise ValueError("목록에 없는 항목")
            if len(values) > group.max_count:
                raise ValueError(f"{group.title}는 {group.max_count}개까지 고를 수 있어요")
        return self

    def count(self) -> int:
        """고른 개수 (셋 합)"""
        return len(self.genres) + len(self.moods) + len(self.topics)


class ClarifyRequest(BaseModel):
    """POST /api/preferences/clarify 요청 본문"""
    query: QueryText = Field(..., description="처음 검색 문장 (앞뒤 공백을 뺀 1~500자)")
    answers: AnswerList = Field(default_factory=list, description="지금까지의 답 (0~2개)")


class ClarifyQuestion(BaseModel):
    """다음에 물을 질문"""
    id: str
    text: str
    options: list[str]
    multiple: bool = Field(True, description="여러 개 고를 수 있는지 (지금은 모두 true)")


class ClarifyResponse(BaseModel):
    """POST /api/preferences/clarify 응답"""
    needs_clarification: bool = Field(..., description="질문을 더 할지")
    asked: int = Field(..., description="지금까지 받은 답 수")
    max_questions: int = Field(MAX_QUESTIONS, description="최대 질문 수 (2)")
    question: ClarifyQuestion | None = Field(None, description="다음 질문 (needs_clarification=false 면 null)")


class RecommendRequest(BaseModel):
    """POST /api/recommend 요청 본문

    L6 4단계(작업지시서 0-2): 문장만 / 취향만 / 문장 + 취향 모두 된다.
      - query: 선택. 보냈으면 앞뒤 공백을 뺀 1~500자 (공백만 · 빈 글자 · 501자는 지금처럼 422)
      - 문장(query)과 취향(preferences 셋 합 1개 이상) 중 하나 이상 있어야 한다. 둘 다 없으면 422
        이 오류의 위치(loc)는 지금처럼 ["body", "query"] (FastAPI 기본 422 모양 그대로)

    ⚠️ 칸 순서: preferences 를 query 보다 **먼저** 둔다. 파이썬 검사기는 위에서부터 칸을 검사해서,
       query 검사 때 preferences 를 볼 수 있어야 하기 때문 (요청 JSON 의 칸 순서와는 상관없음)
    ⚠️ validate_default=True: 칸을 안 보내서 기본값(None)이 들어가도 검사를 돌린다 (query 칸을 생략한 요청을 잡으려고).
       다른 칸의 기본값(None · 5 · [])도 검사되지만 모두 규칙에 맞는 값이라 결과는 같다
    """
    model_config = ConfigDict(validate_default=True)

    # ---- L3에서 추가한 선택 칸 (안 보내면 지금과 완전히 같다) ----
    preferences: Preferences | None = Field(None, description="취향 설문에서 고른 값 (선택)")
    query: QueryText | None = Field(
        None, description="읽고 싶은 책에 대한 설명 (선택, 보내면 앞뒤 공백을 뺀 1~500자. 취향이 없으면 필수)"
    )
    genre: str | None = Field(None, description="장르 (선택)")
    lib_codes: list[str] | None = Field(None, description="도서관 코드 목록 (선택)")
    top_k: int = Field(5, ge=1, le=50, description="추천 받을 책 수 (기본 5)")
    answers: AnswerList = Field(
        default_factory=list, description="추가 질문의 답 (선택, 0~2개, clarify 와 같은 규칙)"
    )

    @field_validator("query")
    @classmethod
    def _check_query_or_preferences(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is not None:
            return value
        if "preferences" not in info.data:
            return value  # 설문 값 자체가 틀림 → 그 오류만 보여 준다
        preferences: Preferences | None = info.data["preferences"]
        if preferences is None or preferences.count() == 0:
            raise ValueError("검색 문장이나 취향을 하나 이상 보내 주세요")
        return value


class RecommendedBook(BaseModel):
    isbn13: str
    title: str
    score: float
    reason: str
    holdings: list[Holding]
    # L9 3단계: 카드에 보일 해시태그 (최대 3개, 예 ["#본격 추리", "#성장"]). 태그 없는 책은 빈 목록
    # 기존 칸 뒤에 "추가만" — 기존 칸 · 이름 · 순서는 그대로 (결정기록 L9 ②)
    hashtags: list[str] = Field(default_factory=list)
    # L9.1: 표지 주소 (서버가 app/covers.py 에서 https · 허용 호스트로 정리한 값). 못 쓰면 null → 화면은 기본 표지
    # 기존 칸 뒤에 "추가만" (결정기록 L9.1 ②)
    cover_url: str | None = None
    # L9.3: 상세 화면용 이유 1~2문장 (결정기록 L9.3 ①). 기존 칸 뒤에 "추가만"
    #   실데이터 책: reason = 카드 1문장, reason_detail = 상세 문장. 근거가 없으면(R10) 둘 다 "" → 화면이 이유를 숨김
    #   [샘플] 책: null (상세는 지금처럼 reason 을 보여 줌)
    reason_detail: str | None = None


class RecommendResponse(BaseModel):
    books: list[RecommendedBook]
    # L11.1: "같은 취향으로 다른 책 보기"용. 기존 칸(books) 뒤에 "추가만" (결정기록 L11.1 ①)
    #   search_id: 다음 요청에 보낼 무작위 값. 더 보여 줄 책이 없으면 null
    #   rounds_left: 남은 횟수 (처음 3, 더 보여 줄 책이 없으면 0)
    search_id: str | None = None
    rounds_left: int = 0


class RecommendMoreRequest(BaseModel):
    """POST /api/recommend/more 요청 본문 (L11.1): search_id 하나만. 모르는 칸 · 모양이 다른 값은 422"""
    model_config = ConfigDict(extra="forbid")

    search_id: Annotated[str, StringConstraints(pattern=SEARCH_ID_PATTERN)] = Field(
        ..., description="첫 추천 응답의 search_id"
    )


class BookDetail(BaseModel):
    """GET /api/books/{isbn13} 응답: 책 소개 + 소장 목록"""
    isbn13: str
    title: str
    authors: str
    publisher: str
    description: str
    holdings: list[Holding]
    # L9.1: 표지 주소 (추천 응답의 cover_url 과 같은 규칙). 기존 칸 뒤에 "추가만"
    cover_url: str | None = None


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
    # L11.5: 표지 주소 (추천 · 상세의 cover_url 과 같은 규칙 app/covers.py). 기존 칸 뒤에 "추가만"
    cover_url: str | None = Field(None, description="https 표지 주소 (허용 호스트만). 없거나 못 쓰면 null → 화면은 기본 표지")


class BookshelfResponse(BaseModel):
    """GET /api/bookshelf 응답: 최근에 담은 순"""
    books: list[BookshelfBook]


# ---------------------------------------------------------------------------
# 구글 로그인 L2
# ---------------------------------------------------------------------------


class GoogleEnabledResponse(BaseModel):
    """GET /api/auth/google/enabled 응답: 구글 로그인을 쓸 수 있는지만 (설정 값은 알려 주지 않음)"""
    enabled: bool = Field(..., description=".env 에 GOOGLE_… 설정 3개가 모두 있으면 true")


# ---------------------------------------------------------------------------
# L7: 회원정보 수정 (위의 기존 모양은 그대로)
#   회원 번호 칸은 일부러 두지 않는다 → 누구를 바꿀지는 쿠키의 회원으로만 정함 (IDOR 방지)
#   본문에 다른 칸(user_id 등)이 섞여 와도 Pydantic 이 무시한다
# ---------------------------------------------------------------------------


class NicknameChangeRequest(BaseModel):
    """PATCH /api/auth/me 요청 본문: 회원가입(SignupRequest)과 같은 닉네임 규칙"""
    # 같은 상수(NICKNAME_MIN/MAX)로 앞뒤 공백을 지운 뒤 2~20자
    nickname: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=NICKNAME_MIN, max_length=NICKNAME_MAX)
    ] = Field(..., description="새 닉네임: 앞뒤 공백을 뺀 2~20자")

    @field_validator("nickname")
    @classmethod
    def _check_nickname(cls, value: str) -> str:
        # 회원가입과 같은 금지 문자 목록 (줄바꿈 · 보이지 않는 문자 · 글자 방향 바꾸기 등)
        if any(unicodedata.category(ch) in NICKNAME_FORBIDDEN_CATEGORIES for ch in value):
            raise ValueError("닉네임에 쓸 수 없는 문자")
        return value


class PasswordChangeRequest(BaseModel):
    """POST /api/auth/password 요청 본문

    - current_password: 지금 비밀번호. 규칙(길이)은 검사하지 않는다 → 틀린 값은 422가 아니라 "현재 비밀번호가 틀렸어요"(400)
      (LoginRequest 와 같은 이유: 규칙 오류로 단서를 주지 않음)
    - new_password: 회원가입과 같은 8~64자. 앞뒤 공백도 지우지 않고 그대로 해시
    """
    current_password: str
    new_password: str = Field(
        ..., min_length=PASSWORD_MIN, max_length=PASSWORD_MAX, description="새 비밀번호 8~64자"
    )


class WithdrawRequest(BaseModel):
    """POST /api/auth/withdraw 요청 본문 (L7 3단계, 결정기록 L7 ③)

    두 칸 모두 선택이고, 어느 칸을 검사할지는 서버가 회원 종류를 보고 정한다 (화면 말을 믿지 않음).
    - 아이디 회원: password = 지금 비밀번호 (없거나 틀리면 400, 로그인 잠금 횟수에 포함)
    - 구글 회원: confirm_text = "탈퇴" (비밀번호가 없어서 확인 글자로)
    """
    password: str | None = Field(None, description="아이디 회원: 지금 비밀번호")
    confirm_text: str | None = Field(None, description='구글 회원: "탈퇴" 두 글자')


# ---------------------------------------------------------------------------
# 대출 가능 여부 (L10 3단계, 결정기록 L10 ①). 기존 응답 모양은 바꾸지 않고 새로 추가만
# ---------------------------------------------------------------------------


class AvailabilityItem(BaseModel):
    """책 한 권의 대출 상태"""
    isbn13: str
    status: Literal["available", "unavailable", "check_holding", "unknown"] = Field(
        ..., description="대출 가능 / 대출 불가 / 소장 확인 필요 / 상태 확인 불가 (모두 정보나루 조회 기준, 전날 상태)"
    )
    checked_at: datetime | None = Field(None, description="정보나루에서 받은 시각 (UTC). unknown 이면 null")
    stale: bool = Field(False, description="이번에 새로 못 받고 이전 성공 값을 보여 주는 중이면 true")


class AvailabilityResponse(BaseModel):
    """GET /api/availability 응답 (요청한 순서 그대로, 중복은 하나로)"""
    items: list[AvailabilityItem]


# ---------------------------------------------------------------------------
# 추천 반응 (L11.2 2단계, 결정기록 L11.2 ②). 새 API 라 기존 응답 모양은 그대로
# ---------------------------------------------------------------------------

Reaction = Literal["negative", "neutral", "positive"]  # models.FEEDBACK_REACTIONS 와 같은 3가지


class FeedbackPutRequest(BaseModel):
    """PUT /api/feedback/{isbn13} 요청 본문

    - 모르는 칸(예: user_id)은 422 (extra="forbid") → 회원 번호는 쿠키로만 정함
    - displayed_rank 는 정수만 (strict: "3" · 3.0 · true 는 422). 결과에서 연 상세가 아니면 보내지 않거나 null
    """
    model_config = ConfigDict(extra="forbid")

    reaction: Reaction = Field(..., description="negative(별로예요) / neutral(보통이에요) / positive(좋아요)")
    displayed_rank: Annotated[int, Field(strict=True, ge=1, le=5)] | None = Field(
        None, description="결과 화면에서 몇 번째로 보였는지 (1~5). 결과에서 연 상세가 아니면 null"
    )


class FeedbackResponse(BaseModel):
    """GET · PUT /api/feedback/{isbn13} 응답: 이 책의 내 반응 (없으면 reaction 이 null)"""
    isbn13: str
    reaction: Reaction | None
    displayed_rank: int | None


# ---------------------------------------------------------------------------
# 저장한 취향 (L11.4 2단계, 결정기록 L11.4 ②). 새 API 라 기존 모양은 그대로
# ---------------------------------------------------------------------------


class SavedPreferencesPutRequest(Preferences):
    """PUT /api/saved-preferences 요청 본문

    추천 요청의 Preferences 검사를 그대로 물려받는다 (두 곳의 규칙이 어긋나지 않게):
      지금 있는 버튼 ID 만 · 묶음마다 0~3개 · 중복 없음 · 모르는 칸(user_id · query 등)은 422
    여기서 더하는 검사는 하나: 셋을 합쳐 1개 이상 (0개는 저장할 것이 없음)
    """

    @model_validator(mode="after")
    def _check_not_empty(self) -> "SavedPreferencesPutRequest":
        if self.count() == 0:
            raise ValueError("1개 이상 골라야 저장할 수 있어요")
        return self


class SavedPreferencesValue(BaseModel):
    """저장한 취향 값 (응답용. 서버가 이미 거른 값이라 다시 검사하지 않는다)"""
    genres: list[str] = Field(..., description="장르 버튼 ID (순서 = 순위)")
    moods: list[str] = Field(..., description="스토리 버튼 ID")
    topics: list[str] = Field(..., description="소재 버튼 ID")


class SavedPreferencesResponse(BaseModel):
    """GET · PUT /api/saved-preferences 응답"""
    preferences: SavedPreferencesValue | None = Field(..., description="저장한 취향. 저장한 것이 없으면 null")
    updated_at: datetime | None = Field(..., description="마지막으로 저장한 시각 (UTC, …Z). 없으면 null")
    removed_count: int = Field(..., description="지금은 없는 버튼이라 빼고 돌려준 개수 (보통 0)")
