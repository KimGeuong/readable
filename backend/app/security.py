"""보안 계산 모음 (로그인 L1): 비밀번호 해시, 세션 토큰

⚠️ 이 파일의 함수에 들어오는 비밀번호·토큰은 절대 print / 로그로 남기지 않는다.
"""
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id 기본 설정 (argon2-cffi 권장값). 해시 글자 안에 방식·설정·솔트가 함께 저장된다
#   예) $argon2id$v=19$m=65536,t=3,p=4$솔트$해시
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """비밀번호 → Argon2id 해시 (같은 비밀번호라도 매번 다른 솔트가 섞여 결과가 다르다)

    앞뒤 공백도 지우지 않고 입력한 그대로 해시한다 (작업지시서 3-1).
    """
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """비밀번호가 해시와 맞는지 (틀리거나 해시가 망가졌으면 False)"""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        # VerificationError: 비밀번호가 틀림 (VerifyMismatchError 포함)
        # InvalidHashError: DB의 해시 글자가 망가짐 → 로그인시키지 않음
        return False


def needs_rehash(password_hash: str) -> bool:
    """예전 설정으로 만든 해시인지 (참이면 로그인 성공 때 지금 설정으로 다시 해시해서 저장)"""
    return _hasher.check_needs_rehash(password_hash)


# 가짜 해시: 없는 아이디로 로그인할 때도 비밀번호 검사를 한 번 해서 걸리는 시간을 맞춘다.
#   검사를 건너뛰면 "없는 아이디는 응답이 빠르다" → 응답 시간으로 아이디가 있는지 알아낼 수 있음
#   서버가 켜질 때 한 번만 만든다. 이 비밀번호로는 아무 계정에도 로그인할 수 없다 (사용자 표에 없음)
_DUMMY_HASH = _hasher.hash("readable-dummy-password-for-timing")


def verify_dummy(password: str) -> None:
    """가짜 해시로 검사만 하고 결과는 버린다 (시간 맞추기용)"""
    verify_password(_DUMMY_HASH, password)


def new_session_token() -> str:
    """브라우저 쿠키에 담을 무작위 세션 값 (32바이트 → 약 43글자)

    secrets: 비밀번호·토큰처럼 "맞힐 수 없어야 하는 값"을 만드는 파이썬 기본 모듈 (random 은 예측 가능해서 쓰면 안 됨)
    """
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """세션 값 → SHA-256 해시 (64글자). DB에는 이 값만 저장한다

    세션 값은 이미 맞힐 수 없는 무작위 값이라, 비밀번호처럼 느린 해시가 필요 없고 빠른 SHA-256이면 된다.
    DB가 새어도 해시로는 원래 쿠키 값을 만들 수 없다.
    """
    return hashlib.sha256(token.encode("ascii")).hexdigest()
