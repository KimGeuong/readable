"""요청 출처 검사 (로그인 L1, 작업지시서 3-6)

막는 것: 다른 사이트(예: 나쁜 사이트)가 사용자 몰래 우리 API로 "바꾸는" 요청을 보내는 것 (CSRF).
  브라우저는 우리 사이트의 쿠키를 그 요청에도 붙일 수 있어서, 로그인한 사용자인 척 로그아웃시키거나
  책장을 바꿀 수 있다. (SameSite=Lax 쿠키가 1차로 막고, 이 검사가 2차로 막는다)

방법: 브라우저는 POST·DELETE 같은 요청에 "어느 사이트에서 보냈는지"를 Origin 헤더로 붙인다.
  로그인·책장·추천 반응(L11.2)·저장한 취향(L11.4) API에 온 바꾸는 요청의 Origin 이 허용 목록(.env 의 CORS_ALLOW_ORIGINS)에 없으면 403.
  - Origin 이 아예 없는 요청(pytest, curl, 서버끼리 호출)은 통과 → 브라우저가 아니므로 남의 쿠키를 가지고 있지 않음
  - 개발 중 Vite 프록시는 브라우저의 Origin(http://localhost:5173)을 그대로 넘기므로 통과
  - Swagger(http://127.0.0.1:8000/docs)에서 로그인·책장 POST를 누르면 403이 나는 것이 정상
  - 기존 API(/api/recommend 등)와 GET 요청은 검사하지 않는다
"""
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

FORBIDDEN_DETAIL = "허용되지 않은 요청이에요"

# 검사할 요청 방식: 서버의 데이터를 바꾸는 것들 (GET·HEAD·OPTIONS 는 읽기만 하므로 검사하지 않음)
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def is_protected_path(path: str) -> bool:
    """출처 검사를 할 주소인지: /api/auth/... 와 /api/bookshelf, /api/bookshelf/...
    + L11.2 추천 반응 /api/feedback, /api/feedback/... (반응을 바꾸는 PUT · DELETE)
    + L11.4 저장한 취향 /api/saved-preferences, /api/saved-preferences/... (저장 PUT · 지우기 DELETE)"""
    return (
        path.startswith("/api/auth/")
        or path == "/api/bookshelf"
        or path.startswith("/api/bookshelf/")
        or path == "/api/feedback"
        or path.startswith("/api/feedback/")
        or path == "/api/saved-preferences"
        or path.startswith("/api/saved-preferences/")
    )


class OriginCheckMiddleware:
    """모든 요청이 라우터에 닿기 전에 지나가는 검문소 (미들웨어)"""

    def __init__(self, app: ASGIApp, allowed_origins: list[str]):
        self.app = app
        self.allowed_origins = set(allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] in UNSAFE_METHODS
            and is_protected_path(scope["path"])
        ):
            origin = _header(scope, b"origin")
            if origin is not None and origin not in self.allowed_origins:
                # 어떤 주소가 허용되는지는 알려 주지 않는다
                response = JSONResponse(status_code=403, content={"detail": FORBIDDEN_DETAIL})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _header(scope: Scope, name: bytes) -> str | None:
    """요청 헤더 하나 꺼내기 (없으면 None)"""
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return None
