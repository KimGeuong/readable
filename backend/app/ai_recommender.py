"""진짜 취향 AI 추천기 AiRecommender (RECOMMENDER=ai, L9.2 3단계 → L9.5 한 번 부르기)

ml_mock(MlMockRecommender)의 흐름을 그대로 쓰고 몇 부분만 바꾼다 (작업지시서 1)
  흐름: AI 부르기 → 응답 검사 → 합침(먼저 부른 쪽 우선) → 소장 · 인기 · HIGH 규칙 → 수요 없는 책 빼기
        → 최종 점수 → 장르 채우기(fill_by_genre) / 점수 순 → (router) 해시태그 · 표지
  바꾸는 것
    1) 취향 점수: 가짜 모델 대신 진짜 AI 호출 (ai_taste.AiTasteClient)
       L9.5 (결정기록 L9.5 ① · ②) — 장르를 골랐을 때
       - 문장 · 스토리 · 소재 중 하나라도 있으면: **1번만** 부른다 (genres=[], top_k=100)
           받은 후보를 우리 규칙으로 거른 뒤 장르 무리로 나눠, 몫보다 적은 장르만 **보충 호출**
           (genres=[그 장르], top_k=50, 순위 높은 장르부터 차례로, 최대 2번, 남은 시간이 1.5초 미만이면 보충 안 함)
           L9.6: 남은 시간이 "직전 AI 호출에 걸린 시간 × 1.2" 보다 적어도 보충 안 함 (스토리 · 소재가 많으면 느려서)
           이유: VM(CPU 2개)에서 AI 계산이 겹치면 느려져서 동시 호출 효과가 없었음 (3번 동시 6.6초 · 503)
       - 장르만 있고 나머지가 모두 비면: 예전처럼 **장르마다 동시에** 부른다 (L9.2)
           장르를 빼면 AI 에 보낼 내용이 비고, 그때 AI 가 어떻게 답하는지 모르기 때문
       장르를 안 골랐으면 예전처럼 한 번 (top_k 50)
       - 표준 concurrent.futures 의 스레드 (새 패키지 없음). AI 호출은 DB 를 쓰지 않아서 스레드에서 불러도 안전
       - 전체 제한 시간 8초: 그 안에 다 안 끝나면 503. 하나라도 실패하면 기다리지 않고 바로 503 (보충 호출도 같음)
    2) 최종 점수: 취향 · 수요를 각각 0~1로 맞춘 뒤(최소-최대) TASTE_WEIGHT : DEMAND_WEIGHT (결정기록 L9.2 ①)
       - 취향: **AI 응답(요청) 하나 안에서** 맞춘 뒤 합친다. AI 문서: 다른 요청의 점수는 직접 비교하지 말 것
         (결정기록 L9.2 ⑨. 3단계 처음에는 합친 뒤 맞췄음 → 4단계 전에 고침). 보충 호출도 같음 (L9.5 ③)
       - 수요: 모든 책이 같은 기준(월간 대출량 예측)이라 합친 후보 안에서 맞춘다
       - AI 취향 점수가 0.70~0.80에 몰려 있어서, 그냥 섞으면 수요가 순위를 정해 버리기 때문 (실데이터 숫자는 결정기록)
       - 소수 넷째 자리 (둘째 자리로 자르면 0~1 안에서 동점이 많아져 취향 순서가 isbn 순서로 바뀜)
    3) 추천 이유: L9.3 부터 router 가 PM 문장 틀로 만든다 (L9.2 의 "모든 책 R09" 임시 문장은 없앰)
       ai 는 의미 검색이라 semantic_reason = True → 입력 문장이 있고 다른 근거가 없으면 R09 (결정기록 L9.3 ④)
  AI 가 실패해도 ml_mock(가짜)으로 바꾸지 않는다 → 503

⚠️ 로그에는 호출 수 · 권수 · 걸린 시간 · 오류 종류 · 보충한 장르의 "순위"만 (검색 문장 · 고른 버튼 · 키 · AI 응답 내용 없음)
"""
import logging
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from dataclasses import replace

from sqlalchemy.orm import Session

