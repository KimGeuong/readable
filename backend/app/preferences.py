"""취향 항목 목록 (추가 질문·로딩 L3, 작업지시서 3-2 · 3-5 → L6 4단계 설문 v3)

서버에서 취향 항목은 **이 파일에 한 번만** 둔다. 아래가 같이 쓴다.
  - schemas.py: 설문 값(preferences)과 추가 질문 답(answers) 검사
  - clarifier.py: 추가 질문을 만들 때 선택지
  - taste_model.py: 취향 모델 요청 · Mock 취향 모델의 단어 찾기
화면(frontend/src/constants/preferences.ts)도 같은 목록을 상수로 둔다 → 바꿀 때는 두 곳을 같이 바꾼다.

L5(11/26): 언어권 · 형식 묶음 삭제, "이야기 유형"은 세부 장르 14개(genres)로.
L6 4단계(11/29, 작업지시서 0-2): PM 설문 v3 (`survey-v3-lexical-reviewed-rc1`, v1.0 공통 규격으로 확정)
  - genres: 14개 이름 그대로, 0~3개, 보낸 순서 = 순위 (0번째가 1순위)
  - moods: 9개 · topics: 16개(그중 extra 4개), 각 0~3개. **ID로 주고받는다** (예: warm_comforting), 화면에는 label
  - 분위기 · 주제로 후보를 거르지 않는다 (점수에만 반영)
  원본: C:\\dev\\v3\\03_취향설문\\survey_options_validated_or_draft.json
        (SHA-256 03dbb3ee72d323bccc247ad8d9885f5440d707a9cd44f596a0e116854fea8650)
  → tests/test_survey_v3.py 가 이 파일과 아래 상수가 같은지 확인한다 (원본이 없으면 그 테스트만 건너뜀)
"""
from dataclasses import dataclass

SURVEY_VERSION = "survey-v3-lexical-reviewed-rc1"


@dataclass(frozen=True)
class SurveyOption:
    """설문 선택지 하나 (분위기 · 주제)

    id: 주고받는 값 (영어 소문자 · _) / label: 화면 글자 / extra: "더 보기" 쪽 선택지인지
    cue_terms: 책 키워드 · 소개에서 찾을 단서 단어 (원본 JSON 그대로, Mock 취향 모델용)
    """
    id: str
    label: str
    extra: bool
    cue_terms: tuple[str, ...]


@dataclass(frozen=True)
class PreferenceGroup:
    """설문 묶음 하나: 화면 제목 + 보내는 값(options) + 최대 개수"""
    title: str
    options: tuple[str, ...]
    max_count: int


# 세부 장르 14개: 실제 CSV detailed_genres 값 그대로 (글자 하나까지, "·"은 가운뎃점 U+00B7).
# 순서 = 화면 순서. "문학 비평·작법"은 가운데 띄어쓰기 1칸. 장르는 ID 없이 이 이름을 그대로 주고받는다
GENRES: tuple[str, ...] = (
    "로맨스", "판타지·무협", "SF", "추리·스릴러", "공포·호러", "역사·전쟁", "모험",
    "성장·가족", "일상·힐링", "사회·심리", "동화·그림책", "에세이·기록", "시·희곡", "문학 비평·작법",
)
# 묶음마다 최대 3개 (장르는 순위 1·2·3)
GENRE_MAX = 3
MOOD_MAX = 3
TOPIC_MAX = 3

# 분위기 9개 (순서 = 원본 display_order)
MOODS: tuple[SurveyOption, ...] = (
    SurveyOption("warm_comforting", "따뜻하고 위로되는", False,
                 ("따뜻", "따스", "포근", "위로", "위안", "힐링", "치유", "힐링되는", "다독", "마음을 어루만", "훈훈")),
    SurveyOption("bright_humorous", "밝고 유쾌한", False,
                 ("유쾌", "유머", "웃음", "코믹", "익살", "재치", "폭소", "발랄", "명랑", "경쾌", "웃기")),
    SurveyOption("calm_lyrical", "잔잔하고 서정적인", False,
                 ("잔잔", "서정", "고요", "평온", "차분", "담담", "잔잔한", "시적 분위기", "여운", "감성적")),
    SurveyOption("moving", "감동적이고 뭉클한", False,
                 ("감동", "뭉클", "눈물", "가슴 뭉", "가슴 찡", "먹먹", "울림", "애틋")),
    SurveyOption("romantic", "설레고 낭만적인", False,
                 ("설렘", "설레", "두근", "로맨틱", "낭만", "풋풋", "달콤한 사랑", "애정 어린")),
    SurveyOption("tense_immersive", "긴장감 있고 몰입되는", False,
                 ("긴장감", "긴박", "숨막", "숨 막", "손에 땀", "반전", "스릴", "박진감", "서스펜스", "몰입감", "속도감")),
    SurveyOption("dark_heavy", "어둡고 무거운", False,
                 ("어둡", "어두운", "암울", "절망", "비극", "우울", "음울", "참혹", "잔혹", "불안감", "섬뜩", "공포", "소름", "기괴")),
    SurveyOption("mysterious_imaginative", "신비롭고 상상력을 자극하는", False,
                 ("신비", "몽환", "환상적", "환상 세계", "환상적인", "상상력", "마법 같은", "기묘", "꿈결", "초현실")),
    SurveyOption("thought_provoking", "생각할 거리를 주는", False,
                 ("성찰", "사유", "통찰", "철학적", "질문을 던", "생각하게", "돌아보게", "깊이 생각", "생각할 거리", "사색")),
)

