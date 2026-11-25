"""[임시] 언어권 · 형식 규칙 — 샘플 DB용 (L3 작업지시서 3-3)

⚠️ 실데이터의 books.literature_region · genre 칸이 오면 이 파일의 kdc 규칙을 그 칸으로 교체한다.

KDC(한국십진분류)로 짐작한다. 문학(kdc가 8로 시작)만 대상.
  둘째 자리(언어권): 1 한국문학 · 3 일본문학 · 4 영미문학 · 그 밖의 숫자 기타 외국문학
  셋째 자리(형식):   1 시 · 3 소설 · 4 수필·에세이 / 단 813.8 로 시작하면 동화 (소설 아님)
고르는 규칙 (데이터팀): 같은 묶음 안은 OR(하나라도 맞으면), 묶음끼리는 AND(둘 다 맞아야)

router(routers/recommend.py)는 언어권·형식을 골랐을 때 추천기에 후보를 CANDIDATE_LIMIT 권 받아
이 규칙으로 거른 뒤 앞에서부터 top_k 권을 쓴다 (ML팀 계획 "후보 최대 50권 → 백엔드 검증 → 5권"과 같은 모양).
"""

# 언어권·형식을 골랐을 때 추천기에서 받아 올 후보 수
CANDIDATE_LIMIT = 50

REGION_BY_DIGIT = {"1": "한국문학", "3": "일본문학", "4": "영미문학"}
OTHER_REGION = "기타 외국문학"
FORM_BY_DIGIT = {"1": "시", "3": "소설", "4": "수필·에세이"}
FAIRY_TALE = "동화"
FAIRY_TALE_PREFIX = "813.8"


def region_of(kdc: str | None) -> str | None:
    """kdc → 언어권 이름 (문학이 아니거나 모르면 None)"""
    kdc = (kdc or "").strip()
    if not kdc.startswith("8") or len(kdc) < 2 or not kdc[1].isascii() or not kdc[1].isdigit():
        return None
    return REGION_BY_DIGIT.get(kdc[1], OTHER_REGION)


def form_of(kdc: str | None) -> str | None:
    """kdc → 형식 이름 (문학이 아니거나 모르면 None)"""
    kdc = (kdc or "").strip()
    if not kdc.startswith("8"):
        return None
    if kdc.startswith(FAIRY_TALE_PREFIX):
        return FAIRY_TALE
    if len(kdc) < 3:
        return None
    return FORM_BY_DIGIT.get(kdc[2])


def matches(kdc: str | None, regions: list[str], forms: list[str]) -> bool:
    """고른 언어권·형식에 맞는 책인지 (빈 목록인 묶음은 조건 없음)"""
    if not (kdc or "").strip().startswith("8"):
        return False  # 문학만
    if regions and region_of(kdc) not in regions:
        return False
    if forms and form_of(kdc) not in forms:
        return False
    return True
