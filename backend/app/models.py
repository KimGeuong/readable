"""DB 표(테이블) 4개를 파이썬 클래스로 정의한 파일.

클래스 하나 = 표 하나, 속성 하나 = 칸(컬럼) 하나.
"""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.clock import utc_now
from app.db import Base


class Library(Base):
    """도서관 정보"""
    __tablename__ = "libraries"

    lib_code: Mapped[str] = mapped_column(String(20), primary_key=True)  # 도서관 코드 (고유)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300), default="")
    homepage: Mapped[str] = mapped_column(String(300), default="")


class Book(Base):
    """책 정보"""
    __tablename__ = "books"

    isbn13: Mapped[str] = mapped_column(String(13), primary_key=True)  # 13자리 ISBN (고유)
    title: Mapped[str] = mapped_column(String(500))
    authors: Mapped[str] = mapped_column(String(500), default="")
    publisher: Mapped[str] = mapped_column(String(200), default="")
    kdc: Mapped[str] = mapped_column(String(20), default="")  # 한국십진분류 (장르 필터에 사용)
    description: Mapped[str] = mapped_column(Text, default="")

    # --- L6 2단계: 실데이터(PM v3 책 CSV)용 칸 "추가만" (결정기록 L6 ②) ---
    # 모두 비워 둘 수 있음(NULL) → 기존 샘플 책 줄은 그대로 두면 됨. 샘플 책은 source_group 이 NULL
    # 채우는 곳: scripts/load_books_csv.py. 이미 있는 DB에는 scripts/create_tables 가 칸을 붙인다
    publication_year_raw: Mapped[str | None] = mapped_column(String(20), default=None)  # 출판연도 글자 그대로 (예: 2003(c1976))
    cover_image_url: Mapped[str | None] = mapped_column(String(500), default=None)  # 표지 주소 원본 그대로 (http 도 그대로, 결정기록 L6 ⑩)
    keywords_merged_json: Mapped[str | None] = mapped_column(Text, default=None)  # 키워드 목록 (JSON 배열 글자)
    detailed_genres_json: Mapped[str | None] = mapped_column(Text, default=None)  # 세부 장르 14개 중 1~n개 (JSON 배열 글자)
    detailed_genres_original_json: Mapped[str | None] = mapped_column(Text, default=None)  # 원래 장르 이름 (보관용, JSON 배열 글자)
    source_group: Mapped[str | None] = mapped_column(String(10), default=None)  # LOW(추천 후보) / HIGH(인기, 추천 제외)
    genre_group_status: Mapped[str | None] = mapped_column(String(30), default=None)  # 장르 근거 구분 (예: best_fit)
    dataset_version: Mapped[str | None] = mapped_column(String(50), default=None)  # 데이터 판 이름 (수요 파일과 맞춰 봄)

    # --- L8 3단계: 장르 버튼 칸 "추가만" (결정기록 L8 ④) ---
    # 이 책이 속한 장르 버튼 = 도서 마스터 major_1~3_genre_id 순서대로 (JSON 배열 글자, 예: ["GB05","GB07"])
    # NULL = 새 도서 마스터로 불러오지 않은 책 (샘플 책 · L6 판). 이미 있는 DB에는 scripts/create_tables 가 붙인다
    # (서버를 켜는 것만으로는 붙지 않음)
    major_genre_ids_json: Mapped[str | None] = mapped_column(Text, default=None)


class Holding(Base):
    """어느 도서관이 어떤 책을 가지고 있는지 (도서관 ↔ 책 연결 표)"""
    __tablename__ = "holdings"

    # (도서관, 책) 쌍이 한 줄을 구분하는 기준 = 복합 기본키
    lib_code: Mapped[str] = mapped_column(ForeignKey("libraries.lib_code"), primary_key=True)
    # index=True: 기본키 순서가 (lib_code, isbn13)라서 "이 책을 가진 도서관" 찾기용 인덱스를 따로 둔다
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13"), primary_key=True, index=True)
    reg_date: Mapped[date | None] = mapped_column(default=None)  # 도서관 등록일
    shelf: Mapped[str | None] = mapped_column(String(100), default=None)  # 서가 위치


