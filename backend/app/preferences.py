"""취향 항목 목록 (추가 질문·로딩 L3 → L6 설문 v3 → **L8 취향 버튼 30개**)

서버에서 취향 항목은 **이 파일에 한 번만** 둔다. 아래가 같이 쓴다.
  - schemas.py: 설문 값(preferences)과 추가 질문 답(answers) 검사
  - clarifier.py: 추가 질문을 만들 때 선택지
  - taste_model.py: 취향 모델 요청 · Mock 취향 모델의 단어 찾기
화면(frontend/src/constants/preferences.ts)도 같은 목록을 상수로 둔다 → 바꿀 때는 두 곳을 같이 바꾼다.

L8 2단계(11/30, 작업지시서 0-1 · 0-2): PM 취향 버튼 30개 (C:\\dev\\v4\\읽어볼래_취향버튼_30.csv, 11/30 13:50)
  - 질문 1 장르 7개(GB01~GB07) · 질문 2 스토리 11개(SB01~SB11) · 질문 3 소재 12개(MB01~MB12), 질문마다 0~3개
  - **button_id 로 주고받는다** (화면에는 label). 옛 값(14장르 이름, 분위기 · 주제 ID)은 이제 422
  - API 칸 이름은 그대로 (김경 허락, 1단계 C-1): genres = 장르 버튼 · moods = 스토리 버튼 · topics = 소재 버튼
  - 장르는 보낸 순서 = 순위 (0번째가 1순위). 스토리 · 소재로 후보를 거르지 않는다 (점수에만 반영)
  - 질문 2 SB02 와 질문 3 MB01 은 원본 CSV 에서 글자("사랑·연애")가 같았다 → 항상 ID 로 구분
  - L8.1(12/04, PM 요청): SB02 표시명만 "사랑·연애" → "만남·연애·이별" (ID · 태그 · 점수 그대로, 원본 CSV 는 옛 글자)
  - 버튼마다 표준 태그(standard_tags.py)가 붙어 있다 → Mock 취향 모델의 단어 사전
  → tests/test_survey_v4.py 가 원본 CSV 와 아래 상수가 같은지 확인한다 (원본이 없으면 그 테스트만 건너뜀)
"""
from dataclasses import dataclass

from app.standard_tags import STANDARD_TAGS, StandardTag


@dataclass(frozen=True)
class SurveyButton:
    """취향 버튼 하나

    id: 주고받는 값 (예: GB01) / label: 화면 글자 (원본 CSV button_label 그대로)
    순서 = 원본 display_order (튜플 순서)
    """
    id: str
    label: str

    @property
    def tags(self) -> tuple[StandardTag, ...]:
        """이 버튼에 붙은 표준 태그 (원본 CSV tag_ids 순서)"""
        return tuple(t for t in STANDARD_TAGS if t.button_id == self.id)

    def words(self) -> tuple[str, ...]:
        """Mock 취향 모델이 책에서 찾을 단어: 태그들의 대표 이름 + 다른 말 (중복 제거, 순서 유지)"""
        return tuple(dict.fromkeys(w for t in self.tags for w in t.words()))


@dataclass(frozen=True)
class PreferenceGroup:
    """설문 묶음(질문) 하나: 화면 제목 + 보내는 값(options) + 최대 개수"""
    title: str
    options: tuple[str, ...]
    max_count: int


# 질문 1 장르 7개 (책이 이 버튼에 속함 = 도서 마스터 major_1~3_genre_id, L8 3 · 4단계)
GENRE_BUTTONS: tuple[SurveyButton, ...] = (
    SurveyButton("GB01", "로맨스"),
    SurveyButton("GB02", "추리·스릴러"),
    SurveyButton("GB03", "판타지·SF"),
    SurveyButton("GB04", "역사·시대물"),
    SurveyButton("GB05", "일반 문학"),
    SurveyButton("GB06", "에세이"),
    SurveyButton("GB07", "기타 문학 형식"),
)

