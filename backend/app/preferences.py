"""취향 항목 목록 (추가 질문·로딩 L3, 작업지시서 3-2 · 3-5)

서버에서 취향 항목은 **이 파일에 한 번만** 둔다. 아래가 같이 쓴다.
  - schemas.py: 설문 값(preferences)과 추가 질문 답(answers) 검사
  - clarifier.py: 추가 질문을 만들 때 선택지
화면(frontend/src/constants/preferences.ts)도 같은 목록을 상수로 둔다 → 바꿀 때는 두 곳을 같이 바꾼다.

L5(11/26): 언어권 · 형식 묶음은 PM 요청으로 삭제. "이야기 유형"은 세부 장르 14개(genres)로 바뀜.
  - genres: 1~3개, 고른 순서 = 순위 (0번째가 1순위). 설문을 보내면 1개 이상 필수
  - moods · topics: 여러 개, 선택
  설문 값은 지금은 거르지 않고 추천기에 칸 그대로 넘긴다 (취향 AI 입력, 장르 채우기는 실데이터 때).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class PreferenceGroup:
    """설문 묶음 하나: 화면 제목 + 선택지"""
    title: str
    options: tuple[str, ...]


# 세부 장르 14개: 실제 CSV detailed_genres 값 그대로 (글자 하나까지, "·"은 가운뎃점 U+00B7).
# 순서 = 화면 순서. "문학 비평·작법"은 가운데 띄어쓰기 1칸.
GENRES: tuple[str, ...] = (
    "로맨스", "판타지·무협", "SF", "추리·스릴러", "공포·호러", "역사·전쟁", "모험",
    "성장·가족", "일상·힐링", "사회·심리", "동화·그림책", "에세이·기록", "시·희곡", "문학 비평·작법",
)
# 장르는 최대 3개까지 (순위 1·2·3)
GENRE_MAX = 3

# 설문 3묶음 (순서 = 화면 순서 01~03)
PREFERENCE_GROUPS: dict[str, PreferenceGroup] = {
    "genres": PreferenceGroup("세부 장르", GENRES),
    "moods": PreferenceGroup(
        "글의 분위기",
        (
            "따뜻하고 잔잔한", "위로와 공감", "몰입감 있는", "유쾌하고 가벼운",
            "생각할 거리가 있는", "긴장감과 반전", "성장과 도전", "현실적인 이야기",
        ),
    ),
    "topics": PreferenceGroup(
        "관심 주제",
        ("관계와 사람", "가족", "일상과 휴식", "상처와 회복", "희망과 꿈", "여운이 남는 이야기"),
    ),
}


@dataclass(frozen=True)
class ClarifyQuestionDef:
    """추가 질문 하나 (문장 검색에서만)

    name: 추천기에 넘길 합친 문장에 쓰는 짧은 이름 (예: " / 분위기: 따뜻하고 잔잔한")
    """
    id: str
    name: str
    text: str
    options: tuple[str, ...]


# 추가 질문 (이 순서로 묻는다). 선택지는 위 설문 목록을 그대로 쓴다
CLARIFY_QUESTIONS: tuple[ClarifyQuestionDef, ...] = (
    ClarifyQuestionDef("mood", "분위기", "어떤 분위기의 책을 읽고 싶나요?", PREFERENCE_GROUPS["moods"].options),
    ClarifyQuestionDef("theme", "이야기", "어떤 이야기에 관심이 있나요?", PREFERENCE_GROUPS["topics"].options),
)
CLARIFY_QUESTIONS_BY_ID: dict[str, ClarifyQuestionDef] = {q.id: q for q in CLARIFY_QUESTIONS}

# 추가 질문은 최대 2번
MAX_QUESTIONS = 2
# 직접 입력 최대 글자 수 (앞뒤 공백을 뺀 뒤)
ANSWER_TEXT_MAX = 100
