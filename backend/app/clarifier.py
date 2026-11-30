"""추가 질문 판단 모듈: "문장 검색 뒤에 질문을 더 할지, 한다면 무엇을 물을지"만 정한다. (L3 작업지시서 3-5)

recommender.py 와 같은 구조다.
  - Clarifier: 판단기가 지켜야 할 약속 (Mock이든 AI든 next_question()만 있으면 된다)
  - MockClarifier: 단어 규칙으로 판단하는 임시 판단기
  - build_clarifier(): .env 의 CLARIFIER 값으로 판단기를 고른다 (없으면 mock, 모르는 이름이면 서버 시작 실패)
  - 판단기는 서버가 켜질 때 한 번만 만들어 app.state 에 둔다 (main.py 의 lifespan)

"답이 이미 2개면 더 묻지 않는다"는 router(routers/preferences.py)가 먼저 지킨다.
→ 나중에 AI 판단기로 바뀌어도 최대 2번은 항상 지켜진다.

프론트 가짜 모드(frontend/src/api/mock.ts)도 같은 규칙을 흉내 낸다. 규칙을 바꾸면 두 곳을 같이 바꾼다.
⚠️ 검색 문장·직접 입력은 로그에 남기지 않는다.
"""
from typing import Protocol

from fastapi import Request

from app.preferences import CLARIFY_QUESTIONS, ClarifyQuestionDef
from app.schemas import ClarifyAnswer


class Clarifier(Protocol):
    """판단기가 지켜야 할 약속: 다음에 물을 질문 하나, 없으면 None"""

    def next_question(self, query: str, answers: list[ClarifyAnswer]) -> ClarifyQuestionDef | None: ...


# 이 단어가 원문이나 직접 입력에 있으면 "그 질문은 이미 말했다"고 본다 (작업지시서 3-5 표)
# L8 2단계: mood = 스토리 질문, theme = 소재 질문. 원래 단어는 그대로 두고(L3 시연 예가 같게 동작)
#   새 버튼에 맞는 단어만 뒤에 더함 — 스토리: 설레 · 실화 · 갈등 / 소재: 과학 · 직업 · 심리 · 취미
#   화면 가짜 모드(frontend/src/utils/preferenceRules.ts)도 같은 목록 → L8 5단계에서 같이 바꿈
ALREADY_SAID_WORDS: dict[str, tuple[str, ...]] = {
    "mood": (
        "힐링", "위로", "편안", "따뜻", "잔잔", "긴장", "몰입", "유쾌", "무서", "슬프", "감동", "스릴",
        "설레", "실화", "갈등",
    ),
    "theme": (
        "성장", "우정", "관계", "추리", "미스터리", "사랑", "로맨스",
        "이별", "일상", "여행", "판타지", "모험", "가족", "역사",
        "과학", "직업", "심리", "취미",
    ),
}


class MockClarifier:
    """단어 규칙 임시 판단기

    아직 답하지도 · 건너뛰지도 않았고, 원문 + 직접 입력에 그 질문의 단어가 없는 질문 중 첫 번째.
    - 건너뛴 질문은 다시 묻지 않는다
    - 고른 선택지의 글자는 보지 않는다 (원문 + 직접 입력만, 결정기록 11/25 L3 Q5)
    """

    def next_question(self, query, answers):
        done = {a.question_id for a in answers}  # 답했거나 건너뛴 질문
        said = " ".join([query, *(a.text for a in answers if a.text)])
        for question in CLARIFY_QUESTIONS:
            if question.id in done:
                continue
            if any(word in said for word in ALREADY_SAID_WORDS[question.id]):
                continue
            return question
        return None


def build_clarifier(name: str) -> Clarifier:
    """CLARIFIER 이름으로 판단기를 만든다. 모르는 이름이면 서버가 켜지지 않게 에러."""
    name = name.strip().lower()
    if name == "mock":
        return MockClarifier()
    # 나중에 추가 예: if name == "azure": return AzureClarifier(...)
    raise ValueError(f"알 수 없는 CLARIFIER 값입니다: {name!r} (사용 가능: mock)")


def get_clarifier(request: Request) -> Clarifier:
    """API 요청마다 '서버가 켜질 때 만들어 둔' 판단기를 꺼내 준다."""
    return request.app.state.clarifier
