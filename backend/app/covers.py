"""책 표지 주소 정리 (L9.1, 결정기록 L9.1 ①)

DB 의 books.cover_image_url 은 PM 데이터 원본 그대로다 (http 도 섞여 있음, 결정기록 L6 ⑩).
이 값을 화면에 그대로 넘기지 않고, 여기 한 곳에서 정리한 주소만 API 응답(cover_url)에 넣는다.

  - http:// 는 https:// 로 바꾼다 → 배포 사이트(https)에서 브라우저가 막지 않게 (혼합 콘텐츠)
  - 허용한 표지 호스트 4곳만 통과. 그 외 · 빈 값 · 이상한 값(javascript: 등)은 None (= 화면은 기본 표지)
  - 주소를 그대로 돌려주지 않고 "https://호스트/경로?쿼리" 로 다시 조립한다 (#뒤 · 아이디@ · 포트는 버림)

추천(routers/recommend.py) · 상세(routers/books.py) 모두 이 함수 하나를 쓴다.
"""
from urllib.parse import urlsplit

# 표지를 받아 올 수 있는 호스트 (PM 데이터에 실제로 있는 4곳, 모두 https 를 지원)
ALLOWED_COVER_HOSTS = frozenset({
    "image.aladin.co.kr",
    "bookthumb-phinf.pstatic.net",
    "shopping-phinf.pstatic.net",
    "image.yes24.com",
})

MAX_COVER_URL_LENGTH = 500  # DB 칸 길이(String(500))와 같음
_FORBIDDEN_CHARS = set(' "<>\\`{}|^')  # 주소 안에 있으면 안 되는 글자 (공백 · 따옴표 · 꺾쇠 등)


def clean_cover_url(raw: str | None) -> str | None:
    """DB 표지 주소 원본 → 화면에 넘겨도 되는 https 주소 (못 쓰는 값이면 None)

    예) "http://image.aladin.co.kr/a.jpg"  → "https://image.aladin.co.kr/a.jpg"
        "https://evil.example.com/a.jpg"   → None (허용 밖 호스트)
        "javascript:alert(1)" · "" · None  → None
    """
    if raw is None:
        return None
    value = raw.strip()
    if not value or len(value) > MAX_COVER_URL_LENGTH:
        return None
    # 줄바꿈 · 탭 같은 제어 문자나 주소에 쓰지 않는 글자가 있으면 버린다
    if any(ord(ch) < 0x21 or ord(ch) == 0x7F or ch in _FORBIDDEN_CHARS for ch in value):
        return None

    try:
        parts = urlsplit(value)
        port = parts.port  # 포트 글자가 이상하면 여기서 ValueError
    except ValueError:
        return None

    if parts.scheme.lower() not in ("http", "https"):
        return None  # javascript: · data: · ftp: 등
    host = parts.hostname  # 소문자로 바뀌어 나옴
    if host not in ALLOWED_COVER_HOSTS:
        return None
    # 아이디@호스트 · :포트 처럼 호스트 말고 다른 것이 붙은 주소는 쓰지 않는다
    if parts.username is not None or parts.password is not None or port is not None:
        return None
    if not parts.path.startswith("/") or parts.path == "/":
        return None  # 그림 파일 경로가 없음

    query = f"?{parts.query}" if parts.query else ""
    return f"https://{host}{parts.path}{query}"
