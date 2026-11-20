"""도서관 목록 API"""
from fastapi import APIRouter

from app import mock_data
from app.schemas import Library

router = APIRouter(prefix="/api")


@router.get("/libraries", response_model=list[Library])
def list_libraries():
    # 도서관이 하나도 없으면 빈 배열 [] 이 그대로 반환된다
    return mock_data.LIBRARIES
