"""도서관 목록 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import crud
from app.db import get_db
from app.schemas import Library

router = APIRouter(prefix="/api")


@router.get("/libraries", response_model=list[Library])
def list_libraries(db: Session = Depends(get_db)):
    # 도서관이 하나도 없으면 빈 배열 [] 이 그대로 반환된다
    return crud.list_libraries(db)
