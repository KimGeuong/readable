"""ML 규격 Mock 추천기 MlMockRecommender (RECOMMENDER=ml_mock, L4 4단계 → L5 3단계 노션 이름 → L6 5단계 실데이터)

흐름
  1) 설문 + 추가 질문 답으로 취향 모델 요청을 만든다 (build_taste_request: query/genres/moods/keywords/…)
  2) 취향 모델(TasteModel)에 후보 최대 50권을 받는다 (지금은 MockTasteModel)
     L6 5단계: 세부 장르를 골랐으면 **장르마다 따로** 부른다 (genres=[그 장르 하나], 최대 3번 × 50권, 결정기록 L6 ⑰)
       → 받은 후보를 합칠 때 같은 isbn 은 한 번만 (먼저 부른 = 더 높은 순위 장르 쪽 값)
  3) 응답 검사 (check_taste_output: 한 번이라도 어기면 전체 거절 → TasteOutputError → router 가 503)
  4) 소장 · 인기 제외 · HIGH 제외 · KDC 장르 · 도서관 규칙으로 한 번 더 거름 (filter_candidates)
  5) 수요 점수 (수요 점수가 없는 책은 뺀다) — L6 5단계, 결정기록 L6 ⑨
       - 실데이터 LOW 책: genre_demand_scores 표 (책 · 장르마다 점수)
           · 세부 장르를 골랐으면: 그 책이 맡는 장르(= 고른 장르 중 그 책이 가진 가장 높은 순위 장르)의 점수
             그 장르에 점수가 없으면 뺀다
           · 안 골랐으면: 그 책이 가진 장르 점수들의 평균 (있는 점수끼리)
       - 샘플 책(source_group 없음): 예전처럼 demand_scores 표 (L4)
  6) 최종 점수 = TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요 (소수 둘째 자리)
  7) 고르기
       - 세부 장르를 골랐으면: genre_fill.fill_by_genre (GENRE_FILL, 기본 split: 5 / 3·2 / 3·1·1, 무관한 책으로 채우지 않음)
       - 안 골랐으면: 장르 배분 없이 점수 순 top_k 권
     어느 쪽이든 같은 책은 한 번만, 최종 점수 ↓ → isbn ↑ (L6: 예전의 "취향 ↓" 단계는 뺌, 김경 결정 11/29)
  이유 = matched_keywords 가 있을 때만. 앞머리는 [샘플] 책 "[샘플]", 실데이터 책 "[시험용]" (L6 7단계)

⚠️ 로그에는 모델 · 데이터 버전 · 후보 수 · 걸린 시간 · 거절한 검사 이름만. 검색 문장 · 답 · 설문 · 키워드는 남기지 않는다.
"""
import logging
import re
import time
from collections import defaultdict
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.genre_fill import DEFAULT_GENRE_FILL, fill_by_genre
from app.models import Book, DemandScore, GenreDemandScore
from app.recommender import (
    SAMPLE_REASON_LABEL,
    SOURCE_GROUP_LOW,
    Recommendation,
    RecommendContext,
    filter_candidates,
    json_list,
    reason_label,
)
from app.taste_model import TasteModel, TasteOutputError, TasteRequest, build_taste_request, check_taste_output

logger = logging.getLogger(__name__)

REASON_KEYWORD_COUNT = 3  # 이유 문장에 넣는 키워드 최대 개수
# 숫자(\d: 전각 숫자 등 모든 숫자) · 퍼센트(% · 전각 ％ · 아랍 ٪)가 들어간 키워드는 이유에 넣지 않음 (PM 6.2)
NUMBER_LIKE = re.compile(r"[\d%％٪]")


def make_ml_reason(keywords: list[str], label: str = SAMPLE_REASON_LABEL) -> str | None:
    """[샘플] 추천 이유. 키워드가 없으면 None → router 의 기본 문장

    확률 · 퍼센트처럼 보이는 숫자는 넣지 않는다 (진짜 추천처럼 보이지 않게, PM 6.2)
    label: 앞머리. 기본 [샘플], L6 7단계: 실데이터 책은 [시험용] (reason_label)
    """
    shown = [k for k in keywords if not NUMBER_LIKE.search(k)][:REASON_KEYWORD_COUNT]
    if not shown:
        return None
    return f"{label} 취향 키워드 '{' · '.join(shown)}'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)"


