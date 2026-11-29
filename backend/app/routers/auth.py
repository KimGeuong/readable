"""회원가입 · 로그인 API (로그인 L1)

⚠️ 비밀번호와 세션 값은 print / 로그 / 응답 본문에 절대 넣지 않는다.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_crud, security
from app.config import get_cookie_secure
from app.db import get_db
from app.models import User, UserSession
from app.schemas import (
    LOGIN_ID_MAX,
    PASSWORD_MAX,
    ErrorResponse,
    LoginRequest,
    MeResponse,
    NicknameChangeRequest,
    PasswordChangeRequest,
    SignupRequest,
    UserOut,
    WithdrawRequest,
)
from app.security import hash_password

# ---------- 응답 문장 (화면과 테스트가 같은 문장을 쓰도록 한곳에) ----------
INVALID_INPUT_DETAIL = "입력한 내용을 확인해 주세요"
DUPLICATE_LOGIN_ID_DETAIL = "이미 사용 중인 아이디예요"
# 로그인 실패는 이유(아이디 없음 / 비밀번호 틀림 / 구글 전용 계정)와 상관없이 이 문장 하나
LOGIN_FAILED_DETAIL = "아이디 또는 비밀번호가 틀렸어요"
LOCKED_DETAIL = "로그인 시도가 너무 많아요. 10분 뒤에 다시 시도해 주세요."

# ---------- 세션 쿠키 (작업지시서 3-3) ----------
SESSION_COOKIE_NAME = "readable_session"


class HideInputValidationRoute(APIRoute):
    """이 라우터의 422 응답에서 "보낸 값"을 빼는 장치

    FastAPI 기본 422 응답은 {"detail": [{"input": 보낸 값, ...}]} 처럼 보낸 값을 그대로 돌려준다.
    회원가입·로그인에서는 그 안에 비밀번호가 들어가므로, 이 라우터에서만
    {"detail": "입력한 내용을 확인해 주세요"} 로 바꾼다.
    (앱 전체 설정을 바꾸지 않는 이유: 기존 API(/api/recommend 등)의 422 모양은 AI팀·프론트와의 약속이라 그대로 둔다)
    """

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await original_handler(request)
            except RequestValidationError:
                # 어떤 칸이 왜 틀렸는지도 알려 주지 않는다 (비밀번호 길이 등 단서를 주지 않기 위해)
                return JSONResponse(status_code=422, content={"detail": INVALID_INPUT_DETAIL})

        return handler


router = APIRouter(prefix="/api/auth", route_class=HideInputValidationRoute)

# /docs 설명서에 "422는 이런 모양"이라고 표시 (FastAPI 기본 422 설명을 대신함)
_INVALID_INPUT_RESPONSE = {
    "model": ErrorResponse,
    "description": "입력 규칙 위반 (보낸 값은 응답에 담지 않음)",
    "content": {"application/json": {"example": {"detail": INVALID_INPUT_DETAIL}}},
}


def set_session_cookie(response: Response, token: str, remember: bool) -> None:
    """응답에 세션 쿠키를 붙인다

    - HttpOnly: 화면의 JavaScript(document.cookie)가 쿠키를 읽지 못함 → 화면 코드가 뚫려도 세션 값을 훔치기 어려움
    - SameSite=Lax: 다른 사이트에서 몰래 보내는 POST 요청에는 쿠키가 붙지 않음
    - Secure: 켜면 HTTPS 연결에서만 쿠키를 보냄 (.env 의 COOKIE_SECURE)
    - remember=False: 만료를 정하지 않음 → 브라우저를 닫으면 사라지는 쿠키
    """
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=auth_crud.SESSION_DAYS_REMEMBER * 24 * 60 * 60 if remember else None,  # 초 단위
        path="/",
        secure=get_cookie_secure(),  # .env 의 COOKIE_SECURE (내 PC http: false, 배포 https: true)
        httponly=True,
        samesite="lax",
    )


@router.post(
    "/signup",
    status_code=201,
    response_model=UserOut,
    responses={
        409: {
            "model": ErrorResponse,
            "description": "이미 있는 아이디",
            "content": {"application/json": {"example": {"detail": DUPLICATE_LOGIN_ID_DETAIL}}},
        },
        422: _INVALID_INPUT_RESPONSE,
    },
)
def signup(req: SignupRequest, response: Response, db: Session = Depends(get_db)):
    """회원가입. 성공하면 바로 로그인 상태가 된다 (로그인 상태 유지는 안 함)"""
    # 먼저 아이디가 있는지 본다 (있으면 해시 계산을 하지 않고 바로 409)
    if auth_crud.get_user_by_login_id(db, req.login_id) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE_LOGIN_ID_DETAIL)

    try:
        user = auth_crud.create_user(db, req.login_id, hash_password(req.password), req.nickname)
    except IntegrityError:
        # 같은 아이디로 거의 동시에 가입한 경우: 위 검사는 통과했지만 DB의 "중복 금지"가 막음
        db.rollback()
        raise HTTPException(status_code=409, detail=DUPLICATE_LOGIN_ID_DETAIL)

    token = auth_crud.create_session(db, user, remember=False)
    db.commit()
    set_session_cookie(response, token, remember=False)
    return UserOut(login_id=user.login_id, nickname=user.nickname)


def clear_session_cookie(response: Response) -> None:
    """브라우저에게 세션 쿠키를 지우라고 알린다 (만든 때와 같은 이름·경로·옵션으로)"""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=get_cookie_secure(),
        httponly=True,
        samesite="lax",
    )


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """지금 요청을 보낸 사람 (쿠키가 없거나 만료됐으면 None = 로그인 안 함)"""
    return auth_crud.get_user_by_session_token(db, request.cookies.get(SESSION_COOKIE_NAME))


def _login_failed() -> HTTPException:
    return HTTPException(status_code=401, detail=LOGIN_FAILED_DETAIL)


@router.post(
    "/login",
    response_model=UserOut,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "아이디가 없거나 비밀번호가 틀림 (어느 쪽인지 알려 주지 않음)",
            "content": {"application/json": {"example": {"detail": LOGIN_FAILED_DETAIL}}},
        },
        429: {
            "model": ErrorResponse,
            "description": "연속 5번 실패해서 10분 잠김",
            "content": {"application/json": {"example": {"detail": LOCKED_DETAIL}}},
        },
        422: _INVALID_INPUT_RESPONSE,
    },
)
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """로그인. 성공하면 새 세션 쿠키 (remember=true면 14일 유지)"""
    # 1) 규칙보다 긴 값은 있을 수 없는 계정 → 해시 계산 없이 바로 실패 (아주 긴 값으로 서버를 느리게 만드는 것 방지)
    if len(req.login_id) > LOGIN_ID_MAX or len(req.password) > PASSWORD_MAX:
        raise _login_failed()

    user = auth_crud.get_user_by_login_id(db, req.login_id)

    # 2) 아이디가 없거나 구글 전용 계정(비밀번호 없음): 가짜 해시로 검사 시간을 맞춘 뒤 같은 실패
    if user is None or user.password_hash is None:
        security.verify_dummy(req.password)
        raise _login_failed()

    # 3) 잠겨 있으면 비밀번호를 검사하지 않고 429 (잠긴 동안의 시도는 횟수도 세지 않음)
    if auth_crud.locked_until(user) is not None:
        raise HTTPException(status_code=429, detail=LOCKED_DETAIL)

    # 4) 비밀번호가 틀리면 횟수 +1 (5번째면 10분 잠금)을 저장하고 같은 실패
    if not security.verify_password(user.password_hash, req.password):
        auth_crud.record_failed_login(user)
        db.commit()
        raise _login_failed()

    # 5) 성공
    auth_crud.record_successful_login(user)
    if security.needs_rehash(user.password_hash):
        # 해시 설정이 예전 것이면 지금 설정으로 다시 해시 (비밀번호 원문은 지금만 알 수 있음)
        user.password_hash = hash_password(req.password)
    # 예전 쿠키를 들고 왔으면 그 세션은 지우고, 항상 새 세션을 만든다 (예전 쿠키 값을 다시 쓰지 않음)
    auth_crud.delete_session(db, request.cookies.get(SESSION_COOKIE_NAME))
    auth_crud.delete_expired_sessions(db)
    token = auth_crud.create_session(db, user, remember=req.remember)
    db.commit()
    set_session_cookie(response, token, remember=req.remember)
    return UserOut(login_id=user.login_id, nickname=user.nickname)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_db)):
    """로그아웃: DB의 세션 줄을 지우고 쿠키도 지운다. 로그인 안 했어도 204"""
    auth_crud.delete_session(db, request.cookies.get(SESSION_COOKIE_NAME))
    db.commit()
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response


@router.get("/me", response_model=MeResponse)
def me(user: User | None = Depends(get_current_user)):
    """지금 로그인한 사람. 로그인 안 했으면 {"user": null} (오류가 아님)"""
    if user is None:
        return MeResponse(user=None)
    return MeResponse(user=UserOut(login_id=user.login_id, nickname=user.nickname))


# ===========================================================================
# L7: 회원정보 수정 (위의 기존 API는 그대로)
#   - 요청 출처 검사(403)는 origin_check.py 가 /api/auth/... 의 PATCH·POST 를 이미 검사한다
#   - 회원 번호는 받지 않는다. 누구인지는 쿠키의 세션으로만 정한다 (IDOR 방지)
#   ⚠️ 비밀번호 · 세션 값은 로그 · 응답에 넣지 않는다
# ===========================================================================

# bookshelf.py 의 LOGIN_REQUIRED_DETAIL 과 같은 문장 (bookshelf.py 가 이 파일을 불러오므로 여기에 따로 둠)
LOGIN_REQUIRED_DETAIL = "로그인이 필요해요"
WRONG_CURRENT_PASSWORD_DETAIL = "현재 비밀번호가 틀렸어요"
SAME_PASSWORD_DETAIL = "지금 비밀번호와 다른 비밀번호를 입력해 주세요"
NO_PASSWORD_ACCOUNT_DETAIL = "비밀번호를 바꿀 수 없는 계정이에요"
PASSWORD_LOCKED_DETAIL = "비밀번호를 여러 번 틀렸어요. 10분 뒤에 다시 시도해 주세요."


def _error_doc(description: str, detail: str) -> dict:
    """/docs 설명서용 오류 응답 설명"""
    return {"model": ErrorResponse, "description": description, "content": {"application/json": {"example": {"detail": detail}}}}


_LOGIN_REQUIRED_DOC = _error_doc("로그인하지 않음", LOGIN_REQUIRED_DETAIL)


def require_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    """로그인한 요청만 통과시키고 그 세션 줄을 돌려준다 (아니면 401)

    의존성(Depends)으로 두면 본문 검사(422)보다 먼저 실행된다 → 로그인 안 한 사람에게는 항상 401.
    """
    session = auth_crud.get_valid_session(db, request.cookies.get(SESSION_COOKIE_NAME))
    if session is None:
        raise HTTPException(status_code=401, detail=LOGIN_REQUIRED_DETAIL)
    return session


def check_current_password(db: Session, user: User, password: str) -> None:
    """현재 비밀번호 다시 확인 (비밀번호 변경 · 탈퇴 공용). 맞으면 그냥 돌아오고, 아니면 HTTPException

    로그인과 같은 잠금 칸을 쓴다 (결정기록 L7 ②):
      1) 잠겨 있으면 검사하지 않고 429
      2) 틀리면 횟수 +1 (5번째면 10분 잠금) 을 저장하고 400
      3) 맞으면 횟수 · 잠금 기록을 지움
    401 이 아니라 400 인 이유: 화면은 401을 받으면 "로그아웃됐다"고 처리함 (결정기록 L7 ④)
    """
    if auth_crud.locked_until(user) is not None:
        raise HTTPException(status_code=429, detail=PASSWORD_LOCKED_DETAIL)
    # 64자보다 긴 값은 맞을 수 없음 → 해시 계산 없이 "틀림" (아주 긴 값으로 서버를 느리게 만드는 것 방지)
    if len(password) > PASSWORD_MAX or not security.verify_password(user.password_hash, password):
        auth_crud.record_failed_login(user)
        db.commit()
        raise HTTPException(status_code=400, detail=WRONG_CURRENT_PASSWORD_DETAIL)
    auth_crud.record_successful_login(user)


@router.patch(
    "/me",
    response_model=UserOut,
    responses={401: _LOGIN_REQUIRED_DOC, 422: _INVALID_INPUT_RESPONSE},
)
def change_nickname(
    req: NicknameChangeRequest,
    session: UserSession = Depends(require_session),
    db: Session = Depends(get_db),
):
    """닉네임 변경 (아이디 회원 · 구글 회원 모두). 규칙은 회원가입과 같다. 성공하면 바뀐 내 정보"""
    user = db.get(User, session.user_id)
    user.nickname = req.nickname
    db.commit()
    return UserOut(login_id=user.login_id, nickname=user.nickname)


@router.post(
    "/password",
    status_code=204,
    responses={
        400: _error_doc("현재 비밀번호가 틀림 · 지금과 같은 비밀번호 · 비밀번호가 없는 구글 회원", WRONG_CURRENT_PASSWORD_DETAIL),
        401: _LOGIN_REQUIRED_DOC,
        422: _INVALID_INPUT_RESPONSE,
        429: _error_doc("현재 비밀번호를 연속 5번 틀려서 10분 잠김 (로그인과 같은 횟수)", PASSWORD_LOCKED_DETAIL),
    },
)
def change_password(
    req: PasswordChangeRequest,
    session: UserSession = Depends(require_session),
    db: Session = Depends(get_db),
):
    """비밀번호 변경 (아이디 회원만). 성공하면 다른 기기는 모두 로그아웃, 지금 기기는 새 세션으로 로그인 유지"""
    user = db.get(User, session.user_id)

    # 1) 구글 회원(비밀번호 없음)은 바꿀 비밀번호가 없다
    if user.password_hash is None:
        raise HTTPException(status_code=400, detail=NO_PASSWORD_ACCOUNT_DETAIL)

    # 2) 현재 비밀번호 다시 확인 (세션을 훔친 사람은 비밀번호를 모름)
    check_current_password(db, user, req.current_password)

    # 3) 새 비밀번호가 지금과 같으면 거절 (현재 비밀번호가 맞은 뒤라 글자끼리 비교하면 됨)
    if req.new_password == req.current_password:
        db.commit()  # 2)에서 지운 실패 횟수는 저장 (비밀번호는 맞았으므로)
        raise HTTPException(status_code=400, detail=SAME_PASSWORD_DETAIL)

    # 4) 새 해시 저장 + 이 회원의 세션 모두 삭제(다른 기기 로그아웃) + 지금 기기는 새 세션 값
    #    새 세션의 "로그인 상태 유지"는 지금 세션 그대로 (결정기록 L7 ⑤)
    remember = session.remember
    user.password_hash = hash_password(req.new_password)
    auth_crud.delete_user_sessions(db, user.id)
    token = auth_crud.create_session(db, user, remember=remember)
    db.commit()

    response = Response(status_code=204)
    set_session_cookie(response, token, remember=remember)
    return response


# ---------- 회원 탈퇴 (L7 3단계) ----------

WITHDRAW_CONFIRM_TEXT = "탈퇴"
WRONG_CONFIRM_TEXT_DETAIL = "'탈퇴'를 정확히 입력해 주세요"


@router.post(
    "/withdraw",
    status_code=204,
    responses={
        400: _error_doc("아이디 회원: 비밀번호가 없거나 틀림 / 구글 회원: 확인 글자가 '탈퇴'가 아님", WRONG_CURRENT_PASSWORD_DETAIL),
        401: _LOGIN_REQUIRED_DOC,
        422: _INVALID_INPUT_RESPONSE,
        429: _error_doc("아이디 회원이 비밀번호를 연속 5번 틀려서 10분 잠김", PASSWORD_LOCKED_DETAIL),
    },
)
def withdraw(
    req: WithdrawRequest,
    session: UserSession = Depends(require_session),
    db: Session = Depends(get_db),
):
    """회원 탈퇴 (아이디 회원 · 구글 회원 모두). 되돌릴 수 없다

    한 번 더 확인 (결정기록 L7 ③)
      - 아이디 회원: 지금 비밀번호 (세션을 훔친 사람은 모름, 틀리면 잠금 횟수에 포함)
      - 구글 회원: "탈퇴" 두 글자 (앞뒤 공백은 지움). ⚠️ 훔친 세션으로도 입력할 수 있음 → 결정기록 L7 남은 한계
    성공하면 회원 줄을 지우고(세션 · 책장 · 구글 연결은 CASCADE로 함께) 쿠키도 지운다.
    """
    user = db.get(User, session.user_id)

    if user.password_hash is None:
        # 구글 회원: 비밀번호가 없으므로 확인 글자
        if (req.confirm_text or "").strip() != WITHDRAW_CONFIRM_TEXT:
            raise HTTPException(status_code=400, detail=WRONG_CONFIRM_TEXT_DETAIL)
    else:
        # 아이디 회원: 비밀번호 칸이 없으면 빈 글자 = 틀림 ("탈퇴" 글자만으로는 탈퇴할 수 없음)
        check_current_password(db, user, req.password or "")

    auth_crud.delete_user(db, user.id)
    db.commit()

    response = Response(status_code=204)
    clear_session_cookie(response)
    return response