class PopularitySnapshot(Base):
    """어느 시점의 인기 대출 목록 (예: 전국 2026-10 순위)"""
    __tablename__ = "popularity_snapshots"
    # 같은 범위·기간에 같은 책이 두 번 들어가지 않게 막는다
    __table_args__ = (UniqueConstraint("scope", "period", "isbn13"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(50))   # 범위 (예: national, 지역, 도서관)
    period: Mapped[str] = mapped_column(String(20))  # 기간 (예: 2026-10)
    # 인기 책은 우리 books 표에 없을 수도 있으므로 외래키를 걸지 않는다
    isbn13: Mapped[str] = mapped_column(String(13), index=True)
    rank: Mapped[int]
    loan_count: Mapped[int | None] = mapped_column(default=None)  # 대출 횟수 (비어도 됨)


# ---------------------------------------------------------------------------
# 로그인용 표 3개 (로그인 L1에서 새로 추가. 위의 표 4개는 바꾸지 않는다)
#   - 시간 칸은 모두 DateTime(timezone=True) = "시간대까지 저장" (PostgreSQL의 timestamptz)
#   - 시간은 모두 UTC로 넣는다 (app/clock.py)
# ---------------------------------------------------------------------------


class User(Base):
    """회원 계정"""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)  # 자동 번호
    # 아이디: 같은 값이 두 개 있을 수 없음(unique). 비워 둘 수 있는 이유 = L2 구글 계정은 아이디가 없음
    login_id: Mapped[str | None] = mapped_column(String(20), unique=True, default=None)
    # 비밀번호 "해시"만 저장 (평문 저장 금지). 구글 계정은 비밀번호가 없어서 비워 둘 수 있음
    password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    nickname: Mapped[str] = mapped_column(String(20))
    failed_login_count: Mapped[int] = mapped_column(default=0)  # 연속 로그인 실패 횟수
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)  # 이 시각까지 잠금
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class UserSession(Base):
    """로그인 상태 (로그인 1번 = 1줄). 브라우저 쿠키의 값은 저장하지 않고 그 해시만 저장한다"""
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # ondelete="CASCADE": 사용자 줄이 지워지면 그 사용자의 세션 줄도 DB가 같이 지운다
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # 쿠키 값의 SHA-256 해시 (64글자). 요청마다 이 칸으로 찾으므로 인덱스(unique=True가 만들어 줌)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)  # 만료 시각 (정리할 때 사용)
    remember: Mapped[bool] = mapped_column(default=False)  # "로그인 상태 유지"를 체크했는지


class BookshelfItem(Base):
    """내 책장에 담은 책 (사용자 ↔ 책 연결 표)"""
    __tablename__ = "bookshelf"

    # (사용자, 책) 쌍이 기본키 → 같은 사람이 같은 책을 두 번 담아도 한 줄뿐
    # 사용자가 지워지면 책장 줄도 같이 지운다 (결정기록 11/24 질문 5)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 담은 시각


# ---------------------------------------------------------------------------
# 구글 로그인용 표 1개 (L2에서 새로 추가. 위의 표 7개는 바꾸지 않는다)
# ---------------------------------------------------------------------------