from app.ai_taste import AI_MAX_TOP_K, TOTAL_TIMEOUT_SECONDS, AiTasteClient, TasteApiError, ai_request_json
from app.genre_fill import DEFAULT_GENRE_FILL, short_genres
from app.ml_mock_recommender import MlMockRecommender, merge_candidates
from app.recommender import filter_candidates
from app.taste_model import MAX_CANDIDATES, TasteRequest, TasteResponse

logger = logging.getLogger(__name__)

SCORE_DIGITS = 4  # 최종 점수 소수 자리
FIRST_TOP_K = AI_MAX_TOP_K  # L9.5: 장르를 골랐을 때 첫 호출(genres=[])은 100권
SUPPLEMENT_TOP_K = MAX_CANDIDATES  # 보충 호출(genres=[그 장르])은 50권
MAX_SUPPLEMENTS = 2  # 보충 호출 최대 횟수 (김경 결정 12/02)
MIN_SUPPLEMENT_SECONDS = 1.5  # 보충을 시작하려면 전체 시간이 이만큼은 남아 있어야 함 (아니면 보충 안 함)
# L9.6: 남은 시간이 "직전 AI 호출에 실제로 걸린 시간 × 이 값" 이상일 때만 보충 (위 1.5초와 둘 다 만족해야 함)
# VM 실측: AI 시간은 스토리 · 소재 개수에 비례 → 직전 호출만큼은 또 걸린다고 보고 20% 여유를 둠 (결정기록 L9.6)
SUPPLEMENT_TIME_MARGIN = 1.2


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

    AI 문서: 점수는 같은 요청 안에서만 비교할 것 → 요청들을 합치기 **전에** 요청마다 따로 맞춘다.
    응답에 온 책 전부(우리 규칙으로 거르기 전) 안에서 맞춘다 = AI 가 그 요청에서 매긴 순위를 0~1로 옮긴 것
    """
    scaled = min_max({c.isbn13: c.preference_score for c in response.candidates})
    return replace(response, candidates=[replace(c, preference_score=scaled[c.isbn13]) for c in response.candidates])


def has_content(request: TasteRequest) -> bool:
    """AI 에 보낼 값 중 장르 말고도 근거가 있는지: 문장(공백 아닌 글자) · 스토리 · 소재 중 하나라도 (L9.5 ②)

    AI 에 실제로 보내는 값(ai_request_json) 기준으로 본다
    """
    body = ai_request_json(request)
    return bool(body["query"].strip() or body["moods"] or body["topics"])


class AiRecommender(MlMockRecommender):
    """진짜 취향 AI + 수요 점수 추천기 (Recommender 약속을 지킴)"""

    log_name = "ai"
    # L9.3: 입력 문장을 AI 가 읽고 찾은 책 → R09 를 쓸 수 있음 (다른 근거가 없을 때만, 결정기록 L9.3 ④)
    semantic_reason = True

    def __init__(self, client: AiTasteClient, taste_weight: float, demand_weight: float,
                 genre_fill: str = DEFAULT_GENRE_FILL, total_timeout: float = TOTAL_TIMEOUT_SECONDS,
                 min_supplement: float = MIN_SUPPLEMENT_SECONDS):
        super().__init__(taste_model=None, taste_weight=taste_weight, demand_weight=demand_weight,
                         genre_fill=genre_fill)
        self.client = client
        self.total_timeout = total_timeout
        self.min_supplement = min_supplement

    def _gather_responses(self, db: Session, request: TasteRequest, genre, lib_codes, top_k: int):
        """L9.5: 장르를 골랐고 다른 근거도 있으면 "1번 + 필요할 때만 보충", 아니면 예전 방식 (위 설명 1)"""
        if not request.genres or not has_content(request):
            return super()._gather_responses(db, request, genre, lib_codes, top_k)

        started = time.perf_counter()
        deadline = started + self.total_timeout
        first = replace(request, genres=[], top_k=FIRST_TOP_K)
        responses = [normalize_taste(self._ask_parallel([first], self.total_timeout)[0])]
        last_call = time.perf_counter() - started  # 직전 AI 호출에 실제로 걸린 시간 (L9.6)

        asked: list[str] = []  # 이미 보충한 장르 (같은 장르를 두 번 부르지 않음)
        while len(asked) < MAX_SUPPLEMENTS:
            # 보충할 때마다 다시 센다: 한 장르를 보충하면 다른 장르 책도 섞여 올 수 있으므로 (AI 는 장르로 거르지 않음)
            short = [g for g in self._short_genres(db, responses, request.genres, genre, lib_codes, top_k)
                     if g not in asked]
            if not short:
                break
            call_started = time.perf_counter()
            remaining = deadline - call_started
            # 두 조건을 모두 만족해야 보충: ① 1.5초 이상 남음 ② 직전 호출 × 1.2 이상 남음 (L9.6)
            # 아니면 실패가 아니라 지금 후보로 진행 (장르 채우기가 빈자리를 다른 순위 책으로 채움)
            if remaining < self.min_supplement or remaining < last_call * SUPPLEMENT_TIME_MARGIN:
                logger.info("ai 추천: 남은 시간이 모자라 보충하지 않음 (모자란 장르 %d개, 남은 %dms, 직전 호출 %dms)",
                            len(short), int(remaining * 1000), int(last_call * 1000))
                break
            target = short[0]  # 순위가 가장 높은 모자란 장르
            asked.append(target)
            logger.info("ai 추천: 보충 호출 (%d순위 장르)", request.genres.index(target) + 1)
            supplement = replace(request, genres=[target], top_k=SUPPLEMENT_TOP_K)
            responses.append(normalize_taste(self._ask_parallel([supplement], remaining)[0]))
            last_call = time.perf_counter() - call_started
        return responses

    def _short_genres(self, db: Session, responses, selected: list[str], genre, lib_codes, top_k: int) -> list[str]:
        """지금까지 받은 후보로 몫을 못 채우는 장르 (순위 순)

        recommend() 와 같은 규칙으로 센다: 합침 → 우리 규칙(filter_candidates) → 수요 점수가 있는 책만 → 장르 무리
        """
        isbns = [c.isbn13 for c in merge_candidates(responses)]
        allowed = set(filter_candidates(db, isbns, genre, lib_codes))
        demand, genres_of, _ = self._demand_scores(db, [i for i in isbns if i in allowed])
        usable = [i for i in isbns if i in allowed and demand.get(i) is not None]
        return short_genres(usable, genres_of, selected, top_k)

    def _ask_all(self, db: Session, requests: list[TasteRequest]):
        """장르별 요청을 동시에 보내고, 모두 성공하면 요청 순서(= 장르 순위)대로 돌려준다

        L9.5: 장르만 있고 다른 근거가 없을 때 · 장르를 안 골랐을 때만 쓴다 (예전 방식)
        - 하나라도 실패하면 그 오류를 바로 낸다 (나머지를 기다리지 않음) → router 가 503
        - 전체 제한 시간 안에 다 안 끝나면 "전체 시간 초과" → 503
        - db 는 넘기지 않는다 (스레드에서 DB 세션을 같이 쓰면 안 되므로)
        - 받은 응답마다 따로 취향 점수를 0~1로 맞춘 뒤 돌려준다 (합치기 전, 결정기록 L9.2 ⑨)
        """
        return [normalize_taste(response) for response in self._ask_parallel(requests, self.total_timeout)]

    def _ask_parallel(self, requests: list[TasteRequest], timeout: float) -> list[TasteResponse]:
        """요청들을 동시에 보내고 검사를 통과한 응답을 요청 순서대로 (점수는 AI 가 준 그대로)

        timeout: 이 호출들이 다 끝나야 하는 시간(초). 넘으면 기다리지 않고 "전체 시간 초과"
        (L9.5: 첫 호출 · 보충 호출은 요청 1개씩, 보충은 전체 8초 중 남은 시간을 넘김)
        """
        started = time.perf_counter()
        pool = ThreadPoolExecutor(max_workers=len(requests), thread_name_prefix="taste-ai")
        try:
            futures = [pool.submit(self.client.ask, r) for r in requests]
            done, not_done = wait(futures, timeout=timeout, return_when=FIRST_EXCEPTION)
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
