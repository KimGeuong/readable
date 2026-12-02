"""ML 규격 Mock 추천기 MlMockRecommender (RECOMMENDER=ml_mock, L4 4단계 → L5 3단계 노션 이름 → L6 5단계 실데이터)

흐름
  1) 설문 + 추가 질문 답으로 취향 모델 요청을 만든다 (build_taste_request: query/genres/moods/topics/…)
  2) 취향 모델(TasteModel)에 후보 최대 50권을 받는다 (지금은 MockTasteModel)
     L6 5단계: 장르를 골랐으면 **장르마다 따로** 부른다 (genres=[그 장르 하나], 최대 3번 × 50권, 결정기록 L6 ⑰)
       → L8: 장르 칸에는 장르 버튼 ID 하나 (예: ["GB03"])
       → 받은 후보를 합칠 때 같은 isbn 은 한 번만 (먼저 부른 = 더 높은 순위 장르 쪽 값)
  3) 응답 검사 (check_taste_output: 한 번이라도 어기면 전체 거절 → TasteOutputError → router 가 503)
  4) 소장 · 인기 제외 · HIGH 제외 · KDC 장르 · 도서관 규칙으로 한 번 더 거름 (filter_candidates)
  5) 수요 점수 (수요 점수가 없는 책은 뺀다, 0으로 채우지 않음) — L8 4단계, 작업지시서 0-3
       - 실데이터 LOW 책: genre_demand_scores 표. **책 하나에 점수 하나**(월간 대출량 예측) — 장르와 상관없이 그 점수
         (L6 의 "맡는 장르 점수" · "장르 평균" 규칙은 없앰. 표에는 장르 버튼마다 같은 점수가 들어 있음)
       - 샘플 책(source_group 없음): 예전처럼 demand_scores 표 (L4)
  6) 최종 점수 = TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요 (소수 둘째 자리)
  7) 고르기 — 책이 속한 장르 = books.major_genre_ids_json (장르 버튼, L8)
       - 장르를 골랐으면: genre_fill.fill_by_genre (GENRE_FILL, 기본 split: 5 / 3·2 / 3·1·1, 무관한 책으로 채우지 않음,
         여러 버튼에 속하는 책은 고른 버튼 중 가장 높은 순위가 맡고 한 번만)
       - 안 골랐으면: 장르 배분 없이 점수 순 top_k 권
     어느 쪽이든 같은 책은 한 번만, 최종 점수 ↓ → isbn ↑ (L6: 예전의 "취향 ↓" 단계는 뺌, 김경 결정 11/29)
  이유 = [샘플] 책만, matched_keywords 가 있을 때 "[샘플] 취향 키워드 …"
       L9.3: 실데이터 책은 이유를 주지 않는다(None) → router 가 PM 문장 틀로 만든다 (예전 "[시험용]" 문장은 없앰)

⚠️ 로그에는 모델 · 데이터 버전 · 후보 수 · 걸린 시간 · 거절한 검사 이름만. 검색 문장 · 답 · 설문 · 키워드는 남기지 않는다.
"""
import logging
import re
import time
from dataclasses import replace

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.genre_fill import DEFAULT_GENRE_FILL, pick_candidates
from app.models import Book, DemandScore, GenreDemandScore
from app.recommender import (
    SAMPLE_REASON_LABEL,
    SOURCE_GROUP_LOW,
    CandidatePool,
    Recommendation,
    RecommendContext,
    filter_candidates,
    json_list,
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


def merge_candidates(responses) -> list:
    """여러 응답의 후보를 합친다: 같은 isbn 은 한 번만 — 먼저 부른 응답 쪽 값을 남김 (L9.5 에서 함수로 뺌, 규칙 그대로)"""
    candidates, seen = [], set()
    for response in responses:
        for c in response.candidates:
            if c.isbn13 not in seen:
                seen.add(c.isbn13)
                candidates.append(c)
    return candidates


def assigned_genre(book_genres: list[str], selected: list[str]) -> str | None:
    """책이 결과에서 맡는 장르: 고른 장르(순위 순) 중 그 책이 가진 첫 번째. 하나도 없으면 None (결정기록 L6 ⑨-1)

    L8: 수요 점수는 장르와 상관없이 책 하나에 하나라서, 이 함수는 "어느 몫에 들어가는지" 설명 · 테스트용
    (실제 배분은 genre_fill.fill_by_genre 가 같은 규칙으로 한다)
    """
    return next((g for g in selected if g in book_genres), None)


class MlMockRecommender:
    """취향 모델 + 수요 점수를 합치는 추천기 (Recommender 약속을 지킴)"""

    def __init__(self, taste_model: TasteModel, taste_weight: float, demand_weight: float,
                 genre_fill: str = DEFAULT_GENRE_FILL):
        self.taste_model = taste_model
        self.taste_weight = taste_weight
        self.demand_weight = demand_weight
        self.genre_fill = genre_fill  # GENRE_FILL (split / sequential)

    def _demand_scores(
        self, db: Session, isbns: list[str]
    ) -> tuple[dict[str, float], dict[str, list[str]], dict[str, str | None]]:
        """후보마다 수요 점수 {isbn13: 점수} (없는 책은 빠짐) + 책마다 장르 버튼 {isbn13: [GB…]}
        + 책마다 source_group {isbn13: LOW / None} (이유 앞머리용)"""
        if not isbns:
            return {}, {}, {}
        books = db.execute(
            select(Book.isbn13, Book.source_group, Book.major_genre_ids_json).where(Book.isbn13.in_(isbns))
        ).all()
        # L8: 책이 속한 장르 = 장르 버튼 (도서 마스터 major_1~3). 샘플 책은 NULL → 빈 목록
        genres_of = {isbn13: json_list(genres_json) for isbn13, _, genres_json in books}
        source_of = {isbn13: source_group for isbn13, source_group, _ in books}
        real = [isbn13 for isbn13, source_group, _ in books if source_group == SOURCE_GROUP_LOW]
        sample = [isbn13 for isbn13, source_group, _ in books if source_group is None]

        demand: dict[str, float] = {}
        # 실데이터 LOW 책: 책 하나에 점수 하나 (장르 버튼 줄마다 같은 값이 들어 있음 → 책마다 한 값으로)
        #   줄이 없는 책(점수 없음)은 demand 에 들어가지 않는다 → 아래에서 추천에서 빠짐 (0으로 채우지 않음)
        if real:
            demand.update(db.execute(
                select(GenreDemandScore.isbn13, func.max(GenreDemandScore.demand_percentile_within_genre))
                .where(GenreDemandScore.isbn13.in_(real))
                .group_by(GenreDemandScore.isbn13)
            ).all())
        # 샘플 책: 예전 demand_scores 표 (L4 그대로)
        if sample:
            demand.update(db.execute(
                select(DemandScore.isbn13, DemandScore.demand_score).where(DemandScore.isbn13.in_(sample))
            ).all())
        return demand, genres_of, source_of

    def recommend(self, db: Session, query, genre, lib_codes, top_k, *, context: RecommendContext | None = None):
        return self.recommend_pool(db, query, genre, lib_codes, top_k, context=context)[0]

    def recommend_pool(self, db: Session, query, genre, lib_codes, top_k, *,
                       context: RecommendContext | None = None) -> tuple[list[Recommendation], CandidatePool]:
        """L11.1: recommend 와 같은 결과 + 점수까지 매긴 후보 묶음 (recommend 는 이 결과의 앞부분 → 동작 그대로)"""
        started = time.perf_counter()
        # context 가 없으면(다른 곳에서 부를 때) 받은 문장만으로
        ctx = context or RecommendContext(query=query)
        selected = list((ctx.preferences or {}).get("genres") or [])  # 고른 장르 버튼 (순서 = 순위)

        # 1) · 2) · 3) 취향 모델 → 응답 검사 (걸린 시간은 백엔드가 직접 잰다)
        request = build_taste_request(ctx.query, ctx.answers, ctx.preferences)
        responses = self._gather_responses(db, request, genre, lib_codes, top_k)
        model_ms = int((time.perf_counter() - started) * 1000)

        # 장르마다 받은 후보를 합친다: 같은 isbn 은 한 번만 — 먼저 부른(= 더 높은 순위) 장르 쪽 값을 남김
        candidates = merge_candidates(responses)
        seen = {c.isbn13 for c in candidates}
        model_count = sum(r.candidate_count for r in responses)

        # 4) 우리 규칙으로 한 번 더 (진짜 모델이 인기 책 · HIGH · 미소장 책 · 장르 · 도서관 밖 책을 줘도 빠지게)
        allowed = set(filter_candidates(db, [c.isbn13 for c in candidates], genre, lib_codes))
        candidates = [c for c in candidates if c.isbn13 in allowed]

        # 5) 수요 점수 · 6) 최종 점수 (수요 점수가 없는 책은 뺀다)
        demand, genres_of, source_of = self._demand_scores(db, [c.isbn13 for c in candidates])
        # 수요 점수가 없는 책은 뺀다 (실데이터: 점수 없는 LOW 234권 등, 0으로 채우지 않음)
        by_isbn = {c.isbn13: c for c in candidates if demand.get(c.isbn13) is not None}
        final_of = self._final_scores(list(by_isbn.values()), demand)

        # 7) 고르기: 장르를 골랐으면 장르 채우기, 아니면 점수 순 (둘 다 최종 점수 ↓ → isbn ↑, 같은 책은 한 번만)
        #    L11.1: 규칙 그대로 pick_candidates 로 뺌 → "같은 취향으로 다른 책 보기"도 같은 함수를 씀
        scored = list(final_of.items())
        picked = pick_candidates(scored, genres_of, selected, top_k, self.genre_fill)
        # [샘플] 책 이유는 후보 전체에 대해 미리 만든다 (다시 고를 때 쓰려고). 실데이터 책은 None 이라 넣지 않음
        reasons = {isbn13: self._reason(c, source_of.get(isbn13)) for isbn13, c in by_isbn.items()}
        recs = [Recommendation(isbn13=isbn13, score=final, reason=reasons[isbn13]) for isbn13, final in picked]
        pool = CandidatePool(
            scored=tuple(scored),
            genres_of={isbn13: tuple(genres_of.get(isbn13, ())) for isbn13 in final_of},
            selected=tuple(selected),
            genre_fill=self.genre_fill,
            reasons={isbn13: r for isbn13, r in reasons.items() if r is not None},
            sample_isbns=frozenset(i for i in final_of if source_of.get(i) is None),
        )

        logger.info(
            "%s 추천: 모델 %s, 데이터 %s, 호출 %d번, 모델 후보 %d권(겹침 뺀 %d권), 규칙 통과 %d권, 수요 있음 %d권, "
            "결과 %d권, 모델 %dms, 전체 %dms",
            self.log_name, responses[0].model_version, responses[0].dataset_version, len(responses), model_count,
            len(seen), len(candidates), len(scored), len(recs), model_ms, int((time.perf_counter() - started) * 1000),
        )
        return recs, pool

    # ---- 아래 세 메서드는 L9.2 에서 나눔: ai 추천기(ai_recommender.py)가 이 부분만 바꿔 쓴다. ml_mock 동작은 그대로 ----

    log_name = "ml_mock"  # 로그 앞머리
    # L9.3: 이유에 R09(의미 검색 문장)를 쓸 수 있는지. ml_mock 은 단어 겹침이라 의미 검색이 아님 → False (결정기록 L9.3 ④)
    semantic_reason = False

    def _gather_responses(self, db: Session, request: TasteRequest, genre, lib_codes, top_k: int):
        """취향 모델 응답 목록 (부른 순서). 기본 = 장르마다 한 번씩 (L6 ⑰)

        L9.5: ai 추천기가 이 메서드를 덮어써서 "1번 + 필요할 때만 보충"으로 부른다.
        genre · lib_codes · top_k 는 ai 쪽이 "모자란 장르"를 셀 때 쓴다 (여기서는 안 씀 → ml_mock 동작 그대로)
        """
        return self._ask_all(db, self._requests_per_genre(request))

    def _ask_all(self, db: Session, requests: list[TasteRequest]):
        """장르별 요청을 차례로 부르고 검사 (ml_mock: 가짜 모델이라 순서대로)"""
        return [self._ask_taste_model(db, r) for r in requests]

    def _final_scores(self, candidates, demand: dict[str, float]) -> dict[str, float]:
        """최종 점수 = TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요 (소수 둘째 자리, L4)"""
        return {
            c.isbn13: round(self.taste_weight * c.preference_score + self.demand_weight * demand[c.isbn13], 2)
            for c in candidates
        }

    def _reason(self, candidate, source_group: str | None) -> str | None:
        """[샘플] 책: 키워드 문장 (없으면 None → router 기본 문장)
        실데이터 책: None — L9.3 부터 router 가 PM 문장 틀로 만든다 ([시험용] 문장 없앰)"""
        if source_group is not None:
            return None
        return make_ml_reason(candidate.matched_keywords)

    @staticmethod
    def _requests_per_genre(request: TasteRequest) -> list[TasteRequest]:
        """장르 버튼을 골랐으면 버튼마다 한 번씩 (genres=[그 버튼 ID 하나]), 안 골랐으면 한 번 (결정기록 L6 ⑰ · L8 0-3)

        query · moods · topics · exclude_isbns · top_k 는 매번 같다. 요청 · 응답 JSON 모양은 그대로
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
