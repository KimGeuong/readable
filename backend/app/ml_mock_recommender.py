"""ML 규격 Mock 추천기 MlMockRecommender (RECOMMENDER=ml_mock, L4 4단계 · 작업지시서 3-1 · 3-6)

흐름
  1) 취향 모델(TasteModel)에 후보 최대 50권을 받는다 (지금은 MockTasteModel)
  2) 모델 출력 검사 (check_taste_output: 이상한 줄은 버림)
  3) 소장 · 인기 제외 · 장르 · 도서관 규칙으로 한 번 더 거름 (filter_candidates, 결정기록 11/26 L4 1단계)
  4) demand_scores 표와 합친다 → 수요 점수가 없는 책은 뺀다 (ML팀 규칙)
  5) 최종 점수 = TASTE_WEIGHT × 취향 + DEMAND_WEIGHT × 수요 (소수 둘째 자리)
  6) (최종 ↓, 취향 ↓, isbn ↑) 순으로 top_k 권 (적으면 채우지 않음), 이유 = 일치 키워드 문장

언어권 · 형식을 골랐으면 router 가 후보 50권을 받아 kdc 규칙으로 한 번 더 거른다 (L3 그대로).
⚠️ 로그에는 모델 버전 · 후보 수 · 걸린 시간만. 검색 문장 · 답 · 설문 · 키워드는 남기지 않는다.
"""
import logging
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.literature_rules import CANDIDATE_LIMIT
from app.models import DemandScore
from app.recommender import Recommendation, RecommendContext, filter_candidates
from app.taste_model import TasteModel, TasteRequest, check_taste_output

logger = logging.getLogger(__name__)

REASON_KEYWORD_COUNT = 3  # 이유 문장에 넣는 키워드 최대 개수
# 숫자(\d: 전각 숫자 등 모든 숫자) · 퍼센트(% · 전각 ％ · 아랍 ٪)가 들어간 키워드는 이유에 넣지 않음 (PM 6.2)
NUMBER_LIKE = re.compile(r"[\d%％٪]")


def make_ml_reason(keywords: list[str]) -> str | None:
    """[샘플] 추천 이유. 키워드가 없으면 None → router 의 기본 문장

    확률 · 퍼센트처럼 보이는 숫자는 넣지 않는다 (진짜 추천처럼 보이지 않게, PM 6.2)
    """
    shown = [k for k in keywords if not NUMBER_LIKE.search(k)][:REASON_KEYWORD_COUNT]
    if not shown:
        return None
    return f"[샘플] 취향 키워드 '{' · '.join(shown)}'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"


class MlMockRecommender:
    """취향 모델 + 수요 점수를 합치는 추천기 (Recommender 약속을 지킴)"""

    def __init__(self, taste_model: TasteModel, taste_weight: float, demand_weight: float):
        self.taste_model = taste_model
        self.taste_weight = taste_weight
        self.demand_weight = demand_weight

    def recommend(self, db: Session, query, genre, lib_codes, top_k, *, context: RecommendContext | None = None):
        started = time.perf_counter()
        # context 가 없으면(다른 곳에서 부를 때) 받은 문장만으로
        ctx = context or RecommendContext(query=query)

        # 1) 취향 모델
        response = self.taste_model.candidates(db, TasteRequest(
            query=ctx.query, answers=ctx.answers, preferences=ctx.preferences,
            genre=genre, lib_codes=lib_codes, max_candidates=CANDIDATE_LIMIT,
        ))
        # 2) 모델 출력 검사
        items = check_taste_output(response.items)
        # 3) 우리 규칙으로 한 번 더 (진짜 모델이 인기 책 · 미소장 책을 줘도 빠지게)
        allowed = set(filter_candidates(db, [i.isbn13 for i in items], genre, lib_codes))
        items = [i for i in items if i.isbn13 in allowed]

        # 4) 수요 점수: 후보 isbn 으로 한 번에 조회
        isbns = [i.isbn13 for i in items]
        demand = dict(db.execute(
            select(DemandScore.isbn13, DemandScore.demand_score).where(DemandScore.isbn13.in_(isbns))
        ).all()) if isbns else {}

        # 5) 최종 점수 (수요 점수가 없는 책은 뺀다)
        scored = []
        for item in items:
            demand_score = demand.get(item.isbn13)
            if demand_score is None:
                continue
            final = round(self.taste_weight * item.taste_score + self.demand_weight * demand_score, 2)
            scored.append((final, item))

        # 6) 정렬 → top_k
        scored.sort(key=lambda pair: (-pair[0], -pair[1].taste_score, pair[1].isbn13))
        recs = [
            Recommendation(isbn13=item.isbn13, score=final, reason=make_ml_reason(item.keywords))
            for final, item in scored[:top_k]
        ]

        logger.info(
            "ml_mock 추천: 모델 %s, 모델 후보 %d권, 검사·규칙 통과 %d권, 수요 있음 %d권, 모델 %dms, 전체 %dms",
            response.model_version, len(response.items), len(items), len(scored),
            response.inference_ms, int((time.perf_counter() - started) * 1000),
        )
        return recs
