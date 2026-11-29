"""DB에 "아직 없는 표"만 만드는 스크립트 (로그인 L1에서 추가).

실행
    Docker:    docker compose exec api python -m scripts.create_tables
    내 PC:     .venv\\Scripts\\python -m scripts.create_tables   (backend 폴더에서)

- models.py에 정의된 표 중 DB에 없는 것만 새로 만든다. (create_all 의 기본 동작)
- 이미 있는 표(books, holdings 등)의 데이터는 건드리지 않는다.
- L6 2단계: 이미 있는 표에 models.py 의 칸이 없으면 그 칸만 붙인다 (ALTER TABLE … ADD COLUMN).
  붙이는 칸은 "비워 둘 수 있는(NULL) 칸"만. 기존 칸을 지우거나 이름·타입을 바꾸지 않는다.
- 샘플 데이터는 넣지 않는다. 샘플은 scripts.seed_sample 이 따로 넣는다.
- 여러 번 실행해도 안전하다. 두 번째부터는 "새로 만든 표: 없음", "새로 붙인 칸: 없음"이 나온다.
"""
from sqlalchemy import Engine, inspect, text

from app import models  # noqa: F401  (표 클래스들을 Base에 등록하려고 불러옴)
from app.db import Base, engine


def add_missing_columns(target: Engine) -> list[str]:
    """이미 있는 표에 없는 칸을 붙이고, 붙인 칸 이름("표.칸") 목록을 돌려준다.

    - 비워 둘 수 없는(NOT NULL) 칸이 없으면 기존 줄에 넣을 값이 없어서 붙일 수 없다 → 오류로 멈춤
    - 표 · 칸 이름은 models.py 에서 온 것이라 사용자 입력이 아니다. 그래도 DB 방식대로 따옴표를 씌운다
    """
    insp = inspect(target)
    existing_tables = set(insp.get_table_names())
    quote = target.dialect.identifier_preparer.quote
    added: list[str] = []
    with target.begin() as conn:  # 칸 붙이기를 한 번에 (중간에 실패하면 되돌림)
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # 없는 표는 create_all 이 통째로 만든다
            have = {c["name"] for c in insp.get_columns(table.name)}
            for column in table.columns:
                if column.name in have:
                    continue
                if not column.nullable or column.primary_key:
                    raise RuntimeError(
                        f"{table.name}.{column.name} 칸은 비워 둘 수 없어서 자동으로 붙일 수 없어요."
                    )
                col_type = column.type.compile(dialect=target.dialect)
                conn.execute(text(
                    f"ALTER TABLE {quote(table.name)} ADD COLUMN {quote(column.name)} {col_type}"
                ))
                added.append(f"{table.name}.{column.name}")
    return added


def create_missing_tables(target: Engine) -> tuple[list[str], list[str]]:
    """없는 표만 만들고 (새로 만든 표, 원래 있던 표) 이름 목록을 돌려준다. (테스트에서도 재사용)

    L6 2단계: 원래 있던 표에 없는 칸도 여기서 붙인다 (붙인 칸 목록은 add_missing_columns 가 돌려줌)
    """
    before = set(inspect(target).get_table_names())
    add_missing_columns(target)
    # checkfirst=True(기본값): 표마다 "이미 있나?"를 먼저 확인하고 없을 때만 CREATE TABLE
    Base.metadata.create_all(target, checkfirst=True)
    after = set(inspect(target).get_table_names())
    return sorted(after - before), sorted(before)


def main():
    added = add_missing_columns(engine)
    created, existing = create_missing_tables(engine)
    print("새로 만든 표:", ", ".join(created) if created else "없음")
    print("원래 있던 표 (데이터 그대로 둠):", ", ".join(existing) if existing else "없음")
    print("새로 붙인 칸:", ", ".join(added) if added else "없음")


if __name__ == "__main__":
    main()
