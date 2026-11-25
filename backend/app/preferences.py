"""취향 항목 목록 (추가 질문·로딩 L3, 작업지시서 3-2 · 3-5)

서버에서 취향 항목은 **이 파일에 한 번만** 둔다. 아래가 같이 쓴다.
  - schemas.py: 설문 값(preferences)과 추가 질문 답(answers) 검사
  - clarifier.py: 추가 질문을 만들 때 선택지
화면(frontend/src/constants/preferences.ts)도 같은 목록을 상수로 둔다 → 바꿀 때는 두 곳을 같이 바꾼다.

언어권 · 형식은 데이터팀 결정(같은 묶음 안 OR, 묶음끼리 AND, literature_rules.py).
이야기 유형 · 분위기 · 주제는 지금은 거르지 않고 문장에만 들어간다 (나중에 ML팀 입력).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class PreferenceGroup:
    """설문 묶음 하나: 화면 제목 + 선택지"""
    title: str
    options: tuple[str, ...]


# 설문 5묶음 (순서 = 화면 순서 01~05). 모두 여러 개 선택
PREFERENCE_GROUPS: dict[str, PreferenceGroup] = {
    "regions": PreferenceGroup("언어권", ("한국문학", "일본문학", "영미문학", "기타 외국문학")),
    "forms": PreferenceGroup("형식", ("소설", "시", "수필·에세이", "동화")),
    "story_types": PreferenceGroup("이야기 유형", ("로맨스", "판타지", "추리", "성장", "힐링", "미스터리")),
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
