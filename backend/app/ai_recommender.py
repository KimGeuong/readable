"""진짜 취향 AI 추천기 AiRecommender (RECOMMENDER=ai, L9.2 3단계)

ml_mock(MlMockRecommender)의 흐름을 그대로 쓰고 세 부분만 바꾼다 (작업지시서 1)
  흐름: 장르 버튼마다 요청 → 응답 검사 → 합침(앞 장르 우선) → 소장 · 인기 · HIGH 규칙 → 수요 없는 책 빼기
        → 최종 점수 → 장르 채우기(fill_by_genre) / 점수 순 → (router) 해시태그 · 표지
  바꾸는 것
    1) 취향 점수: 가짜 모델 대신 진짜 AI 호출 (ai_taste.AiTasteClient). 장르 버튼이 여러 개면 **동시에(병렬)** 부른다
       - 표준 concurrent.futures 의 스레드 (새 패키지 없음). AI 호출은 DB 를 쓰지 않아서 스레드에서 불러도 안전
       - 전체 제한 시간 8초: 그 안에 다 안 끝나면 503. 하나라도 실패하면 기다리지 않고 바로 503
    2) 최종 점수: 취향 · 수요를 각각 0~1로 맞춘 뒤(최소-최대) TASTE_WEIGHT : DEMAND_WEIGHT (결정기록 L9.2 ①)
       - 취향: **AI 응답(장르 요청) 하나 안에서** 맞춘 뒤 합친다. AI 문서: 다른 요청의 점수는 직접 비교하지 말 것
         (결정기록 L9.2 ⑨. 3단계 처음에는 합친 뒤 맞췄음 → 4단계 전에 고침)
       - 수요: 모든 책이 같은 기준(월간 대출량 예측)이라 합친 후보 안에서 맞춘다
       - AI 취향 점수가 0.70~0.80에 몰려 있어서, 그냥 섞으면 수요가 순위를 정해 버리기 때문 (실데이터 숫자는 결정기록)
       - 소수 넷째 자리 (둘째 자리로 자르면 0~1 안에서 동점이 많아져 취향 순서가 isbn 순서로 바뀜)
    3) 추천 이유: 모든 책에 PM 템플릿 R09 문장 (L9.3 전까지 임시, [시험용] 앞머리 없음)
  AI 가 실패해도 ml_mock(가짜)으로 바꾸지 않는다 → 503

⚠️ 로그에는 호출 수 · 권수 · 걸린 시간 · 오류 종류만 (검색 문장 · 키 · AI 응답 내용 없음)
"""
import logging
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from dataclasses import replace

from sqlalchemy.orm import Session

from app.ai_taste import TOTAL_TIMEOUT_SECONDS, AiTasteClient, TasteApiError
from app.genre_fill import DEFAULT_GENRE_FILL
from app.ml_mock_recommender import MlMockRecommender
from app.taste_model import TasteRequest, TasteResponse

logger = logging.getLogger(__name__)

# PM 템플릿 R09 (김경 확인 12/01). ⚠️ L9.3 전까지만 쓰는 임시 문장
#   PM 규칙상 R09 는 관련성이 확인됐을 때만 쓰는 문장인데, 지금은 확인 근거 없이 모든 책에 씀 (결정기록 L9.2 ⑥)
AI_REASON = "입력하신 내용과 책 소개가 관련 있는 작품으로 찾았어요."
SCORE_DIGITS = 4  # 최종 점수 소수 자리


def min_max(values: dict[str, float]) -> dict[str, float]:
    """후보 안에서 0~1로 맞춘다: 가장 낮은 값 → 0, 가장 높은 값 → 1, 나머지는 그 사이 비율대로

    값이 모두 같으면(후보 1권 포함) 모두 0 — 이 점수로는 순서를 가를 수 없으므로 (결정기록 L9.2 ①)
    """
    if not values:
        return {}
    low, high = min(values.values()), max(values.values())
    if high == low:
        return {key: 0.0 for key in values}
    return {key: (value - low) / (high - low) for key, value in values.items()}


