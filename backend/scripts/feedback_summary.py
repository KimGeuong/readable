"""추천 반응 집계 스크립트 (L11.2 4단계, 결정기록 L11.2 ⑥) — 읽기만 한다

실행
    Docker:    docker compose exec api python -m scripts.feedback_summary
    내 PC:     .venv\\Scripts\\python -m scripts.feedback_summary   (backend 폴더에서)

보여 주는 것: 전체 건수 · 반응별 건수와 비율 · recommender(추천 방식)별 반응 건수
보여 주지 않는 것: 회원 번호 · 아이디 · 닉네임 · 책 번호 (누가 무엇을 눌렀는지는 필요 없음, PM 확정 "숫자만")
- DB 에 아무것도 쓰지 않는다 (SELECT 만, 끝나면 되감기. PostgreSQL 에서는 "읽기 전용 거래"로 한 번 더 막음)
- 관리자 화면 대신 이 숫자를 PM 에게 전달한다 (학습에 쓸지는 아직 미정)
"""
import argparse

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import RecommendationFeedback

# 화면 글자와 같은 이름, 보여 주는 순서 (좋아요 → 보통이에요 → 별로예요)
REACTION_LABELS = [("positive", "좋아요"), ("neutral", "보통이에요"), ("negative", "별로예요")]


def summarize(db: Session) -> dict:
    """반응을 세어 숫자만 돌려준다 {"total", "by_reaction": {반응: 건수}, "by_recommender": {추천 방식: {반응: 건수}}}"""
    rows = db.execute(
        select(RecommendationFeedback.recommender, RecommendationFeedback.reaction, func.count())
        .group_by(RecommendationFeedback.recommender, RecommendationFeedback.reaction)
    ).all()
    by_reaction = {value: 0 for value, _ in REACTION_LABELS}
    by_recommender: dict[str, dict[str, int]] = {}
    for recommender, reaction, count in rows:
        by_reaction[reaction] = by_reaction.get(reaction, 0) + count
        by_recommender.setdefault(recommender, {value: 0 for value, _ in REACTION_LABELS})[reaction] = count
    return {"total": sum(by_reaction.values()), "by_reaction": by_reaction, "by_recommender": by_recommender}


def format_summary(summary: dict) -> list[str]:
    """집계 숫자 → 화면에 찍을 줄들 (회원 · 책 정보는 애초에 summary 에 없음)"""
    lines = ["추천 반응 집계 (읽기 전용)"]
    total = summary["total"]
    if total == 0:
        lines.append("아직 반응이 없어요")
        return lines

    lines.append(f"전체 {total}건")
    for value, label in REACTION_LABELS:
        count = summary["by_reaction"].get(value, 0)
        lines.append(f"  {label}({value}) {count}건 {count / total * 100:.1f}%")

    lines.append("recommender 별")
    # 많은 순, 같으면 이름 순
    ordered = sorted(summary["by_recommender"].items(), key=lambda item: (-sum(item[1].values()), item[0]))
    for recommender, counts in ordered:
        parts = " · ".join(f"{label} {counts.get(value, 0)}" for value, label in REACTION_LABELS)
        lines.append(f"  {recommender} 전체 {sum(counts.values())} · {parts}")
    return lines


def main(argv: list[str] | None = None, session_factory=None) -> int:
    """명령줄 실행. 성공 0. session_factory 는 테스트에서 메모리 DB를 넘길 때만 쓴다"""
    argparse.ArgumentParser(description="추천 반응을 세어 숫자만 보여 준다 (DB 에 쓰지 않음)").parse_args(argv)

    if session_factory is None:
        from app.db import SessionLocal  # 실제 DB는 여기서만 연결

        session_factory = SessionLocal

    with session_factory() as db:
        try:
            if db.get_bind().dialect.name == "postgresql":
                db.execute(text("SET TRANSACTION READ ONLY"))  # 고정 문장 (사용자 입력 없음)
            summary = summarize(db)
        finally:
            db.rollback()  # 읽기만 했으므로 확정할 것이 없음

    for line in format_summary(summary):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
