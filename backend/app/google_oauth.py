"""구글 로그인(L2) 계산 모음: 화면·DB와 상관없는 부분만 (작업지시서 3-4)

흐름 (OAuth 2.0 + OpenID Connect, "인가 코드 + PKCE" 방식)
  1) 시작: 무작위 값 3개를 만든다
       state         → 구글에서 돌아온 요청이 "우리가 보낸 그 요청"인지 확인 (남의 구글 계정으로 로그인시키기 방지)
       code_verifier → PKCE의 비밀 값. 해시(code_challenge)만 먼저 구글에 보내고, 원래 값은 나중에 토큰 교환 때 보냄
                       → 중간에서 code를 가로채도 원래 값을 모르면 토큰으로 바꿀 수 없음
       nonce         → 구글이 돌려주는 id_token 안에 그대로 들어옴. "이번 로그인에서 받은 토큰"인지 확인
     세 값은 임시 쿠키(readable_oauth)에 넣어 두고, 사용자를 구글 로그인 화면으로 보낸다.
  2) 돌아오기: state 비교 → code를 토큰으로 교환(exchange_code) → id_token 풀기(parse_id_token) → 7가지 검사

⚠️ 여기서 만드는 값(state·verifier·nonce)과 구글이 주는 code·토큰은 print / 로그에 남기지 않는다.
새 패키지 없이 파이썬 기본 모듈(secrets, hashlib, base64, urllib)만 쓴다.
"""
import base64
import hashlib
import json
import re
import secrets
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlencode

from app.config import GoogleSettings
from app.schemas import NICKNAME_FORBIDDEN_CATEGORIES, NICKNAME_MAX, NICKNAME_MIN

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


# ===========================================================================
# 4단계: 돌아오기 (callback) 에서 쓰는 함수들
#   - exchange_code · parse_id_token 은 함수 하나씩으로 나눠, 테스트에서 바꿔치기한다 (진짜 구글에 접속하지 않음)
# ===========================================================================

TOKEN_TIMEOUT_SECONDS = 10  # 구글 토큰 주소가 10초 안에 답하지 않으면 실패
_TOKEN_RESPONSE_MAX_BYTES = 1_000_000  # 구글 응답을 이 크기까지만 읽음 (비정상적으로 큰 응답 방지)
CODE_MAX_LENGTH = 2048  # 주소로 받은 code 가 이보다 길면 구글에 보내지 않고 실패

# id_token 검사 기준 (작업지시서 3-4의 3)
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}  # 발급자: 구글
IAT_FUTURE_LEEWAY_SECONDS = 5 * 60  # 발급 시각이 "지금"보다 5분 넘게 미래면 이상한 토큰 (서버 시계 차이 여유)
SUBJECT_MAX_LENGTH = 255  # oauth_accounts.subject 칸 길이

# 구글 닉네임 정리 (작업지시서 3-4의 4)
GOOGLE_NICKNAME_FALLBACK = "구글 독자"


class GoogleOAuthError(Exception):
    """구글 로그인 실패 (이유와 상관없이 화면에는 /?google=failed 하나로 보냄)

    ⚠️ 메시지에 구글 응답·code·토큰을 넣지 않는다. 이유를 나타내는 짧은 말만.
    """


def exchange_code(settings: GoogleSettings, code: str, code_verifier: str) -> str:
    """구글에 code 를 보내 id_token 을 받는다 (서버 → 구글, HTTPS 로 직접)

    client_secret 은 여기서만, 브라우저를 거치지 않고 구글에 직접 보낸다.
    받은 access_token 등 다른 토큰은 쓰지 않고 버린다 (저장하지 않음).
    실패하면 GoogleOAuthError (구글이 보낸 오류 내용은 담지 않음).
    """
    body = urlencode(
        {
            "code": code,
            "client_id": settings.client_id,
            "client_secret": settings.client_secret,
            "redirect_uri": settings.redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": code_verifier,  # PKCE: 시작할 때 해시만 보냈던 원래 값
        }
    ).encode("ascii")
    request = urllib.request.Request(
        GOOGLE_TOKEN_URL,
        data=body,  # data 가 있으면 POST
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TOKEN_TIMEOUT_SECONDS) as response:
            raw = response.read(_TOKEN_RESPONSE_MAX_BYTES + 1)
    except (OSError, ValueError):
        # OSError: 연결 실패·시간 초과·HTTP 오류(400 등, urllib.error.HTTPError 포함)
        # from None: 원래 오류(구글 응답이 들어 있을 수 있음)를 이어 붙이지 않는다
        raise GoogleOAuthError("토큰 교환 실패") from None
    if len(raw) > _TOKEN_RESPONSE_MAX_BYTES:
        raise GoogleOAuthError("토큰 응답이 너무 큼")
    try:
        data = json.loads(raw)
    except ValueError:
        raise GoogleOAuthError("토큰 응답 형식 오류") from None
    id_token = data.get("id_token") if isinstance(data, dict) else None
    if not isinstance(id_token, str) or not id_token:
        raise GoogleOAuthError("id_token 없음")
    return id_token


