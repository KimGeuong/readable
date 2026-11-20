"""FastAPI 앱의 시작점. 각 기능(router)을 하나로 모은다."""
from fastapi import FastAPI

from app.routers import books, health, libraries, recommend

app = FastAPI(title="읽어볼래 API", version="0.1.0")

app.include_router(health.router)
app.include_router(recommend.router)
app.include_router(books.router)
app.include_router(libraries.router)
