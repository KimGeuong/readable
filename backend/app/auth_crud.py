"""로그인용 DB 함수 모음 (로그인 L1)

기존 crud.py(책·도서관 조회)는 고치지 않기로 해서, 사용자·세션·책장 처리는 이 파일에 따로 둔다.
SQL은 SQLAlchemy가 파라미터 방식으로 만든다 (문자열을 이어 붙이지 않음).

시간은 clock.utc_now() 로 부른다 (from 으로 가져오지 않는 이유: 테스트에서 app.clock.utc_now 하나만
바꿔치기하면 이 파일의 시간도 같이 바뀌게 하려고).
"""
import json
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import clock
from app.models import (
    SAVED_PREFERENCES_SCHEMA_VERSION,
    Book,
    BookshelfItem,
    OAuthAccount,
    RecommendationFeedback,
    SavedPreferences,
    User,
    UserSession,
)
from app.security import hash_session_token, new_session_token

# 서버 쪽 세션 유효 기간 (작업지시서 3-3)
SESSION_DAYS_REMEMBER = 14  # "로그인 상태 유지" 체크
SESSION_DAYS_DEFAULT = 1  # 체크 안 함 (브라우저를 오래 켜 둬도 하루가 지나면 끝)

# 로그인 잠금 (작업지시서 3-4)
MAX_FAILED_LOGINS = 5  # 연속 5번 틀리면
LOCK_MINUTES = 10  # 10분 잠금

# 내 책장 최대 권수 (작업지시서 3-5)
BOOKSHELF_MAX = 200


def get_user_by_login_id(db: Session, login_id: str) -> User | None:
    """아이디로 사용자 찾기 (없으면 None)"""
    return db.scalar(select(User).where(User.login_id == login_id))


def create_user(db: Session, login_id: str, password_hash: str, nickname: str) -> User:
    """사용자 줄 추가 (확정(commit)은 부른 쪽에서). 아이디가 겹치면 flush 때 IntegrityError"""
    user = User(login_id=login_id, password_hash=password_hash, nickname=nickname)
    db.add(user)
    db.flush()  # 지금 DB에 보내서 자동 번호(id)를 받고, 아이디 중복이면 여기서 바로 오류
    return user


# ---------- 세션 ----------


def create_session(db: Session, user: User, remember: bool) -> str:
    """새 세션 줄을 만들고, 쿠키에 담을 원래 값(토큰)을 돌려준다

    DB에는 토큰의 해시만 저장한다. 원래 토큰은 이 함수가 돌려준 뒤 쿠키에만 들어간다.
    """
    token = new_session_token()
    days = SESSION_DAYS_REMEMBER if remember else SESSION_DAYS_DEFAULT
    now = clock.utc_now()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            created_at=now,
            expires_at=now + timedelta(days=days),
            remember=remember,
        )
    )
    return token


def get_user_by_session_token(db: Session, token: str | None) -> User | None:
    """쿠키의 세션 값으로 로그인한 사용자 찾기. 쿠키가 없거나, 모르는 값이거나, 만료됐으면 None"""
    if not token:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_session_token(token)))
    if session is None:
        return None
    if clock.as_utc(session.expires_at) <= clock.utc_now():
        return None  # 만료된 세션 = 로그인 안 한 것
    return db.get(User, session.user_id)


def delete_session(db: Session, token: str | None) -> None:
    """이 세션 값의 줄을 지운다 (없으면 아무 일도 안 함)"""
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_session_token(token)))


def get_valid_session(db: Session, token: str | None) -> UserSession | None:
    """(L7 추가) 쿠키의 세션 값으로 세션 줄 찾기. 없거나 만료됐으면 None

    get_user_by_session_token 과 같은 규칙인데 회원 대신 세션 줄을 돌려준다.
    비밀번호 변경 때 "로그인 상태 유지(remember)"를 그대로 이어 받으려고 세션 줄이 필요하다.
    """
    if not token:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_session_token(token)))
    if session is None or clock.as_utc(session.expires_at) <= clock.utc_now():
        return None
    return session


def delete_user_sessions(db: Session, user_id: int) -> None:
    """(L7 추가) 이 회원의 세션을 모두 지운다 = 모든 기기에서 로그아웃 (비밀번호 변경 성공 때)"""
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))