class OAuthAccount(Base):
    """외부 계정(구글)과 우리 회원의 연결 (구글 계정 1개 = 1줄)

    저장하는 것: 어느 회사(provider)의 몇 번 계정(subject)이 우리 몇 번 회원(user_id)인지뿐.
    ⚠️ 구글 토큰(access·refresh·id token), 이메일, 사진 주소 칸은 일부러 만들지 않는다 (작업지시서 0장·3-3).
    """
    __tablename__ = "oauth_accounts"
    # 같은 구글 계정(같은 sub)이 두 줄 생기지 않게 막는다 → 같은 사람이 두 번 들어와도 회원은 1명
    __table_args__ = (UniqueConstraint("provider", "subject"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)  # 자동 번호
    # 회원이 지워지면 이 연결 줄도 DB가 같이 지운다 (sessions·bookshelf 와 같은 규칙)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))  # 어느 회사 계정인지. 지금은 "google" 하나
    subject: Mapped[str] = mapped_column(String(255))  # 구글 고유 번호 sub (바뀌지 않는 계정 번호)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 처음 연결된 시각


# ---------------------------------------------------------------------------
# 추천 구조·ML 규격 Mock 표 1개 (L4에서 새로 추가. 위의 표 8개는 바꾸지 않는다)
# ---------------------------------------------------------------------------


class DemandScore(Base):
    """책마다의 수요 예측 점수 (ML팀 수요 예측 CSV와 같은 칸, 책 1권 = 1줄)

    채우는 곳: scripts/load_demand_csv.py (CSV 전체 교체), scripts/seed_literature_sample.py (가짜 점수)
    쓰는 곳: 추천기 ml_mock 의 최종 점수 = 취향 × TASTE_WEIGHT + 수요 × DEMAND_WEIGHT (L4 4단계)
    """
    __tablename__ = "demand_scores"

    # 책이 지워지면 그 책의 수요 점수 줄도 DB가 같이 지운다 (작업지시서 3-2)
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13", ondelete="CASCADE"), primary_key=True)
    predicted_demand: Mapped[float]  # 앞으로의 대출 수 예측 (0 이상)
    demand_score: Mapped[float]  # 0~1 로 바꾼 수요 점수 (최종 점수 계산에 쓰는 값)
    model_version: Mapped[str] = mapped_column(String(50))  # 예측을 만든 모델 이름·버전
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # 예측을 만든 시각 (UTC)
    prediction_start: Mapped[date]  # 예측 기간 시작일
    prediction_end: Mapped[date]  # 예측 기간 끝일 (start ≤ end)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 불러온 시각 (서버가 넣음)


# ---------------------------------------------------------------------------
# 실데이터 장르별 수요 표 1개 (L6 3단계에서 새로 추가. 위의 표 9개는 바꾸지 않는다, 결정기록 L6 ⑥)
# ---------------------------------------------------------------------------


class GenreDemandScore(Base):
    """책 · 장르마다의 수요 점수 ((책, 장르) 1쌍 = 1줄)

    L6: PM v3 수요 CSV 11칸 그대로 (장르 = 세부 장르 14개 이름, 점수 = 장르 안 상대 위치 0~1)
    L8 3단계 (결정기록 L8 ⑤ ⑥) — 표는 바꾸지 않고 넣는 값만 바뀜:
      - genre = 장르 버튼 ID (GB01~GB07, 책의 major_genre_ids_json 에서)
      - demand_percentile_within_genre: 이름은 percentile이지만 값은 월간 대출량 예측(0 이상 실수)
        (PM 통합 파일 predicted_monthly_demand_selected, 책 하나에 점수 하나 → 그 책의 장르 줄마다 같은 값)
      - 점수가 없는 책은 줄을 만들지 않는다 (0으로 채우지 않음)
    채우는 곳: scripts/load_genre_demand_csv.py (표 전체 교체)
    쓰는 곳: ml_mock 추천기 (실데이터 LOW 책의 수요 점수)
    """
    __tablename__ = "genre_demand_scores"

    # (책, 장르) 쌍이 한 줄을 구분하는 기준 = 복합 기본키. 책이 지워지면 이 줄도 같이 지운다 (demand_scores 와 같은 규칙)
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13", ondelete="CASCADE"), primary_key=True)
    genre: Mapped[str] = mapped_column(String(20), primary_key=True)  # 장르 버튼 ID (L8, 그 책의 major 장르. L6 은 세부 장르 이름)
    # 이름은 percentile이지만 값은 월간 대출량 예측(0 이상 실수) — L8 (L6 은 장르 안 상대 위치 0~1)
    demand_percentile_within_genre: Mapped[float]
    genre_candidate_count: Mapped[int]  # 그 장르의 줄 수 (L8: 넣는 줄 중 그 장르 권수)
    demand_model_version: Mapped[str] = mapped_column(String(60))  # 수요 모델 이름 (L8: selected_ranking_model)
    ranking_population_id: Mapped[str] = mapped_column(String(80))  # 모집단 이름 (L8: "LOW-major")
    dataset_version: Mapped[str] = mapped_column(String(50))  # 책 표의 dataset_version 과 같아야 함
    normalization_version: Mapped[str] = mapped_column(String(40))  # 바꾼 방식 이름 (L8: "none-monthly-demand" = 바꾸지 않음)
    as_of_date: Mapped[date]  # 모델 기준일 (L8: prediction_cutoff)
    prediction_period: Mapped[str] = mapped_column(String(30))  # 대상 기간 글자 (L8 예: 2026-01-01~2026-10-31)
    score_status: Mapped[str] = mapped_column(String(40))  # 점수 상태 (L8: score_source, 예: genre_rank_crosschecked)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 불러온 시각 (서버가 넣음)


# ---------------------------------------------------------------------------
# 도서별 표준 태그 표 1개 (L9 2단계에서 새로 추가. 위의 표들은 바꾸지 않는다, 결정기록 L9 ③)
# ---------------------------------------------------------------------------


class BookTag(Base):
    """책마다 붙은 표준 태그 ((책, 태그) 1쌍 = 1줄) — 추천 결과 카드 해시태그용

    PM book_standard_tags.csv 17칸 중 화면에 쓰는 것만 저장한다.
      - 태그 이름 · 종류(장르/스토리/소재) · 버튼은 태그 사전(app/standard_tags.py)에서 꺼낼 수 있어서 저장하지 않음
        (로더가 사전과 같은지 검사만 함)
      - 근거 글 · 출처 주소 · 점수는 화면에 쓰지 않아서 저장하지 않음
    채우는 곳: scripts/load_book_tags_csv.py (표 전체 교체)
    쓰는 곳: 추천 응답의 hashtags 칸 (L9 3단계)
    """
    __tablename__ = "book_tags"

    # 책이 지워지면 그 책의 태그 줄도 DB가 같이 지운다 (수요 표와 같은 규칙)
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[str] = mapped_column(String(10), primary_key=True)  # 표준 태그 ID (예: G004 · S001 · M001)
    tag_status: Mapped[str] = mapped_column(String(20))  # confirmed(근거로 확인됨) / similar(비슷하다고 계산됨)
    dataset_version: Mapped[str] = mapped_column(String(50))  # 태그 파일 판 이름 (book-tags-sha256-<앞 12글자>)


# ---------------------------------------------------------------------------
# 대출 가능 여부 표 2개 (L10 2단계에서 새로 추가. 위의 표들은 바꾸지 않는다, 결정기록 L10 ②)
#   - scripts/create_tables 로만 만든다 (서버를 켜는 것만으로는 생기지 않음)
#   - 시간 칸은 모두 UTC
# ---------------------------------------------------------------------------


class BookAvailability(Base):
    """책 · 도서관마다 정보나루 bookExist 조회 결과 캐시 (PM 노션 5장 8칸, (책, 도서관) 1쌍 = 1줄)

    성공: 8칸 모두 갱신. 실패: sync_status · last_attempt_at 만 바꾸고
      has_book · loan_available · checked_at · expires_at 은 절대 덮어쓰지 않는다 (한 번도 성공 못 하면 null)
    books 외래키를 걸지 않는 이유: 책 표를 통째로 다시 넣어도 캐시가 막지 않게 (결정기록 L10 ②)
    lib_code 는 정보나루 도서관 코드(111467). libraries 표의 임시 코드(MAPO_CENTRAL)와 달라서 연결하지 않음
    """
    __tablename__ = "book_availability"

    isbn13: Mapped[str] = mapped_column(String(13), primary_key=True)
    lib_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    has_book: Mapped[str | None] = mapped_column(String(1), default=None)  # 마지막 성공 값 Y/N (소장)
    loan_available: Mapped[str | None] = mapped_column(String(1), default=None)  # 마지막 성공 값 Y/N (전날 기준 대출 가능)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)  # 마지막 성공 시각
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)  # 성공 값 만료 = checked_at + 12시간
    sync_status: Mapped[str] = mapped_column(String(10))  # 마지막 시도 결과: success / failed
    last_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # 마지막 시도 시각 (성공 · 실패 모두)


