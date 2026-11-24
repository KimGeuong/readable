"""구글 로그인 API (L2, 작업지시서 3-5)

  GET /api/auth/google/enabled   → {"enabled": true/false}  (화면이 구글 버튼을 보일지 정함)
  GET /api/auth/google/start     → 302 구글 로그인 화면     (설정이 없으면 404)
  GET /api/auth/google/callback  → 302 /?google=ok 또는 /?google=failed (설정이 없으면 404)

- 셋 다 GET 이라 요청 출처 검사(POST·DELETE 만)의 대상이 아니다. 대신 state 가 "로그인 위조"를 막는다.
- 브라우저가 주소창으로 이동하는 요청이라, 문제가 있으면 JSON 오류 대신 화면 주소(/?google=failed)로 돌려보낸다.
- auth.py 와 다른 파일로 둔 이유: auth.py 의 라우터는 입력 오류를 JSON 422 로 답하는 장치(HideInputValidationRoute)를
  쓰는데, 여기서는 302 로 돌려보내야 해서 섞지 않았다.

⚠️ client secret · state · code_verifier · nonce · 구글 code · 토큰은 print / 로그 / 응답 본문에 넣지 않는다.
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_crud, clock, google_oauth
from app.config import GoogleSettings, get_cookie_secure, get_google_settings
from app.db import get_db
from app.models import User
from app.routers.auth import SESSION_COOKIE_NAME, set_session_cookie
from app.schemas import GoogleEnabledResponse

router = APIRouter(prefix="/api/auth/google")

# 화면으로 돌아갈 주소 (실패 이유는 주소에 넣지 않는다. 작업지시서 3-4의 6)
SCREEN_OK_URL = "/?google=ok"
SCREEN_FAILED_URL = "/?google=failed"


def _require_settings() -> GoogleSettings:
    """구글 설정이 없으면(구글 로그인 꺼짐) 404. 없는 주소와 똑같이 답한다"""
    settings = get_google_settings()
    if settings is None:
        raise HTTPException(status_code=404, detail="Not Found")  # FastAPI 의 "없는 주소" 응답과 같은 모양
    return settings


def _redirect(url: str) -> RedirectResponse:
    """302 로 이동. no-store: 브라우저·중간 서버가 이 응답(쿠키 포함)을 저장해 두었다가 다시 쓰지 않게"""
    response = RedirectResponse(url, status_code=302)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/enabled", response_model=GoogleEnabledResponse)
def enabled():
    """구글 로그인을 쓸 수 있는지 (.env 에 GOOGLE_… 셋 다 있으면 true). 로그인 안 해도 부를 수 있음

    client_id 등 설정 값은 알려 주지 않는다. 켜졌는지 여부만.
    """
    return GoogleEnabledResponse(enabled=get_google_settings() is not None)


@router.get(
    "/start",
    response_class=RedirectResponse,
    status_code=302,
    responses={
        302: {"description": "구글 로그인 화면으로 이동 (remember 가 0·1이 아니면 /?google=failed)"},
        404: {"description": "구글 로그인이 꺼져 있음 (.env 에 GOOGLE_… 설정 없음)"},
    },
)
def start(remember: str = "0"):
    """구글 로그인 시작: 무작위 값 3개를 임시 쿠키에 담고 구글 로그인 화면으로 보낸다

    remember: "로그인 상태 유지" 체크 값. "1"이면 14일, "0"이면 하루 (L1 로그인과 같음).
      - 아예 없으면 "0" (체크 안 함과 같음)
      - 0·1이 아닌 값이면 구글로 보내지 않고 /?google=failed (결정기록 11/25 Q5)
    """
    settings = _require_settings()
    if remember not in ("0", "1"):
        return _redirect(SCREEN_FAILED_URL)

    oauth = google_oauth.new_oauth_start(remember=remember == "1")
    response = _redirect(google_oauth.build_authorization_url(settings, oauth))
    # 임시 쿠키 (작업지시서 3-4)
    #   HttpOnly: 화면 JavaScript 가 읽지 못함
    #   SameSite=Lax: 구글 → 우리 callback 이동(다른 사이트에서 온 GET 이동)에는 붙고, 다른 사이트의 몰래 POST 에는 안 붙음
    #   Path=/api/auth/google: start·callback 에만 보냄 (다른 API 요청에는 붙지 않음)
    #   Max-Age=600: 10분 지나면 브라우저가 지움
    response.set_cookie(
        key=google_oauth.OAUTH_COOKIE_NAME,
        value=oauth.to_cookie(),
        max_age=google_oauth.OAUTH_COOKIE_MAX_AGE,
        path=google_oauth.OAUTH_COOKIE_PATH,
        secure=get_cookie_secure(),
        httponly=True,
        samesite="lax",
    )
    return response


def _clear_oauth_cookie(response: Response) -> None:
    """임시 쿠키 지우기 (만든 때와 같은 이름·경로·옵션으로). callback 은 성공·실패 모두 지운다"""
    response.delete_cookie(
        key=google_oauth.OAUTH_COOKIE_NAME,
        path=google_oauth.OAUTH_COOKIE_PATH,
        secure=get_cookie_secure(),
        httponly=True,
        samesite="lax",
    )


def _failed() -> RedirectResponse:
    """실패: 화면으로 /?google=failed (이유는 주소에 넣지 않음) + 임시 쿠키 지우기"""
    response = _redirect(SCREEN_FAILED_URL)
    _clear_oauth_cookie(response)
    return response


def _find_or_create_user(db: Session, identity: google_oauth.GoogleIdentity) -> User:
    """(google, sub)로 회원 찾기, 없으면 새로 만들기 (작업지시서 3-4의 4)

    - 이미 있는 회원이면 닉네임을 다시 덮어쓰지 않는다 (나중에 닉네임 변경 기능이 생겨도 바뀐 값을 지키려고)
    - 거의 동시에 두 번 돌아와 DB의 "중복 금지"에 걸리면, 되돌린 뒤 먼저 만들어진 회원을 쓴다
    """
    provider = auth_crud.GOOGLE_PROVIDER
    user = auth_crud.get_user_by_oauth(db, provider, identity.subject)
    if user is not None:
        return user
    try:
        return auth_crud.create_oauth_user(
            db, provider, identity.subject, google_oauth.clean_google_nickname(identity.name)
        )
    except IntegrityError:
        db.rollback()
        user = auth_crud.get_user_by_oauth(db, provider, identity.subject)
        if user is None:
            raise google_oauth.GoogleOAuthError("회원 만들기 실패") from None
        return user


@router.get(
    "/callback",
    response_class=RedirectResponse,
    status_code=302,
    responses={
        302: {"description": "성공 /?google=ok, 실패 /?google=failed (이유는 알려 주지 않음)"},
        404: {"description": "구글 로그인이 꺼져 있음 (.env 에 GOOGLE_… 설정 없음)"},
    },
)
def callback(
    request: Request,
    db: Session = Depends(get_db),
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """구글에서 돌아오는 주소 (사용자가 직접 열 일은 없음. 구글이 브라우저를 이리로 보냄)

    순서 (작업지시서 3-4)
      1. 취소(error)·임시 쿠키 없음·state 다름 → 실패
      2. code → id_token (구글과 HTTPS 로 직접)
      3. id_token 7가지 검사
      4. 회원 찾기 / 만들기
      5. 우리 세션 쿠키 (L1 로그인과 같음)
      6. 화면으로 302
    어느 단계에서 실패해도 /?google=failed, 임시 쿠키는 항상 지운다.
    """
    settings = _require_settings()
    saved = google_oauth.OAuthStart.from_cookie(request.cookies.get(google_oauth.OAUTH_COOKIE_NAME))

    # 1) 사용자가 구글에서 "취소"했거나(error), 시작한 적이 없거나(쿠키 없음·10분 지남), 우리가 보낸 요청이 아님(state 다름)
    if error is not None or saved is None or not state or not code:
        return _failed()
    # compare_digest 는 영어·숫자 글자끼리만 비교할 수 있어서 바이트로 바꿔 비교 (주소에 한글 등이 와도 오류 없이 "다름")
    if not secrets.compare_digest(state.encode("utf-8"), saved.state.encode("utf-8")):
        return _failed()
    if len(code) > google_oauth.CODE_MAX_LENGTH:
        return _failed()

    try:
        # 2) 3) 구글에서 id_token 을 받아 검사. 받은 토큰은 이 함수가 끝나면 버려진다 (어디에도 저장하지 않음)
        id_token = google_oauth.exchange_code(settings, code, saved.code_verifier)
        claims = google_oauth.parse_id_token(id_token)
        identity = google_oauth.verify_id_token_claims(
            claims, settings.client_id, saved.nonce, now=clock.utc_now().timestamp()
        )
        # 4) 회원 찾기 / 만들기 (구글 회원은 비밀번호가 없어서 잠금 개념을 적용하지 않음)
        user = _find_or_create_user(db, identity)
        # 5) 세션: L1 login 과 같은 순서 — 예전 쿠키의 세션은 지우고, 만료된 세션 정리, 항상 새 세션
        auth_crud.delete_session(db, request.cookies.get(SESSION_COOKIE_NAME))
        auth_crud.delete_expired_sessions(db)
        token = auth_crud.create_session(db, user, remember=saved.remember)
        db.commit()
    except Exception:
        # 검사 실패(GoogleOAuthError)뿐 아니라 DB 오류 등 예상 못 한 문제도 같은 실패 화면으로 보낸다
        #   - 브라우저가 이동해 온 요청이라 500 오류 화면 대신 "다시 시도해 주세요"를 보여 주려고
        #   - 그래야 임시 쿠키도 항상 지울 수 있음
        #   ⚠️ 오류 내용(구글 응답·토큰이 들어 있을 수 있음)은 로그·화면에 내지 않는다
        db.rollback()
        return _failed()

    # 6) 성공
    response = _redirect(SCREEN_OK_URL)
    set_session_cookie(response, token, remember=saved.remember)
    _clear_oauth_cookie(response)
    return response