# 관심 주제 16개 (순서 = 원본 display_order, 뒤 4개는 extra = "더 보기")
TOPICS: tuple[SurveyOption, ...] = (
    SurveyOption("love_romance", "사랑과 연애", False,
                 ("연애", "첫사랑", "짝사랑", "연인", "로맨스", "커플", "실연", "사랑 이야기", "사랑이야기", "사랑에 빠",
                  "남녀의 사랑", "사랑하는 남녀", "사랑과 이별", "연정", "애정 관계", "연애소설")),
    SurveyOption("family", "가족과 부모·자녀", False,
                 ("가족", "부모", "엄마", "아빠", "어머니", "아버지", "형제", "자매", "할머니", "할아버지", "육아", "부부",
                  "모녀", "부녀")),
    SurveyOption("friendship_relationships", "우정과 인간관계", False,
                 ("우정", "친구", "인간관계", "친구 관계", "동료", "화해", "소통", "관계 맺", "관계의", "따돌림")),
    SurveyOption("growth_identity", "성장과 자아 찾기", False,
                 ("성장", "자아", "정체성", "자기 발견", "자기발견", "자기 이해", "자기이해", "사춘기", "꿈을 찾", "자신을 찾",
                  "홀로서기", "자립", "자존감")),
    SurveyOption("mind_emotions", "마음과 감정", False,
                 ("감정", "심리", "불안", "외로움", "우울", "상처", "슬픔", "스트레스", "트라우마", "마음의 병", "마음의 상처",
                  "마음의 변화", "마음의 치유", "마음 돌봄")),
    SurveyOption("everyday_life", "일상과 삶의 의미", False,
                 ("일상", "인생", "삶의 의미", "삶의 방식", "삶의 지혜", "살아가는", "생활 속", "행복", "삶의 가치", "소소한",
                  "일상의")),
    SurveyOption("loss_mortality", "삶과 죽음·상실", False,
                 ("죽음", "상실", "애도", "장례", "사별", "생과 사", "삶과 죽음", "떠나보내", "세상을 떠", "생의 마지막")),
    SurveyOption("work_school_career", "일·학교·진로", False,
                 ("직장", "회사 생활", "회사생활", "직장인", "직장 생활", "취업", "직업", "진로", "학교생활", "학교 생활", "교실",
                  "입시", "학업", "일터", "사회생활", "청년 실업")),
    SurveyOption("social_issues", "사회문제와 차별", False,
                 ("사회문제", "사회 문제", "차별", "편견", "불평등", "빈곤", "인권", "노동", "폭력", "가난", "소수자", "혐오",
                  "젠더", "성차별")),
    SurveyOption("history", "역사와 시대", False,
                 ("역사", "전쟁", "식민지", "일제", "독립운동", "조선시대", "근현대", "한국전쟁", "혁명", "시대상", "과거사")),
    SurveyOption("travel_adventure", "여행과 모험", False,
                 ("여행", "모험", "탐험", "여정", "항해", "탐사", "배낭여행", "떠나는 길")),
    SurveyOption("nature_animals", "자연과 동물", False,
                 ("자연", "동물", "환경", "생태", "기후", "숲", "반려동물", "고양이", "강아지", "식물", "멸종")),
    SurveyOption("science_future", "과학과 미래", True,
                 ("과학", "미래 사회", "미래사회", "우주", "로봇", "인공지능", "외계", "기술 발전", "시간 여행", "시간여행",
                  "디스토피아", "복제 인간")),
    SurveyOption("crime_mystery", "범죄와 미스터리", True,
                 ("범죄", "살인", "추리", "미스터리", "수사", "탐정", "사건의 진실", "사건 해결", "범인", "실종")),
    SurveyOption("magic_imagination", "마법과 상상의 세계", True,
                 ("마법", "마법사", "마녀", "환상 세계", "환상세계", "상상의 세계", "가상 세계", "초능력", "요정", "괴물",
                  "용의 세계", "신화", "전설")),
    SurveyOption("literature_arts", "문학과 예술", True,
                 ("문학 비평", "문학비평", "문학론", "문학사", "시 창작", "소설 창작", "글쓰기", "작법", "창작론", "문학 연구",
                  "예술", "음악", "미술", "그림 그리", "작가의 삶")),
)

MOOD_IDS: tuple[str, ...] = tuple(o.id for o in MOODS)
TOPIC_IDS: tuple[str, ...] = tuple(o.id for o in TOPICS)
# ID → 선택지 (분위기 · 주제 ID 는 서로 겹치지 않음, 테스트로 확인)
OPTIONS_BY_ID: dict[str, SurveyOption] = {o.id: o for o in (*MOODS, *TOPICS)}

# 설문 3묶음 (순서 = 화면 순서 01~03). options = 요청에 보내는 값 (장르는 이름, 분위기 · 주제는 ID)
PREFERENCE_GROUPS: dict[str, PreferenceGroup] = {
    "genres": PreferenceGroup("세부 장르", GENRES, GENRE_MAX),
    "moods": PreferenceGroup("글의 분위기", MOOD_IDS, MOOD_MAX),
    "topics": PreferenceGroup("관심 주제", TOPIC_IDS, TOPIC_MAX),
}


def label_of(option_id: str) -> str:
    """분위기 · 주제 ID → 화면 글자 (모르는 값이면 그대로, 검사를 통과한 값만 들어오므로 실제로는 없음)"""
    option = OPTIONS_BY_ID.get(option_id)
    return option.label if option else option_id


@dataclass(frozen=True)
class ClarifyQuestionDef:
    """추가 질문 하나 (문장 검색에서만)

    name: 추천기에 넘길 합친 문장에 쓰는 짧은 이름 (예: " / 분위기: 따뜻하고 위로되는")
    options: 선택지 ID (L6 4단계: 설문과 같은 새 ID 목록. 언제 질문을 띄울지는 L6-2)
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
