"""FastAPI 앱의 시작점. 각 기능(router)을 하나로 모은다."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clarifier import build_clarifier
from app.config import (
    get_clarifier_name,
    get_cookie_secure,
    get_cors_origins,
    get_genre_fill,
    get_google_settings,
    get_library_api_settings,
    get_recommender_name,
    get_score_weights,
)
from app.log_filter import install_access_log_filter
from app.origin_check import OriginCheckMiddleware
from app.recommender import build_recommender
from app.search_store import SearchStore
from app.routers import (
    auth,
    availability,
    books,
    bookshelf,
    feedback,
    google_auth,
    health,
    libraries,
    preferences,
    recommend,
    saved_preferences,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # L4: .env 의 TASTE_WEIGHT · DEMAND_WEIGHT 가 0~1 숫자가 아니거나 합이 1 이 아니면 서버가 켜지지 않음
    #   (RECOMMENDER 와 상관없이 항상 검사. 둘 다 없으면 0.8 / 0.2)
    get_score_weights()
    # L5: .env 의 GENRE_FILL 이 split · sequential 이 아니면 서버가 켜지지 않음 (없으면 split).
    #   장르 채우기는 아직 추천 흐름에 연결하지 않았지만, 오타는 지금부터 바로 알 수 있게
    get_genre_fill()
    # 서버가 켜질 때 한 번만 실행: .env 의 RECOMMENDER 값으로 추천기를 만들어 보관 (mock · ml_mock)
    app.state.recommender = build_recommender(get_recommender_name())
    # L11.1: "같은 취향으로 다른 책 보기"용 후보 기억 (서버 메모리 — 서버를 다시 켜면 비어서 시작)
    app.state.search_store = SearchStore()
    # L3: .env 의 CLARIFIER 값(없으면 mock)으로 추가 질문 판단기를 만들어 보관. 모르는 이름이면 서버가 켜지지 않음
    app.state.clarifier = build_clarifier(get_clarifier_name())
    # .env 의 COOKIE_SECURE 에 오타가 있으면 첫 로그인 때가 아니라 서버가 켜질 때 바로 알 수 있게 (로그인 L1)
    get_cookie_secure()
    # 구글 로그인(L2): .env 의 GOOGLE_… 셋 중 일부만 있거나 돌아올 주소가 틀리면 서버가 켜질 때 바로 멈춘다
    #   (셋 다 없으면 구글 로그인만 꺼지고 서버는 그대로 켜진다)
    get_google_settings()
    # L10: 정보나루 하루 상한(DATA4LIBRARY_DAILY_LIMIT)이 1~30000 정수가 아니거나 키에 이상한 글자가 있으면 멈춘다
    #   (키가 비어 있으면 대출 상태 기능만 꺼지고 서버는 그대로 켜진다)
    get_library_api_settings()
    yield
    # (yield 아래는 서버가 꺼질 때 실행. 지금은 정리할 것이 없음)


app = FastAPI(title="읽어볼래 API", version="0.1.0", lifespan=lifespan)

# 구글 로그인(L2): uvicorn 접속 로그에서 /api/auth/google/... 주소의 ? 뒤(code·state)를 가린다 (app/log_filter.py)
install_access_log_filter()

# CORS: 다른 주소(프론트엔드 http://localhost:5173)의 화면이 브라우저에서 이 API를 부를 수 있게 허락
#   - 허용 주소는 .env 의 CORS_ALLOW_ORIGINS (없으면 http://localhost:5173)
#   - 이 API가 쓰는 GET, POST 만 허용
#   - allow_credentials=False: 다른 주소에서는 쿠키를 붙여 부를 수 없다.
#     로그인 쿠키는 화면과 API를 "같은 주소"로 쓸 때만 붙는다 (개발: Vite 프록시, 배포: Nginx. 결정기록 11/24)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False,
)

# 요청 출처 검사 (로그인 L1): 로그인·책장 API의 POST·DELETE는 허용 주소(CORS와 같은 목록)에서 온 것만
app.add_middleware(OriginCheckMiddleware, allowed_origins=get_cors_origins())

app.include_router(health.router)
app.include_router(recommend.router)
app.include_router(books.router)
app.include_router(libraries.router)
app.include_router(auth.router)  # 로그인 L1: /api/auth/...
app.include_router(bookshelf.router)  # 로그인 L1: /api/bookshelf
app.include_router(google_auth.router)  # 구글 로그인 L2: /api/auth/google/...
app.include_router(preferences.router)  # 추가 질문 L3: /api/preferences/clarify
app.include_router(availability.router)  # 대출 가능 여부 L10: /api/availability
app.include_router(feedback.router)  # 추천 반응 L11.2: /api/feedback/{isbn13}
app.include_router(saved_preferences.router)  # 저장한 취향 L11.4: /api/saved-preferences