def assigned_genre(book_genres: list[str], selected: list[str]) -> str | None:
    """책이 결과에서 맡는 장르: 고른 장르(순위 순) 중 그 책이 가진 첫 번째. 하나도 없으면 None (결정기록 L6 ⑨-1)"""
    return next((g for g in selected if g in book_genres), None)


def pick_demand(
    book_genres: list[str], scores_by_genre: dict[str, float], selected: list[str]
) -> float | None:
    """실데이터 책 한 권의 수요 점수 (없으면 None → 추천에서 뺀다)

    - 장르를 골랐으면: 맡는 장르의 점수 (그 장르 점수가 없으면 None, 결정기록 L6 ⑨-2)
    - 안 골랐으면: 그 책이 가진 장르들의 점수 평균 (있는 점수끼리, 하나도 없으면 None)
    """
    if selected:
        genre = assigned_genre(book_genres, selected)
        return scores_by_genre.get(genre) if genre is not None else None
    values = [scores_by_genre[g] for g in book_genres if g in scores_by_genre]
    return sum(values) / len(values) if values else None


class MlMockRecommender:
    """취향 모델 + 수요 점수를 합치는 추천기 (Recommender 약속을 지킴)"""

    def __init__(self, taste_model: TasteModel, taste_weight: float, demand_weight: float,
                 genre_fill: str = DEFAULT_GENRE_FILL):
        self.taste_model = taste_model
        self.taste_weight = taste_weight
        self.demand_weight = demand_weight
        self.genre_fill = genre_fill  # GENRE_FILL (split / sequential)

    def _demand_scores(
        self, db: Session, isbns: list[str], selected: list[str]
    ) -> tuple[dict[str, float], dict[str, list[str]], dict[str, str | None]]:
        """후보마다 수요 점수 {isbn13: 점수} (없는 책은 빠짐) + 책마다 세부 장르 {isbn13: [장르]}
        + 책마다 source_group {isbn13: LOW / None} (이유 앞머리용)"""
        if not isbns:
            return {}, {}, {}
        books = db.execute(
            select(Book.isbn13, Book.source_group, Book.detailed_genres_json).where(Book.isbn13.in_(isbns))
        ).all()
        genres_of = {isbn13: json_list(genres_json) for isbn13, _, genres_json in books}
        source_of = {isbn13: source_group for isbn13, source_group, _ in books}
        real = [isbn13 for isbn13, source_group, _ in books if source_group == SOURCE_GROUP_LOW]
        sample = [isbn13 for isbn13, source_group, _ in books if source_group is None]

        demand: dict[str, float] = {}
        # 실데이터 LOW 책: 책 · 장르마다 점수를 한 번에 조회 → 규칙대로 하나 고르기
        by_book: dict[str, dict[str, float]] = defaultdict(dict)
        if real:
            for isbn13, genre, score in db.execute(
                select(GenreDemandScore.isbn13, GenreDemandScore.genre, GenreDemandScore.demand_percentile_within_genre)
                .where(GenreDemandScore.isbn13.in_(real))
            ):
                by_book[isbn13][genre] = score
        for isbn13 in real:
            score = pick_demand(genres_of[isbn13], by_book.get(isbn13, {}), selected)
            if score is not None:
                demand[isbn13] = score
        # 샘플 책: 예전 demand_scores 표 (L4 그대로)
        if sample:
            demand.update(db.execute(
                select(DemandScore.isbn13, DemandScore.demand_score).where(DemandScore.isbn13.in_(sample))
            ).all())
        return demand, genres_of, source_of

    def recommend(self, db: Session, query, genre, lib_codes, top_k, *, context: RecommendContext | None = None):
        started = time.perf_counter()
        # context 가 없으면(다른 곳에서 부를 때) 받은 문장만으로
        ctx = context or RecommendContext(query=query)
        selected = list((ctx.preferences or {}).get("genres") or [])  # 고른 세부 장르 (순서 = 순위)

        # 1) · 2) · 3) 취향 모델 → 응답 검사 (걸린 시간은 백엔드가 직접 잰다)
        request = build_taste_request(ctx.query, ctx.answers, ctx.preferences)
        responses = [self._ask_taste_model(db, r) for r in self._requests_per_genre(request)]
        model_ms = int((time.perf_counter() - started) * 1000)

        # 장르마다 받은 후보를 합친다: 같은 isbn 은 한 번만 — 먼저 부른(= 더 높은 순위) 장르 쪽 값을 남김
        candidates, seen = [], set()
        for response in responses:
            for c in response.candidates:
                if c.isbn13 not in seen:
                    seen.add(c.isbn13)
                    candidates.append(c)
        model_count = sum(r.candidate_count for r in responses)

        # 4) 우리 규칙으로 한 번 더 (진짜 모델이 인기 책 · HIGH · 미소장 책 · 장르 · 도서관 밖 책을 줘도 빠지게)
        allowed = set(filter_candidates(db, [c.isbn13 for c in candidates], genre, lib_codes))
        candidates = [c for c in candidates if c.isbn13 in allowed]

        # 5) 수요 점수 · 6) 최종 점수 (수요 점수가 없는 책은 뺀다)
        demand, genres_of, source_of = self._demand_scores(db, [c.isbn13 for c in candidates], selected)
        final_of: dict[str, float] = {}
        by_isbn = {}
        for c in candidates:
            demand_score = demand.get(c.isbn13)
            if demand_score is None:
                continue  # 수요 점수가 없는 책 (실데이터: 수요 행 없음 · 맡는 장르 점수 없음)
            final_of[c.isbn13] = round(self.taste_weight * c.preference_score + self.demand_weight * demand_score, 2)
            by_isbn[c.isbn13] = c

        # 7) 고르기: 장르를 골랐으면 장르 채우기, 아니면 점수 순 (둘 다 최종 점수 ↓ → isbn ↑, 같은 책은 한 번만)
        scored = list(final_of.items())
        if selected:
            picked = fill_by_genre(scored, genres_of, selected, top_k, self.genre_fill)
        else:
            picked = sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:top_k]
        recs = [
            Recommendation(
                isbn13=isbn13, score=final,
                # 이유 앞머리: [샘플] 책은 [샘플], 실데이터 책은 [시험용] (L6 7단계)
                reason=make_ml_reason(by_isbn[isbn13].matched_keywords, reason_label(source_of.get(isbn13))),
            )
            for isbn13, final in picked
        ]

        logger.info(
            "ml_mock 추천: 모델 %s, 데이터 %s, 호출 %d번, 모델 후보 %d권(겹침 뺀 %d권), 규칙 통과 %d권, 수요 있음 %d권, "
            "결과 %d권, 모델 %dms, 전체 %dms",
            responses[0].model_version, responses[0].dataset_version, len(responses), model_count, len(seen),
            len(candidates), len(scored), len(recs), model_ms, int((time.perf_counter() - started) * 1000),
        )
        return recs

    @staticmethod
    def _requests_per_genre(request: TasteRequest) -> list[TasteRequest]:
        """세부 장르를 골랐으면 장르마다 한 번씩 (genres=[그 장르 하나]), 안 골랐으면 한 번 (결정기록 L6 ⑰)

        query · moods · keywords · exclude_genres · top_k 는 매번 같다. 요청 · 응답 JSON 모양은 그대로
        → 1순위 장르 책이 아무리 많아도 다른 고른 장르의 후보를 따로 50권까지 받는다
        """
        if not request.genres:
            return [request]
        return [replace(request, genres=[g]) for g in request.genres]

    def _ask_taste_model(self, db: Session, request: TasteRequest):
        """취향 모델 한 번 부르고 검사. 하나라도 어기면 전체 거절 (로그에는 검사 이름만, 같은 isbn 두 번도 여기서 거절)"""
        raw = self.taste_model.candidates(db, request)
        try:
            return check_taste_output(raw)
        except TasteOutputError as error:
            logger.warning("ml_mock 추천: 취향 모델 응답 거절 (%s)", error)
            raise