# 질문 2 스토리 11개
STORY_BUTTONS: tuple[SurveyButton, ...] = (
    SurveyButton("SB01", "성장·인생"),
    SurveyButton("SB02", "만남·연애·이별"),  # L8.1: PM 12/04 표시명 변경 (원본 CSV 는 "사랑·연애")
    SurveyButton("SB03", "관계·갈등"),
    SurveyButton("SB04", "사건·범죄"),
    SurveyButton("SB05", "판타지·모험"),
    SurveyButton("SB06", "경험·실화"),
    SurveyButton("SB07", "따뜻하고 편안한 분위기"),
    SurveyButton("SB08", "즐겁고 설레는 분위기"),
    SurveyButton("SB09", "슬프고 감성적인 분위기"),
    SurveyButton("SB10", "긴장감 있고 어두운 분위기"),
    SurveyButton("SB11", "비판적 이야기"),
)

# 질문 3 소재 12개
MATERIAL_BUTTONS: tuple[SurveyButton, ...] = (
    SurveyButton("MB01", "사랑·연애"),
    SurveyButton("MB02", "가족·인간관계"),
    SurveyButton("MB03", "자아·심리"),
    SurveyButton("MB04", "일상·취미·생활"),
    SurveyButton("MB05", "추리·범죄 소재"),
    SurveyButton("MB06", "판타지·초자연적 존재"),
    SurveyButton("MB07", "과학·미래사회"),
    SurveyButton("MB08", "사회문제·가치관"),
    SurveyButton("MB09", "역사·시대적 배경"),
    SurveyButton("MB10", "공간·생활 배경"),
    SurveyButton("MB11", "인물·직업"),
    SurveyButton("MB12", "기타 관심 소재"),
)

# 질문마다 최대 3개 (장르는 순위 1·2·3). 원본 CSV min/max_per_question = 0/3
GENRE_MAX = 3
STORY_MAX = 3
MATERIAL_MAX = 3

GENRE_IDS: tuple[str, ...] = tuple(b.id for b in GENRE_BUTTONS)
STORY_IDS: tuple[str, ...] = tuple(b.id for b in STORY_BUTTONS)
MATERIAL_IDS: tuple[str, ...] = tuple(b.id for b in MATERIAL_BUTTONS)
# ID → 버튼 (30개 ID 는 서로 겹치지 않음, 테스트로 확인)
BUTTONS_BY_ID: dict[str, SurveyButton] = {b.id: b for b in (*GENRE_BUTTONS, *STORY_BUTTONS, *MATERIAL_BUTTONS)}

# 설문 3묶음 (순서 = 화면 탭 순서). 칸 이름(genres · moods · topics)은 API 약속이라 그대로 둔다
PREFERENCE_GROUPS: dict[str, PreferenceGroup] = {
    "genres": PreferenceGroup("장르", GENRE_IDS, GENRE_MAX),
    "moods": PreferenceGroup("스토리", STORY_IDS, STORY_MAX),
    "topics": PreferenceGroup("소재", MATERIAL_IDS, MATERIAL_MAX),
}


def label_of(button_id: str) -> str:
    """버튼 ID → 화면 글자 (모르는 값이면 그대로, 검사를 통과한 값만 들어오므로 실제로는 없음)"""
    button = BUTTONS_BY_ID.get(button_id)
    return button.label if button else button_id


@dataclass(frozen=True)
class ClarifyQuestionDef:
    """추가 질문 하나 (문장 검색에서만)

    id: API 값 (mood · theme 그대로 — API 약속, L8 1단계 C-3)
    name: 추천기에 넘길 합친 문장에 쓰는 짧은 이름 (예: " / 스토리: 성장·인생")
    options: 선택지 버튼 ID (L8: 설문의 스토리 · 소재 버튼과 같은 목록)
    """
    id: str
    name: str
    text: str
    options: tuple[str, ...]


# 추가 질문 (이 순서로 묻는다). 선택지는 위 설문 목록을 그대로 쓴다
CLARIFY_QUESTIONS: tuple[ClarifyQuestionDef, ...] = (
    ClarifyQuestionDef("mood", "스토리", "어떤 이야기를 읽고 싶나요?", PREFERENCE_GROUPS["moods"].options),
    ClarifyQuestionDef("theme", "소재", "어떤 소재에 관심이 있나요?", PREFERENCE_GROUPS["topics"].options),
)
CLARIFY_QUESTIONS_BY_ID: dict[str, ClarifyQuestionDef] = {q.id: q for q in CLARIFY_QUESTIONS}

# 추가 질문은 최대 2번
MAX_QUESTIONS = 2
# 직접 입력 최대 글자 수 (앞뒤 공백을 뺀 뒤)
ANSWER_TEXT_MAX = 100