class AvailabilityCallCount(Base):
    """하루에 정보나루를 몇 번 불렀는지 (하루 = 한국 시간 0시 기준 날짜, 1일 = 1줄)

    부르기 "전에" 한 칸 올린다 → 실패한 호출 · 재시도도 센다. 상한(DATA4LIBRARY_DAILY_LIMIT)에 닿으면 더 부르지 않음 (3단계)
    """
    __tablename__ = "availability_call_counts"

    day: Mapped[date] = mapped_column(primary_key=True)  # 한국 시간 날짜
    call_count: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 마지막으로 센 시각


# ---------------------------------------------------------------------------
# 추천 반응 표 1개 (L11.2 2단계에서 새로 추가. 위의 표들은 바꾸지 않는다, 결정기록 L11.2 ①)
#   - scripts/create_tables 로만 만든다 (서버를 켜는 것만으로는 생기지 않음)
# ---------------------------------------------------------------------------

# 반응 3가지 (화면 글자: 별로예요 / 보통이에요 / 좋아요)
FEEDBACK_REACTIONS = ("negative", "neutral", "positive")


class RecommendationFeedback(Base):
    """회원이 상세 화면에서 남긴 책 반응 (회원 1명 · 책 1권 = 1줄)

    저장하지 않는 것: 검색 문장 · 취향 선택값 · IP · 브라우저 정보 (작업지시서 1장)
    쓰는 곳: 집계 스크립트만 (추천 순위 · 점수에는 쓰지 않음)
    """
    __tablename__ = "recommendation_feedback"
    __table_args__ = (
        # 같은 회원이 같은 책에 두 줄을 만들 수 없게 DB 가 막는다 (동시에 두 번 눌러도 한 줄)
        UniqueConstraint("user_id", "isbn13", name="uq_feedback_user_isbn"),
        # 코드에 실수가 있어도 이상한 값이 들어가지 않게 DB 에서도 검사 (CHECK 제약)
        CheckConstraint("reaction IN ('negative', 'neutral', 'positive')", name="ck_feedback_reaction"),
        CheckConstraint("displayed_rank IS NULL OR (displayed_rank >= 1 AND displayed_rank <= 5)", name="ck_feedback_rank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)  # 자동 번호
    # 회원이 탈퇴하면 반응 줄도 DB 가 같이 지운다 (sessions · bookshelf 와 같은 규칙)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # 책 표에 있는 책만 (삭제 규칙 없음 = bookshelf 와 같음)
    isbn13: Mapped[str] = mapped_column(ForeignKey("books.isbn13"))
    reaction: Mapped[str] = mapped_column(String(10))  # negative / neutral / positive
    displayed_rank: Mapped[int | None] = mapped_column(SmallInteger, default=None)  # 결과에서 연 상세만 1~5, 아니면 비움
    recommender: Mapped[str] = mapped_column(String(20))  # 누른 때 서버의 RECOMMENDER (mock · ml_mock · ai)
    dataset_version: Mapped[str | None] = mapped_column(String(50), default=None)  # 누른 때 그 책의 데이터 판
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 처음 누른 시각
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 마지막으로 바꾼 시각


# ---------------------------------------------------------------------------
# 저장한 취향 표 1개 (L11.4 2단계에서 새로 추가. 위의 표들은 바꾸지 않는다, 결정기록 L11.4 ①)
#   - scripts/create_tables 로만 만든다 (서버를 켜는 것만으로는 생기지 않음)
# ---------------------------------------------------------------------------

# 저장 모양의 판 번호. preferences_json 의 모양을 나중에 바꾸면 이 숫자를 올린다
#   (읽을 때 모르는 판이면 "저장한 것 없음"으로 본다, 결정기록 L11.4 ⑤)
SAVED_PREFERENCES_SCHEMA_VERSION = 1


class SavedPreferences(Base):
    """회원이 "내 취향 저장" 버튼으로 저장한 취향 (회원 1명 = 1줄, 저장하면 통째로 덮어씀)

    preferences_json 예: {"genres":["GB03","GB01"],"moods":["SB02"],"topics":[]}
      - API 요청 모양 그대로. 장르는 배열 순서가 곧 순위 (0번째가 1순위)
    저장하지 않는 것: 검색 문장 · IP · 브라우저 정보 (작업지시서 0장)
    쓰는 곳: 취향 모달의 "불러오기"만 (추천 순위 · 점수에는 쓰지 않음)
    """
    __tablename__ = "saved_preferences"

    # 회원 번호가 곧 이 표의 키 → 회원 1명에 1줄만. 탈퇴하면 DB 가 같이 지운다 (sessions · bookshelf 와 같은 규칙)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    preferences_json: Mapped[str] = mapped_column(Text)  # 고른 버튼 ID (JSON 글자)
    schema_version: Mapped[int] = mapped_column(SmallInteger, default=SAVED_PREFERENCES_SCHEMA_VERSION)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)  # 마지막으로 저장한 시각
