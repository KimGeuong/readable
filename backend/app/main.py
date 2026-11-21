"""FastAPI 앱의 시작점. 각 기능(router)을 하나로 모은다."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_recommender_name
from app.recommender import build_recommender
from app.routers import books, health, libraries, recommend


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버가 켜질 때 한 번만 실행: .env 의 RECOMMENDER 값으로 추천기를 만들어 보관
    app.state.recommender = build_recommender(get_recommender_name())
    yield
    # (yield 아래는 서버가 꺼질 때 실행. 지금은 정리할 것이 없음)


app = FastAPI(title="읽어볼래 API", version="0.1.0", lifespan=lifespan)

app.include_router(health.router)
app.include_router(recommend.router)
app.include_router(books.router)
app.include_router(libraries.router)