def normalize_taste(response: TasteResponse) -> TasteResponse:
    """AI 응답 하나 안에서 취향 점수를 0~1로 맞춘 복사본 (결정기록 L9.2 ⑨)

    AI 문서: 점수는 같은 요청 안에서만 비교할 것 → 장르별 요청을 합치기 **전에** 요청마다 따로 맞춘다.
    응답에 온 책 전부(우리 규칙으로 거르기 전) 안에서 맞춘다 = AI 가 그 요청에서 매긴 순위를 0~1로 옮긴 것
    """
    scaled = min_max({c.isbn13: c.preference_score for c in response.candidates})
    return replace(response, candidates=[replace(c, preference_score=scaled[c.isbn13]) for c in response.candidates])


class AiRecommender(MlMockRecommender):
    """진짜 취향 AI + 수요 점수 추천기 (Recommender 약속을 지킴)"""

    log_name = "ai"

    def __init__(self, client: AiTasteClient, taste_weight: float, demand_weight: float,
                 genre_fill: str = DEFAULT_GENRE_FILL, total_timeout: float = TOTAL_TIMEOUT_SECONDS):
        super().__init__(taste_model=None, taste_weight=taste_weight, demand_weight=demand_weight,
                         genre_fill=genre_fill)
        self.client = client
        self.total_timeout = total_timeout

    def _ask_all(self, db: Session, requests: list[TasteRequest]):
        """장르별 요청을 동시에 보내고, 모두 성공하면 요청 순서(= 장르 순위)대로 돌려준다

        - 하나라도 실패하면 그 오류를 바로 낸다 (나머지를 기다리지 않음) → router 가 503
        - 전체 제한 시간 안에 다 안 끝나면 "전체 시간 초과" → 503
        - db 는 넘기지 않는다 (스레드에서 DB 세션을 같이 쓰면 안 되므로)
        - 받은 응답마다 따로 취향 점수를 0~1로 맞춘 뒤 돌려준다 (합치기 전, 결정기록 L9.2 ⑨)
        """
        return [normalize_taste(response) for response in self._ask_parallel(requests)]

    def _ask_parallel(self, requests: list[TasteRequest]) -> list[TasteResponse]:
        """장르별 요청을 동시에 보내고 검사를 통과한 응답을 요청 순서대로 (점수는 AI 가 준 그대로)"""
        started = time.perf_counter()
        pool = ThreadPoolExecutor(max_workers=len(requests), thread_name_prefix="taste-ai")
        try:
            futures = [pool.submit(self.client.ask, r) for r in requests]
            done, not_done = wait(futures, timeout=self.total_timeout, return_when=FIRST_EXCEPTION)
            for future in futures:  # 실패한 것이 있으면 (요청 순서로 첫 번째) 그 오류를 그대로
                if future in done and future.exception() is not None:
                    raise future.exception()
            if not_done:
                logger.warning("ai 추천: 취향 AI 전체 시간 초과 (호출 %d번 중 %d번 미완료)", len(futures), len(not_done))
                raise TasteApiError("전체 시간 초과")
            return [future.result() for future in futures]
        finally:
            # 끝나지 않은 호출을 기다리지 않는다 (남은 스레드는 한 번 제한 시간 7초 안에 스스로 끝남)
            pool.shutdown(wait=False, cancel_futures=True)
            logger.info("ai 추천: 취향 AI 호출 %d번, %dms", len(requests), int((time.perf_counter() - started) * 1000))

    def _final_scores(self, candidates, demand: dict[str, float]) -> dict[str, float]:
        """TASTE_WEIGHT × 취향 + DEMAND_WEIGHT × 수요 (결정기록 L9.2 ① · ⑨)

        - 취향: 이미 응답마다 0~1로 맞춘 값(normalize_taste) 그대로. 여기서 다시 맞추지 않는다 (다른 요청끼리 섞이므로)
        - 수요: 합친 후보 안에서 0~1로 맞춤
        """
        need = min_max({c.isbn13: demand[c.isbn13] for c in candidates})
        return {
            c.isbn13: round(self.taste_weight * c.preference_score + self.demand_weight * need[c.isbn13], SCORE_DIGITS)
            for c in candidates
        }

    def _reason(self, candidate, source_group: str | None) -> str:
        """모든 책에 R09 문장 (AI 응답에는 키워드가 없음, 진짜 AI 추천이라 [시험용] 없음)"""
        return AI_REASON
