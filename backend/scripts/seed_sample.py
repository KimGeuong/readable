"""[샘플] DB에 표를 만들고 가짜 샘플 데이터를 넣는 스크립트.

실행 (backend 폴더에서):
    .venv\\Scripts\\python -m scripts.seed_sample

- 표가 없으면 새로 만든다.
- 여러 번 실행해도 같은 데이터가 중복으로 쌓이지 않는다.
"""
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app import mock_data
from app.db import Base, SessionLocal, engine
from app.models import Book, Holding, Library, PopularitySnapshot


def seed(db: Session):
    """[샘플] 데이터를 세션에 넣고 확정한다. (테스트에서도 같은 함수를 재사용)"""
    # merge = 기본키가 같으면 덮어쓰고, 없으면 새로 넣는다 → 중복 방지
    for row in mock_data.LIBRARIES:
        db.merge(Library(**row))
    for row in mock_data.BOOKS:
        db.merge(Book(**row))
    db.flush()  # 도서관/책을 먼저 저장해야 holdings의 외래키 검사를 통과한다
    for row in mock_data.HOLDINGS:
        db.merge(Holding(**row))

    # 인기 목록은 기본키가 자동 번호라서, 샘플 범위를 지우고 다시 넣는다
    db.execute(delete(PopularitySnapshot).where(PopularitySnapshot.scope.like("sample-%")))
    for row in mock_data.POPULARITY:
        db.add(PopularitySnapshot(**row))

    db.commit()


def main():
    # models.py에 정의된 표 4개를 DB에 만든다 (이미 있으면 건너뜀)
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        seed(db)

    print(
        "[샘플] 데이터 넣기 완료:",
        f"도서관 {len(mock_data.LIBRARIES)}, 책 {len(mock_data.BOOKS)},",
        f"소장 {len(mock_data.HOLDINGS)}, 인기 {len(mock_data.POPULARITY)}",
    )


if __name__ == "__main__":
    main()
