"""구글 로그인(L2) 계산 모음: 화면·DB와 상관없는 부분만 (작업지시서 3-4)

흐름 (OAuth 2.0 + OpenID Connect, "인가 코드 + PKCE" 방식)
  1) 시작: 무작위 값 3개를 만든다
       state         → 구글에서 돌아온 요청이 "우리가 보낸 그 요청"인지 확인 (남의 구글 계정으로 로그인시키기 방지)
       code_verifier → PKCE의 비밀 값. 해시(code_challenge)만 먼저 구글에 보내고, 원래 값은 나중에 토큰 교환 때 보냄
                       → 중간에서 code를 가로채도 원래 값을 모르면 토큰으로 바꿀 수 없음
       nonce         → 구글이 돌려주는 id_token 안에 그대로 들어옴. "이번 로그인에서 받은 토큰"인지 확인
     세 값은 임시 쿠키(readable_oauth)에 넣어 두고, 사용자를 구글 로그인 화면으로 보낸다.
  2) 돌아오기: (4단계) state 비교 → code를 토큰으로 교환 → id_token 검사

⚠️ 여기서 만드는 값(state·verifier·nonce)과 구글이 주는 code·토큰은 print / 로그에 남기지 않는다.
새 패키지 없이 파이썬 기본 모듈(secrets, hashlib, base64, urllib)만 쓴다.
"""
import base64
import hashlib
import re
import secrets
from dataclasses import dataclass, field
from urllib.parse import urlencode

from app.config import GoogleSettings

# ---------- 구글 주소 (구글 공식 문서의 값) ----------
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"  # 사용자가 계정을 고르는 화면
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # code → 토큰 교환 (4단계)

# 구글에 요청하는 정보: 고유 번호(sub)와 이름뿐. email 은 넣지 않는다 (작업지시서 0장)
GOOGLE_SCOPE = "openid profile"

# ---------- 임시 쿠키 (작업지시서 3-4) ----------
OAUTH_COOKIE_NAME = "readable_oauth"
OAUTH_COOKIE_PATH = "/api/auth/google"  # 이 주소 아래(start·callback)에서만 브라우저가 쿠키를 보냄
OAUTH_COOKIE_MAX_AGE = 10 * 60  # 10분 (구글에서 계정을 고르는 데 충분한 시간. 지나면 브라우저가 지움)

# PKCE 규격(RFC 7636): code_verifier 는 43~128자, 글자는 A-Z a-z 0-9 - . _ ~ 만
_VERIFIER_PATTERN = re.compile(r"[A-Za-z0-9\-._~]{43,128}")


def new_random_value() -> str:
    """맞힐 수 없는 무작위 값 (32바이트 → 43글자, A-Z a-z 0-9 - _ 만 씀)

    state · code_verifier · nonce 모두 이 함수로 만든다.
    43글자라서 PKCE 규격의 code_verifier 길이(43~128자)도 만족한다.
    """
    return secrets.token_urlsafe(32)


def is_valid_code_verifier(value: str) -> bool:
    """PKCE 규격에 맞는 code_verifier 인지 (길이 43~128, 허용 글자만)"""
    return _VERIFIER_PATTERN.fullmatch(value) is not None


def code_challenge_s256(code_verifier: str) -> str:
    """code_challenge = BASE64URL( SHA-256(code_verifier) ), 끝의 '=' 는 뺌 (RFC 7636 4.2 "S256")

    구글은 이 값만 먼저 받아 두었다가, 토큰 교환 때 받은 code_verifier 로 같은 계산을 해서 맞는지 본다.
    """
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@dataclass(frozen=True)
class OAuthStart:
    """시작할 때 만든 값들 = 임시 쿠키에 담는 값 (repr=False: 실수로 출력해도 값이 보이지 않게)"""
    state: str = field(repr=False)
    code_verifier: str = field(repr=False)
    nonce: str = field(repr=False)
    remember: bool = False

    def to_cookie(self) -> str:
        """쿠키 값으로 묶기: "state.verifier.nonce.0|1"

        '.' 으로 나누는 이유: 세 값은 A-Z a-z 0-9 - _ 만 쓰므로 '.' 이 절대 들어가지 않는다 (나눌 때 헷갈리지 않음).
        """
        return ".".join([self.state, self.code_verifier, self.nonce, "1" if self.remember else "0"])

    @classmethod
    def from_cookie(cls, value: str | None) -> "OAuthStart | None":
        """쿠키 값 풀기 (4단계 callback 에서 사용). 모양이 틀리면 None = 실패 처리"""
        if not value:
            return None
        parts = value.split(".")
        if len(parts) != 4 or parts[3] not in ("0", "1"):
            return None
        state, verifier, nonce, remember = parts
        if not state or not nonce or not is_valid_code_verifier(verifier):
            return None
        return cls(state=state, code_verifier=verifier, nonce=nonce, remember=remember == "1")


def new_oauth_start(remember: bool) -> OAuthStart:
    """로그인을 시작할 때마다 새 값 3개 (같은 값을 다시 쓰지 않음)"""
    return OAuthStart(
        state=new_random_value(),
        code_verifier=new_random_value(),
        nonce=new_random_value(),
        remember=remember,
    )


def build_authorization_url(settings: GoogleSettings, start: OAuthStart) -> str:
    """사용자를 보낼 구글 로그인 화면 주소 (작업지시서 3-4의 값 9개)

    ⚠️ client_secret 은 여기(브라우저가 보는 주소)에 절대 넣지 않는다. 4단계 토큰 교환 때 서버끼리만 보낸다.
    """
    params = {
        "client_id": settings.client_id,
        "redirect_uri": settings.redirect_uri,  # 구글 콘솔에 등록한 주소와 정확히 같아야 함
        "response_type": "code",  # "인가 코드" 방식 (토큰을 주소로 바로 받지 않음)
        "scope": GOOGLE_SCOPE,
        "state": start.state,
        "code_challenge": code_challenge_s256(start.code_verifier),
        "code_challenge_method": "S256",
        "nonce": start.nonce,
        "prompt": "select_account",  # 구글에 이미 로그인돼 있어도 계정 고르는 화면을 보여 줌 (공용 PC에서 다른 계정 선택 가능)
    }
    # urlencode: 공백·특수문자를 주소에 넣을 수 있는 모양으로 바꿈 (예: "openid profile" → "openid+profile")
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