def delete_user(db: Session, user_id: int) -> None:
    """(L7 3단계 추가) 회원 탈퇴: users 줄 하나를 지운다 (확정은 부른 쪽에서)

    sessions · bookshelf · oauth_accounts · recommendation_feedback(L11.2) · saved_preferences(L11.4) 는
    user_id 에 ON DELETE CASCADE 가 걸려 있어서
    DB 가 같이 지운다 (models.py). 책(books) · 다른 회원의 줄은 건드리지 않는다.
    """
    db.execute(delete(User).where(User.id == user_id))


def delete_expired_sessions(db: Session) -> None:
    """만료 시각이 지난 세션 줄을 모두 지운다 (로그인할 때 정리)"""
    db.execute(delete(UserSession).where(UserSession.expires_at <= clock.utc_now()))


# ---------- 로그인 실패 · 잠금 ----------


def locked_until(user: User) -> datetime | None:
    """아직 잠겨 있으면 풀리는 시각, 아니면 None"""
    if user.locked_until is None:
        return None
    until = clock.as_utc(user.locked_until)
    return until if until > clock.utc_now() else None


def record_failed_login(user: User) -> None:
    """비밀번호가 틀렸을 때: 횟수 +1, 5번째면 10분 잠그고 횟수는 0으로 (결정기록 11/24 질문 2)"""
    user.failed_login_count += 1
    if user.failed_login_count >= MAX_FAILED_LOGINS:
        user.locked_until = clock.utc_now() + timedelta(minutes=LOCK_MINUTES)
        user.failed_login_count = 0  # 풀린 뒤에도 다시 5번 틀려야 잠김


def record_successful_login(user: User) -> None:
    """로그인 성공: 실패 횟수와 지난 잠금 기록을 지운다"""
    user.failed_login_count = 0
    user.locked_until = None


# ---------- 내 책장 ----------


def list_bookshelf(db: Session, user_id: int) -> list[tuple[BookshelfItem, Book]]:
    """이 사용자의 책장: (담은 줄, 책) 목록, 최근에 담은 순 (같은 시각이면 ISBN 순)"""
    stmt = (
        select(BookshelfItem, Book)
        .join(Book, Book.isbn13 == BookshelfItem.isbn13)
        .where(BookshelfItem.user_id == user_id)
        .order_by(BookshelfItem.created_at.desc(), BookshelfItem.isbn13)
    )
    return [(item, book) for item, book in db.execute(stmt)]


def get_bookshelf_item(db: Session, user_id: int, isbn13: str) -> BookshelfItem | None:
    """이미 담은 책이면 그 줄, 아니면 None"""
    return db.get(BookshelfItem, (user_id, isbn13))


def count_bookshelf(db: Session, user_id: int) -> int:
    """이 사용자가 담은 책 수"""
    return db.scalar(select(func.count()).select_from(BookshelfItem).where(BookshelfItem.user_id == user_id))


def add_bookshelf_item(db: Session, user_id: int, isbn13: str) -> BookshelfItem:
    """책장에 한 줄 추가 (확정은 부른 쪽에서). 같은 책이 이미 있으면 flush 때 IntegrityError"""
    item = BookshelfItem(user_id=user_id, isbn13=isbn13, created_at=clock.utc_now())
    db.add(item)
    db.flush()
    return item


def remove_bookshelf_item(db: Session, user_id: int, isbn13: str) -> None:
    """책장에서 한 줄 빼기 (없으면 아무 일도 안 함)"""
    db.execute(delete(BookshelfItem).where(BookshelfItem.user_id == user_id, BookshelfItem.isbn13 == isbn13))


# ---------- 추천 반응 (L11.2 에서 추가. 위의 기존 함수는 그대로) ----------
#   모든 함수가 user_id 조건을 건다 → 남의 반응은 볼 수도 바꿀 수도 없음


def get_feedback(db: Session, user_id: int, isbn13: str) -> RecommendationFeedback | None:
    """이 회원이 이 책에 남긴 반응 줄 (없으면 None)"""
    return db.scalar(
        select(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user_id,
            RecommendationFeedback.isbn13 == isbn13,
        )
    )


