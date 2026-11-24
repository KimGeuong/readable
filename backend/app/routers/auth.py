"""회원가입 · 로그인 API (로그인 L1)

⚠️ 비밀번호와 세션 값은 print / 로그 / 응답 본문에 절대 넣지 않는다.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_crud
from app.db import get_db
from app.schemas import ErrorResponse, SignupRequest, UserOut
from app.security import hash_password

# ---------- 응답 문장 (화면과 테스트가 같은 문장을 쓰도록 한곳에) ----------
INVALID_INPUT_DETAIL = "입력한 내용을 확인해 주세요"
DUPLICATE_LOGIN_ID_DETAIL = "이미 사용 중인 아이디예요"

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
    - remember=False: 만료를 정하지 않음 → 브라우저를 닫으면 사라지는 쿠키
    """
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=auth_crud.SESSION_DAYS_REMEMBER * 24 * 60 * 60 if remember else None,  # 초 단위
        path="/",
        secure=False,  # 6단계에서 .env 의 COOKIE_SECURE 로 바꿈 (배포 HTTPS에서는 true)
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
