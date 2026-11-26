"""ML 규격 Mock 추천기 MlMockRecommender (RECOMMENDER=ml_mock, L4 4단계 → L5 3단계 노션 이름)

흐름
  1) 설문 + 추가 질문 답으로 취향 모델 요청을 만든다 (build_taste_request: query/genres/moods/keywords/…)
  2) 취향 모델(TasteModel)에 후보 최대 50권을 받는다 (지금은 MockTasteModel)
  3) 응답 검사 (check_taste_output: 하나라도 어기면 전체 거절 → TasteOutputError → router 가 503)
  4) 소장 · 인기 제외 · 장르 · 도서관 규칙으로 한 번 더 거름 (filter_candidates, genre · 도서관은 AI에 안 보냄)
  5) demand_scores 표와 합친다 → 수요 점수가 없는 책은 뺀다 (ML팀 규칙)
  6) 최종 점수 = TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요 (소수 둘째 자리)
  7) (최종 ↓, 취향 ↓, isbn ↑) 순으로 top_k 권 (적으면 채우지 않음), 이유 = matched_keywords 가 있을 때만

⚠️ 로그에는 모델 · 데이터 버전 · 후보 수 · 걸린 시간 · 거절한 검사 이름만. 검색 문장 · 답 · 설문 · 키워드는 남기지 않는다.
"""
import logging
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DemandScore
from app.recommender import Recommendation, RecommendContext, filter_candidates
from app.taste_model import TasteModel, TasteOutputError, build_taste_request, check_taste_output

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

        # 1) · 2) 취향 모델 (걸린 시간은 백엔드가 직접 잰다)
        request = build_taste_request(ctx.query, ctx.answers, ctx.preferences)
        raw = self.taste_model.candidates(db, request)
        model_ms = int((time.perf_counter() - started) * 1000)

        # 3) 응답 검사: 하나라도 어기면 전체 거절 (로그에는 검사 이름만)
        try:
            response = check_taste_output(raw)
        except TasteOutputError as error:
            logger.warning("ml_mock 추천: 취향 모델 응답 거절 (%s)", error)
            raise

        # 4) 우리 규칙으로 한 번 더 (진짜 모델이 인기 책 · 미소장 책 · 장르 · 도서관 밖 책을 줘도 빠지게)
        candidates = response.candidates
        allowed = set(filter_candidates(db, [c.isbn13 for c in candidates], genre, lib_codes))
        candidates = [c for c in candidates if c.isbn13 in allowed]

        # 5) 수요 점수: 후보 isbn 으로 한 번에 조회
        isbns = [c.isbn13 for c in candidates]
        demand = dict(db.execute(
            select(DemandScore.isbn13, DemandScore.demand_score).where(DemandScore.isbn13.in_(isbns))
        ).all()) if isbns else {}

        # 6) 최종 점수 (수요 점수가 없는 책은 뺀다)
        scored = []
        for c in candidates:
            demand_score = demand.get(c.isbn13)
            if demand_score is None:
                continue
            final = round(self.taste_weight * c.preference_score + self.demand_weight * demand_score, 2)
            scored.append((final, c))

        # 7) 정렬 → top_k
        scored.sort(key=lambda pair: (-pair[0], -pair[1].preference_score, pair[1].isbn13))
        recs = [
            Recommendation(isbn13=c.isbn13, score=final, reason=make_ml_reason(c.matched_keywords))
            for final, c in scored[:top_k]
        ]

        logger.info(
            "ml_mock 추천: 모델 %s, 데이터 %s, 모델 후보 %d권, 규칙 통과 %d권, 수요 있음 %d권, 모델 %dms, 전체 %dms",
            response.model_version, response.dataset_version, response.candidate_count, len(candidates),
            len(scored), model_ms, int((time.perf_counter() - started) * 1000),
        )
        return recs
