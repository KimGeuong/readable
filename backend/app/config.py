"""설정값을 .env 파일에서 읽어오는 곳.

비밀번호를 코드에 직접 쓰지 않기 위해, 모든 접속 정보는 .env 에서 가져온다.
"""
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy import URL

from app.genre_fill import DEFAULT_GENRE_FILL, GENRE_FILL_MODES

# backend/.env 를 읽어서 환경변수로 등록 (이미 환경변수가 있으면 그것을 우선)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def get_recommender_name() -> str:
    """사용할 추천기 이름 (없으면 mock)"""
    return os.getenv("RECOMMENDER", "mock")


DEFAULT_TASTE_WEIGHT = 0.8
DEFAULT_DEMAND_WEIGHT = 0.2
WEIGHT_SUM_TOLERANCE = 0.001


def _read_weight(name: str, default: float) -> float:
    """가중치 하나 읽기: 없거나 비면 기본값, 0~1 숫자가 아니면 오류 (이름만 알리고 값은 넣지 않음)"""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} 는 0~1 사이 숫자여야 합니다.") from None
    if not (math.isfinite(value) and 0 <= value <= 1):
        raise ValueError(f"{name} 는 0~1 사이 숫자여야 합니다.")
    return value


def get_score_weights() -> tuple[float, float]:
    """추천기 ml_mock 의 최종 점수 비율 (취향, 수요) — L4 작업지시서 3-8

    최종 점수 = TASTE_WEIGHT × 취향 점수 + DEMAND_WEIGHT × 수요 점수
    - 둘 다 없으면 0.8 / 0.2
    - 각각 0~1 숫자, 두 값의 합이 1 (±0.001) 이어야 한다
    RECOMMENDER 와 상관없이 서버가 켜질 때 항상 검사한다 (오타를 바로 알게, 결정기록 11/26 L4 1단계)
    """
    taste = _read_weight("TASTE_WEIGHT", DEFAULT_TASTE_WEIGHT)
    demand = _read_weight("DEMAND_WEIGHT", DEFAULT_DEMAND_WEIGHT)
    if abs(taste + demand - 1) > WEIGHT_SUM_TOLERANCE:
        raise ValueError("TASTE_WEIGHT 와 DEMAND_WEIGHT 의 합은 1 이어야 합니다 (예: 0.8 과 0.2).")
    return taste, demand


def get_genre_fill() -> str:
    """장르 순위로 추천을 채우는 방식 GENRE_FILL (L5 4단계, 작업지시서 1-4)

    - split(기본, PM 답 전 임시) 또는 sequential. 없거나 비면 split, 대소문자 · 앞뒤 공백은 무시
    - 그 밖의 값이면 오류 → 서버가 켜지지 않음 (TASTE_WEIGHT 검사처럼, 넣은 값은 메시지에 넣지 않음)
    ⚠️ 지금은 검사만 하고 추천 흐름에는 쓰지 않는다 (books 에 장르 칸이 없음, 결정기록 L5 ⑥)
    """
    raw = (os.getenv("GENRE_FILL") or "").strip().lower()
    if not raw:
        return DEFAULT_GENRE_FILL
    if raw not in GENRE_FILL_MODES:
        raise ValueError("GENRE_FILL 은 split 또는 sequential 이어야 합니다.")
    return raw


# ---------------------------------------------------------------------------
# 진짜 취향 AI (L9.2, 작업지시서 1 · 결정기록 L9.2)
# ---------------------------------------------------------------------------

# 이름은 AI팀 안내 그대로 (AI팀 문서 · VM 배포 때 그대로 복사해 쓰도록, 김경 결정 12/01)
TASTE_API_ENV_NAMES = ("IREAD_TASTE_API_URL", "IREAD_API_KEY")
TASTE_API_PATH = "/recommend"


@dataclass(frozen=True)
class TasteApiSettings:
    """취향 AI 설정 2개 (RECOMMENDER=ai 일 때만 씀)

    repr=False: 실수로 print · 로그 · 오류 메시지에 넣어도 키가 보이지 않게 (GoogleSettings 와 같은 방식)
    """
    base_url: str  # 기본 주소 (끝 / 없음), 예: http://127.0.0.1:8100
    api_key: str = field(repr=False)

    @property
    def recommend_url(self) -> str:
        """실제로 부르는 주소 = 기본 주소 + /recommend"""
        return self.base_url + TASTE_API_PATH


def _is_allowed_taste_api_url(url: str) -> bool:
    """AI 주소 규칙: http/https 만, 호스트 필수. 공백 · 아이디:비밀번호@ · ? · # 은 금지 (이상한 주소로 키가 가지 않게)"""
    if any(ch.isspace() for ch in url):
        return False
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
        return False
    try:
        parts.port  # 포트가 숫자가 아니거나 범위 밖이면 여기서 ValueError
    except ValueError:
        return False
    return True


