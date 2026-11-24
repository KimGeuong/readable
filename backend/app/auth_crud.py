"""로그인용 DB 함수 모음 (로그인 L1)

기존 crud.py(책·도서관 조회)는 고치지 않기로 해서, 사용자·세션·책장 처리는 이 파일에 따로 둔다.
SQL은 SQLAlchemy가 파라미터 방식으로 만든다 (문자열을 이어 붙이지 않음).
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import utc_now
from app.models import User, UserSession
from app.security import hash_session_token, new_session_token

# 서버 쪽 세션 유효 기간 (작업지시서 3-3)
SESSION_DAYS_REMEMBER = 14  # "로그인 상태 유지" 체크
SESSION_DAYS_DEFAULT = 1  # 체크 안 함 (브라우저를 오래 켜 둬도 하루가 지나면 끝)


def get_user_by_login_id(db: Session, login_id: str) -> User | None:
    """아이디로 사용자 찾기 (없으면 None)"""
    return db.scalar(select(User).where(User.login_id == login_id))


def create_user(db: Session, login_id: str, password_hash: str, nickname: str) -> User:
    """사용자 줄 추가 (확정(commit)은 부른 쪽에서). 아이디가 겹치면 flush 때 IntegrityError"""
    user = User(login_id=login_id, password_hash=password_hash, nickname=nickname)
    db.add(user)
    db.flush()  # 지금 DB에 보내서 자동 번호(id)를 받고, 아이디 중복이면 여기서 바로 오류
    return user


def create_session(db: Session, user: User, remember: bool) -> str:
    """새 세션 줄을 만들고, 쿠키에 담을 원래 값(토큰)을 돌려준다

    DB에는 토큰의 해시만 저장한다. 원래 토큰은 이 함수가 돌려준 뒤 쿠키에만 들어간다.
    """
    token = new_session_token()
    days = SESSION_DAYS_REMEMBER if remember else SESSION_DAYS_DEFAULT
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=utc_now() + timedelta(days=days),
            remember=remember,
        )
    )
    return token
