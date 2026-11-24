"""시간 도우미 (로그인 L1)

로그인 기능의 시간(가입 시각, 세션 만료, 잠금 해제 시각)은 모두 UTC(세계 표준시)로 다룬다.

- utc_now(): 지금 시각 (UTC). 시간을 쓰는 코드는 datetime.now() 대신 이 함수를 부른다.
  → 테스트에서 이 함수 하나만 바꿔치기하면 "10분 뒤"를 기다리지 않고 시험할 수 있다.
- as_utc(): DB에서 꺼낸 시각을 UTC로 맞춘다.
  PostgreSQL은 시간대(+00:00)까지 저장하지만, 테스트용 SQLite는 시간대를 저장하지 않아서
  꺼내면 "시간대 없는 시각"이 된다. 둘을 그대로 비교하면 파이썬이 오류를 내므로,
  DB에서 꺼낸 시각은 비교하기 전에 항상 as_utc()를 거친다.
"""
from datetime import datetime, timezone


def utc_now() -> datetime:
    """지금 시각 (UTC, 시간대 정보 포함)"""
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """시간대가 없으면 UTC라고 붙이고, 있으면 UTC로 바꾼다"""
    if value.tzinfo is None:
        # 우리 코드는 UTC로만 저장하므로, 시간대가 빠진 값도 UTC다
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