def _is_allowed_api_key(key: str) -> bool:
    """키는 눈에 보이는 영문 · 숫자 · 기호만 (공백 · 줄바꿈 · 한글 금지 → 헤더에 이상한 줄이 끼지 않게)"""
    return all(33 <= ord(ch) <= 126 for ch in key)


def get_taste_api_settings() -> TasteApiSettings:
    """.env 의 취향 AI 설정을 읽는다 (RECOMMENDER=ai 일 때 서버가 켜지면서 한 번)

    - 둘 중 하나라도 비면 오류 → 서버가 켜지지 않음 (다른 설정과 같은 방식)
    - 주소 · 키 규칙을 어겨도 오류
    ⚠️ 오류 메시지에는 칸 "이름"만 넣고 값은 넣지 않는다 (키가 화면 · 로그에 나오지 않게)
    """
    values = {name: (os.getenv(name) or "").strip() for name in TASTE_API_ENV_NAMES}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ValueError(
            "RECOMMENDER=ai 에는 IREAD_TASTE_API_URL 과 IREAD_API_KEY 가 모두 필요합니다. "
            f"비어 있는 칸: {', '.join(missing)}"
        )
    url = values["IREAD_TASTE_API_URL"].rstrip("/")
    if not _is_allowed_taste_api_url(url):
        raise ValueError(
            "IREAD_TASTE_API_URL 은 http://… 또는 https://… 기본 주소여야 합니다 (아이디 · ? · # 없이)."
        )
    if not _is_allowed_api_key(values["IREAD_API_KEY"]):
        raise ValueError("IREAD_API_KEY 에 쓸 수 없는 글자가 있습니다 (공백 · 줄바꿈 · 한글 금지).")
    return TasteApiSettings(base_url=url, api_key=values["IREAD_API_KEY"])


# ---------------------------------------------------------------------------
# 정보나루 대출 가능 여부 (L10, 작업지시서 0 · 결정기록 L10 ⑤)
# ---------------------------------------------------------------------------

LIBRARY_API_KEY_ENV = "DATA4LIBRARY_API_KEY"
LIBRARY_DAILY_LIMIT_ENV = "DATA4LIBRARY_DAILY_LIMIT"
DEFAULT_LIBRARY_DAILY_LIMIT = 400  # 서버 IP 등록 여부를 몰라서 미등록 한도 500 안에서 여유 (작업지시서 0)
MAX_LIBRARY_DAILY_LIMIT = 30000  # 정보나루 IP 등록 시 하루 한도


@dataclass(frozen=True)
class LibraryApiSettings:
    """정보나루 설정 2개

    api_key 가 빈 글자 = 기능 꺼짐 (새 API 는 모두 "상태 확인 불가", 외부 호출 0, 서버는 정상 시작)
    repr=False: 실수로 print · 로그 · 오류 메시지에 넣어도 키가 보이지 않게 (TasteApiSettings 와 같은 방식)
    """
    daily_limit: int  # 하루(KST 0시 기준) 정보나루를 부를 수 있는 최대 횟수 (재시도 포함)
    api_key: str = field(repr=False)

    @property
    def enabled(self) -> bool:
        """키가 있으면 켜짐"""
        return bool(self.api_key)


def _read_daily_limit() -> int:
    """하루 상한: 없거나 비면 400, 1~30000 사이 정수(0~9 숫자만)가 아니면 오류 (값은 메시지에 넣지 않음)"""
    raw = (os.getenv(LIBRARY_DAILY_LIMIT_ENV) or "").strip()
    if not raw:
        return DEFAULT_LIBRARY_DAILY_LIMIT
    # isdigit() 를 쓰지 않는 이유: 전각 숫자(４００) 같은 것도 숫자로 인정해 버림 (ISBN 검사와 같은 이유)
    if not all("0" <= ch <= "9" for ch in raw) or not (1 <= int(raw) <= MAX_LIBRARY_DAILY_LIMIT):
        raise ValueError(f"{LIBRARY_DAILY_LIMIT_ENV} 는 1~{MAX_LIBRARY_DAILY_LIMIT} 사이 정수여야 합니다.")
    return int(raw)


def get_library_api_settings() -> LibraryApiSettings:
    """.env 의 정보나루 설정을 읽는다 (서버가 켜질 때 한 번 검사 + 대출 조회 때마다)

    - 키가 비면 기능만 꺼짐 (취향 AI 와 달리 오류가 아님: 이 기능 없이도 추천은 그대로 돼야 해서)
    - 키에 공백 · 줄바꿈 · 한글이 있으면 오류, 하루 상한이 이상해도 오류 → 서버가 켜지지 않음
    ⚠️ 오류 메시지에는 칸 "이름"만 넣고 값은 넣지 않는다
    """
    daily_limit = _read_daily_limit()
    key = (os.getenv(LIBRARY_API_KEY_ENV) or "").strip()
    if key and not _is_allowed_api_key(key):
        raise ValueError(f"{LIBRARY_API_KEY_ENV} 에 쓸 수 없는 글자가 있습니다 (공백 · 줄바꿈 · 한글 금지).")
    return LibraryApiSettings(daily_limit=daily_limit, api_key=key)