def parse_id_token(id_token: str) -> dict:
    """id_token(JWT) 의 가운데 부분(내용)을 풀어 사전(dict)으로

    JWT = "머리.내용.서명" 세 부분을 '.' 으로 이은 글자. 각 부분은 BASE64URL 로 바꾼 JSON.
    서명은 검사하지 않는다: 이 id_token 은 우리 서버가 구글 토큰 주소와 HTTPS 로 "직접" 받은 것이라,
    OpenID Connect 규격(Core 3.1.3.7의 6)에 따라 TLS(HTTPS 인증서)로 발급자를 확인한 것으로 본다 (결정기록 11/25).
    대신 내용 7가지를 verify_id_token_claims 로 모두 검사한다.
    """
    parts = id_token.split(".")
    if len(parts) != 3 or not parts[1]:
        raise GoogleOAuthError("id_token 모양 오류")
    payload = parts[1]
    try:
        # BASE64URL 은 끝의 '=' 를 빼고 보내므로, 길이를 4의 배수로 맞춰 다시 붙인다
        decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        claims = json.loads(decoded)
    except ValueError:  # binascii.Error, UnicodeDecodeError, JSONDecodeError 모두 ValueError 의 한 종류
        raise GoogleOAuthError("id_token 내용 오류") from None
    if not isinstance(claims, dict):
        raise GoogleOAuthError("id_token 내용 오류")
    return claims


@dataclass(frozen=True)
class GoogleIdentity:
    """id_token 검사를 통과한 뒤 우리가 쓰는 값 2개뿐 (고유 번호, 이름). 이메일 등 나머지는 버린다"""
    subject: str
    name: str | None


def _is_number(value) -> bool:
    """정수·소수인지 (True/False 는 파이썬에서 숫자로 취급되므로 따로 뺀다)"""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def verify_id_token_claims(claims: dict, client_id: str, expected_nonce: str, now: float) -> GoogleIdentity:
    """id_token 내용 7가지를 모두 검사 (하나라도 틀리면 GoogleOAuthError)

    now: 지금 시각 (1970-01-01 UTC부터 지난 초). 테스트에서 시간을 바꿔 넣을 수 있게 밖에서 받는다.
    """
    # 1) 발급자(iss)가 구글
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise GoogleOAuthError("iss")
    # 2) 받는 사람(aud)이 우리 앱 (다른 앱용으로 발급된 토큰을 막음). 구글은 글자 하나로 보낸다
    if not isinstance(claims.get("aud"), str) or claims["aud"] != client_id:
        raise GoogleOAuthError("aud")
    # 3) 만료(exp)가 지나지 않음
    exp = claims.get("exp")
    if not _is_number(exp) or exp <= now:
        raise GoogleOAuthError("exp")
    # 4) 발급 시각(iat)이 너무 미래가 아님 (5분 여유)
    iat = claims.get("iat")
    if not _is_number(iat) or iat > now + IAT_FUTURE_LEEWAY_SECONDS:
        raise GoogleOAuthError("iat")
    # 5) nonce 가 시작할 때 만든 값과 같음 (이번 로그인에서 받은 토큰). compare_digest: 걸리는 시간으로 값을 추측할 수 없게
    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not secrets.compare_digest(nonce.encode("utf-8"), expected_nonce.encode("utf-8")):
        raise GoogleOAuthError("nonce")
    # 6) 고유 번호(sub)가 비어 있지 않음, 7) 255자 이하 (DB 칸 길이)
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise GoogleOAuthError("sub")
    if len(sub) > SUBJECT_MAX_LENGTH:
        raise GoogleOAuthError("sub 길이")

    name = claims.get("name")
    return GoogleIdentity(subject=sub, name=name if isinstance(name, str) else None)


def clean_google_nickname(name: str | None) -> str:
    """구글 이름 → 우리 닉네임 (L1 닉네임 규칙과 같은 금지 문자, 2~20자)

    1) 제어 문자·보이지 않는 문자(L1과 같은 목록)를 뺌  2) 앞뒤 공백 제거  3) 20자로 자름
    4) 자른 끝에 공백이 남으면 다시 제거  5) 2자 미만이거나 이름이 없으면 "구글 독자"
    """
    if not isinstance(name, str):
        return GOOGLE_NICKNAME_FALLBACK
    kept = "".join(ch for ch in name if unicodedata.category(ch) not in NICKNAME_FORBIDDEN_CATEGORIES)
    nickname = kept.strip()[:NICKNAME_MAX].strip()
    if len(nickname) < NICKNAME_MIN:
        return GOOGLE_NICKNAME_FALLBACK
    return nickname
