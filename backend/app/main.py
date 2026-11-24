"""FastAPI 앱의 시작점. 각 기능(router)을 하나로 모은다."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_cors_origins, get_recommender_name
from app.recommender import build_recommender
from app.routers import auth, books, health, libraries, recommend


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버가 켜질 때 한 번만 실행: .env 의 RECOMMENDER 값으로 추천기를 만들어 보관
    app.state.recommender = build_recommender(get_recommender_name())
    yield
    # (yield 아래는 서버가 꺼질 때 실행. 지금은 정리할 것이 없음)


app = FastAPI(title="읽어볼래 API", version="0.1.0", lifespan=lifespan)

# CORS: 다른 주소(프론트엔드 http://localhost:5173)의 화면이 브라우저에서 이 API를 부를 수 있게 허락
#   - 허용 주소는 .env 의 CORS_ALLOW_ORIGINS (없으면 http://localhost:5173)
#   - 이 API가 쓰는 GET, POST 만 허용
#   - 로그인 쿠키를 쓰지 않으므로 allow_credentials=False
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False,
)

app.include_router(health.router)
app.include_router(recommend.router)
app.include_router(books.router)
app.include_router(libraries.router)
app.include_router(auth.router)  # 로그인 L1: /api/auth/...
