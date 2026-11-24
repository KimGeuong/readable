"""구글 로그인 API (L2, 작업지시서 3-5)

  GET /api/auth/google/enabled   → {"enabled": true/false}  (화면이 구글 버튼을 보일지 정함)
  GET /api/auth/google/start     → 302 구글 로그인 화면     (설정이 없으면 404)
  GET /api/auth/google/callback  → (4단계)

- 셋 다 GET 이라 요청 출처 검사(POST·DELETE 만)의 대상이 아니다. 대신 state 가 "로그인 위조"를 막는다.
- 브라우저가 주소창으로 이동하는 요청이라, 문제가 있으면 JSON 오류 대신 화면 주소(/?google=failed)로 돌려보낸다.
- auth.py 와 다른 파일로 둔 이유: auth.py 의 라우터는 입력 오류를 JSON 422 로 답하는 장치(HideInputValidationRoute)를
  쓰는데, 여기서는 302 로 돌려보내야 해서 섞지 않았다.

⚠️ client secret · state · code_verifier · nonce · 구글 code · 토큰은 print / 로그 / 응답 본문에 넣지 않는다.
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse

from app import google_oauth
from app.config import GoogleSettings, get_cookie_secure, get_google_settings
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