def save_feedback(
    db: Session,
    user_id: int,
    book: Book,
    reaction: str,
    displayed_rank: int | None,
    recommender: str,
) -> RecommendationFeedback:
    """반응 저장: 없으면 새 줄, 있으면 그 줄을 바꾼다 (확정은 부른 쪽에서)

    바꿀 때 순위 · recommender · dataset_version 도 "마지막으로 누른 때" 값으로 덮어쓴다 (결정기록 L11.2 ①).
    같은 줄이 거의 동시에 새로 생기면 flush 때 고유 키 때문에 IntegrityError.
    """
    now = clock.utc_now()
    item = get_feedback(db, user_id, book.isbn13)
    if item is None:
        item = RecommendationFeedback(user_id=user_id, isbn13=book.isbn13, created_at=now)
        db.add(item)
    item.reaction = reaction
    item.displayed_rank = displayed_rank
    item.recommender = recommender
    item.dataset_version = book.dataset_version
    item.updated_at = now
    db.flush()
    return item


def delete_feedback(db: Session, user_id: int, isbn13: str) -> None:
    """이 회원의 이 책 반응 지우기 (없으면 아무 일도 안 함)"""
    db.execute(
        delete(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user_id,
            RecommendationFeedback.isbn13 == isbn13,
        )
    )


# ---------- 저장한 취향 (L11.4 에서 추가. 위의 기존 함수는 그대로) ----------
#   회원 번호가 표의 키라서 모든 함수가 "이 회원의 줄"만 다룬다 → 남의 취향은 볼 수도 바꿀 수도 없음


def get_saved_preferences(db: Session, user_id: int) -> SavedPreferences | None:
    """이 회원이 저장한 취향 줄 (없으면 None)"""
    return db.get(SavedPreferences, user_id)


def save_saved_preferences(db: Session, user_id: int, genres: list[str], moods: list[str], topics: list[str]) -> SavedPreferences:
    """취향 저장: 없으면 새 줄, 있으면 통째로 덮어쓴다 (확정은 부른 쪽에서)

    값 검사는 부르기 전에 끝나 있어야 한다 (schemas.SavedPreferencesPutRequest).
    같은 회원의 첫 저장이 거의 동시에 두 번 들어오면 flush 때 기본 키 때문에 IntegrityError.
    """
    item = get_saved_preferences(db, user_id)
    if item is None:
        item = SavedPreferences(user_id=user_id)
        db.add(item)
    # 칸 순서를 고정하고 공백 없이 저장 (같은 값이면 늘 같은 글자)
    item.preferences_json = json.dumps(
        {"genres": genres, "moods": moods, "topics": topics}, ensure_ascii=False, separators=(",", ":")
    )
    item.schema_version = SAVED_PREFERENCES_SCHEMA_VERSION
    item.updated_at = clock.utc_now()
    db.flush()
    return item


def delete_saved_preferences(db: Session, user_id: int) -> None:
    """이 회원이 저장한 취향 지우기 (없으면 아무 일도 안 함)"""
    db.execute(delete(SavedPreferences).where(SavedPreferences.user_id == user_id))


# ---------- 구글 로그인 (L2에서 추가. 위의 기존 함수는 그대로) ----------

GOOGLE_PROVIDER = "google"


def get_user_by_oauth(db: Session, provider: str, subject: str) -> User | None:
    """외부 계정(구글 고유 번호 sub)으로 연결된 회원 찾기 (없으면 None)"""
    stmt = (
        select(User)
        .join(OAuthAccount, OAuthAccount.user_id == User.id)
        .where(OAuthAccount.provider == provider, OAuthAccount.subject == subject)
    )
    return db.scalar(stmt)


def create_oauth_user(db: Session, provider: str, subject: str, nickname: str) -> User:
    """처음 구글로 들어온 사람: 아이디·비밀번호 없는 새 회원 + 구글 연결 한 줄 (확정은 부른 쪽에서)

    같은 구글 계정이 거의 동시에 두 번 들어와 연결이 이미 생겼으면 flush 때 IntegrityError
    (부른 쪽이 되돌리고 이미 만들어진 회원을 쓴다).
    아이디 계정과 자동으로 연결하지 않는다 (작업지시서 0장).
    """
    user = User(login_id=None, password_hash=None, nickname=nickname)
    db.add(user)
    db.flush()  # 회원 번호(id)를 받아야 연결 줄을 만들 수 있음
    db.add(OAuthAccount(user_id=user.id, provider=provider, subject=subject))
    db.flush()  # (provider, subject) 중복이면 여기서 바로 오류
    return user
