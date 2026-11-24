"""DB에 "아직 없는 표"만 만드는 스크립트 (로그인 L1에서 추가).

실행
    Docker:    docker compose exec api python -m scripts.create_tables
    내 PC:     .venv\\Scripts\\python -m scripts.create_tables   (backend 폴더에서)

- models.py에 정의된 표 중 DB에 없는 것만 새로 만든다. (create_all 의 기본 동작)
- 이미 있는 표(books, holdings 등)는 칸·데이터 모두 건드리지 않는다.
- 샘플 데이터는 넣지 않는다. 샘플은 scripts.seed_sample 이 따로 넣는다.
- 여러 번 실행해도 안전하다. 두 번째부터는 "새로 만든 표: 없음"이 나온다.
"""
from sqlalchemy import Engine, inspect

from app import models  # noqa: F401  (표 클래스들을 Base에 등록하려고 불러옴)
from app.db import Base, engine


def create_missing_tables(target: Engine) -> tuple[list[str], list[str]]:
    """없는 표만 만들고 (새로 만든 표, 원래 있던 표) 이름 목록을 돌려준다. (테스트에서도 재사용)"""
    before = set(inspect(target).get_table_names())
    # checkfirst=True(기본값): 표마다 "이미 있나?"를 먼저 확인하고 없을 때만 CREATE TABLE
    Base.metadata.create_all(target, checkfirst=True)
    after = set(inspect(target).get_table_names())
    return sorted(after - before), sorted(before)


def main():
    created, existing = create_missing_tables(engine)
    print("새로 만든 표:", ", ".join(created) if created else "없음")
    print("원래 있던 표 (그대로 둠):", ", ".join(existing) if existing else "없음")


if __name__ == "__main__":
    main()