def get_clarifier_name() -> str:
    """사용할 추가 질문 판단기 이름 (없거나 빈 값이면 mock, L3)"""
    return os.getenv("CLARIFIER") or "mock"


DEFAULT_CORS_ORIGINS = "http://localhost:5173"


def get_cors_origins() -> list[str]:
    """브라우저에서 이 API를 불러도 되는 프론트엔드 주소 목록 (CORS 허용 주소)

    .env 의 CORS_ALLOW_ORIGINS 를 쉼표로 나눠 읽는다. 없으면 http://localhost:5173 하나.
      예) CORS_ALLOW_ORIGINS=https://readable.example.com,http://localhost:5173
    '*'(모든 주소 허용)는 실수를 막기 위해 받지 않는다.
    """
    raw = os.getenv("CORS_ALLOW_ORIGINS") or DEFAULT_CORS_ORIGINS
    # 앞뒤 공백과 끝의 / 를 정리 (브라우저가 보내는 Origin 에는 끝 / 가 없음)
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if not origins:
        origins = [DEFAULT_CORS_ORIGINS]
    if "*" in origins:
        raise ValueError("CORS_ALLOW_ORIGINS 에 '*' 는 쓸 수 없습니다. 허용할 주소를 정확히 적어 주세요.")
    return origins


def get_database_url() -> URL:
    # URL.create 를 쓰면 비밀번호에 특수문자가 있어도 안전하게 처리된다
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.environ["POSTGRES_DB"],
    )


def get_cookie_secure() -> bool:
    """세션 쿠키에 Secure(HTTPS에서만 보내기)를 붙일지 (로그인 L1)

    .env 의 COOKIE_SECURE 를 읽는다. 없으면 false.
      - 내 PC (http://localhost): false  ← true 로 하면 http 에서는 브라우저가 쿠키를 보내지 않아 로그인이 안 됨
      - 배포 (https://<도메인>):   true
    true / false 말고 다른 값(오타)이면 조용히 넘어가지 않고 오류를 낸다 (서버가 켜질 때 확인).
    """
    raw = (os.getenv("COOKIE_SECURE") or "false").strip().lower()
    if raw not in ("true", "false"):
        raise ValueError("COOKIE_SECURE 는 true 또는 false 여야 합니다.")
    return raw == "true"


# ---------------------------------------------------------------------------
# 구글 로그인 (L2, 작업지시서 3-2)
# ---------------------------------------------------------------------------

GOOGLE_ENV_NAMES = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI")


@dataclass(frozen=True)
class GoogleSettings:
    """구글 로그인 설정 3개

    repr=False: 이 값을 print 하거나 오류 메시지에 실수로 넣어도 client secret 은 보이지 않게 한다.
    (예: print(settings) → GoogleSettings(client_id='…', redirect_uri='…') 처럼 secret 칸이 빠짐)
    """
    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str


def _is_allowed_redirect_uri(uri: str) -> bool:
    """돌아올 주소 규칙: https://… 이거나, 내 PC용 http://localhost… 만 허용

    hostname 을 직접 비교하는 이유: "http://localhost.나쁜사이트.com" 처럼 앞글자만 같은 주소를 막으려고.
    """
    if any(ch.isspace() for ch in uri):
        return False
    parts = urlsplit(uri)
    if parts.scheme == "https":
        return bool(parts.hostname)
    if parts.scheme == "http":
        return parts.hostname == "localhost"
    return False


def get_google_settings() -> GoogleSettings | None:
    """.env 의 구글 로그인 설정을 읽는다

    - 셋 다 비어 있음 → None (구글 로그인 꺼짐. 버튼이 안 보이고, 아이디 로그인은 그대로)
    - 셋 중 일부만 있음 → 오류 (넣다 만 설정을 조용히 넘기지 않음. 서버가 켜질 때 확인)
    - 돌아올 주소가 https://… 나 http://localhost… 가 아님 → 오류
    ⚠️ 오류 메시지에는 칸 "이름"만 넣고 값은 넣지 않는다 (client secret 이 화면·로그에 나오지 않게).
    """
    values = {name: (os.getenv(name) or "").strip() for name in GOOGLE_ENV_NAMES}
    missing = [name for name, value in values.items() if not value]
    if len(missing) == len(GOOGLE_ENV_NAMES):
        return None
    if missing:
        raise ValueError(
            "구글 로그인 설정은 GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI "
            f"셋 다 넣거나 셋 다 비워야 합니다. 비어 있는 칸: {', '.join(missing)}"
        )
    if not _is_allowed_redirect_uri(values["GOOGLE_REDIRECT_URI"]):
        raise ValueError(
            "GOOGLE_REDIRECT_URI 는 https://… 또는 http://localhost… 주소여야 합니다."
        )
    return GoogleSettings(
        client_id=values["GOOGLE_CLIENT_ID"],
        client_secret=values["GOOGLE_CLIENT_SECRET"],
        redirect_uri=values["GOOGLE_REDIRECT_URI"],
    )
