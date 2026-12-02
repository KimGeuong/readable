"""추천 이유 문장 만들기 (L9.3 2단계, 결정기록 L9.3 ①~⑤)

생성형 AI 없이 **문장 틀(reason_templates.py) + 태그 표현**으로 만든다. DB 를 쓰지 않는 순수 함수만 있다
(책의 태그 · 장르 버튼은 부르는 쪽이 넘겨준다 → 3단계에서 router 가 연결).

순서
  1) 근거 찾기 find_evidence: 책의 태그(confirmed/similar) · 장르 버튼 × 사용자가 **직접 고른** 버튼
     - 장르(G): 고른 장르 버튼(순위 순) 중 책이 속한 첫 버튼의 **버튼 글자** (L9.4: PM 틀 "선택하신 ___ 장르",
                confirmed G 태그가 있어도 문장에는 버튼 글자)
     - 스토리(S) · 소재(M): 고른 버튼 순서대로, 그 버튼의 **confirmed** 태그(태그 사전 순) 중 첫 번째. 각 1개
       같은 뜻 묶음(display_dedup_group)이면 스토리를 남기고 소재는 다음 후보로
     - R11 용: 스토리 · 소재 근거가 하나도 없을 때만, 고른 S/M 버튼(스토리 → 소재) 중 책의 similar 태그가 속한 첫 버튼 1개
  2) 문장 만들기 make_reason_text: 우선순위 R01~R08 → R11 → R09 → R12 → R10(숨김)
     - 근거 조합 G/S/M/GS/GM/SM/GSM → R01~R07, A/B 는 ISBN 마지막 숫자 (짝수 A · 홀수 B)
     - 일부만 맞음(장르 근거 없이 스토리 · 소재 중 하나만, 고른 다른 묶음은 안 맞음) → R08
     - 장르만 맞고 R11 근거가 있으면: 카드 = 장르 문장, 상세 = 장르 문장 + R11 문장
     - R09: 부르는 쪽이 "의미 검색으로 찾음"(semantic=True)이라고 할 때만 (ai 추천기 + 입력 문장, 결정기록 L9.3 ④)
     - R12: 부르는 쪽이 "진짜 AI 가 고른 취향으로 찾음"(taste=True)이라고 할 때만 (ai 추천기 + 고른 버튼 1개 이상,
            결정기록 L9.4 ④). R09 가 되면 R09 가 먼저
     - 빈칸이 하나라도 비면 그 틀은 쓰지 않는다

⚠️ similar 태그는 R11 에만 쓴다. 단정형 틀(R01~R08)에는 confirmed 만 들어간다
⚠️ 문장에는 상수 글자만 들어간다 (태그 사전에 없는 tag_id 는 무시, DB 글자 없음)
"""
from dataclasses import dataclass

from app.preferences import label_of
from app.reason_templates import EXPRESSIONS_BY_TAG, TAG_EXPRESSIONS, TEMPLATES_BY_ID, TagExpression
from app.standard_tags import TAGS_BY_ID
from app.taste_model import TasteRequest

CONFIRMED = "confirmed"
SIMILAR = "similar"

# 태그 사전 순서 (= 원본 CSV 줄 순서). 한 버튼에 confirmed 태그가 여럿이면 앞의 것
TAG_ORDER = {e.tag_id: i for i, e in enumerate(TAG_EXPRESSIONS)}
# 근거 조합 → 문장 틀 번호 (A/B 는 따로)
TEMPLATE_BY_KINDS = {"G": "R01", "S": "R02", "M": "R03", "GS": "R04", "GM": "R05", "SM": "R06", "GSM": "R07"}


@dataclass(frozen=True)
class Selection:
    """사용자가 직접 고른 버튼 (순서 = 고른 순서. 장르는 순위)

    stories · materials 는 설문 → 추가 질문 답 순서로 합치고 중복을 뺀 것 (결정기록 L9.3 ②)
    """
    genres: tuple[str, ...] = ()
    stories: tuple[str, ...] = ()
    materials: tuple[str, ...] = ()

    @classmethod
    def from_request(cls, request: TasteRequest) -> "Selection":
        """취향 모델 요청(build_taste_request 결과)에서 — 추천에 쓴 것과 같은 순서 · 같은 중복 제거"""
        return cls(tuple(request.genres), tuple(request.moods), tuple(request.topics))

    def has_any(self) -> bool:
        """장르 · 스토리 · 소재 중 하나라도 골랐는지 (R12 조건, 결정기록 L9.4 ④)"""
        return bool(self.genres or self.stories or self.materials)


@dataclass(frozen=True)
class Evidence:
    """이 책에서 찾은 근거. 없으면 None"""
    genre_label: str | None = None  # 고른 장르 버튼 글자 (예: "판타지·SF")
    story: TagExpression | None = None  # confirmed 스토리 태그 표현
    material: TagExpression | None = None  # confirmed 소재 태그 표현
    similar_button: str | None = None  # R11: similar 태그가 겹친 고른 버튼 ID (예: SB05)


@dataclass(frozen=True)
class ReasonText:
    """만든 이유. 숨김(R10)이면 short · detail 모두 빈 글자"""
    template_id: str  # 쓴 틀 (예: "R04A", 장르 + R11 이면 "R01B+R11", 숨김은 "R10")
    short: str  # 카드 1문장
    detail: str  # 상세 1~2문장


def variant_of(isbn13: str) -> str:
    """A/B 고르기: ISBN 마지막 숫자 짝수 → A, 홀수 → B (같은 책은 항상 같은 문장, 결정기록 L9.3 ③)"""
    last = isbn13[-1:] if isbn13 else ""
    return "B" if last.isdigit() and int(last) % 2 == 1 else "A"


def _button_of(tag_id: str) -> str:
    return TAGS_BY_ID[tag_id].button_id


def _first_expression(tag_ids: list[str], buttons: tuple[str, ...], reason_type: str,
                      skip_groups: set[str]) -> TagExpression | None:
    """고른 버튼 순서대로, 그 버튼에 속한 태그(사전 순) 중 첫 표현. 같은 뜻 묶음(skip_groups)은 건너뜀"""
    for button in buttons:
        for tag_id in tag_ids:
            expression = EXPRESSIONS_BY_TAG[tag_id]
            if (expression.reason_type == reason_type and _button_of(tag_id) == button
                    and expression.display_dedup_group not in skip_groups):
                return expression
    return None


def find_evidence(book_genres: list[str], book_tags: list[tuple[str, str]], selection: Selection) -> Evidence:
    """근거 찾기. book_genres = 책의 장르 버튼(major_genre_ids_json), book_tags = [(tag_id, tag_status), ...]"""
    known = [(t, s) for t, s in book_tags if t in EXPRESSIONS_BY_TAG and t in TAGS_BY_ID]  # 사전에 없는 태그는 무시
    confirmed = sorted({t for t, s in known if s == CONFIRMED}, key=TAG_ORDER.__getitem__)
    similar = sorted({t for t, s in known if s == SIMILAR}, key=TAG_ORDER.__getitem__)

    # 장르: 고른 장르(순위 순) 중 책이 속한 첫 버튼의 글자 (L9.4: G 태그 표현은 쓰지 않음)
    genre_label = next((label_of(b) for b in selection.genres if b in book_genres), None)

    # 스토리 → 소재 (같은 뜻 묶음이면 소재는 다음 후보). confirmed 만
    story = _first_expression(confirmed, selection.stories, "story", set())
    material = _first_expression(confirmed, selection.materials, "material",
                                 {story.display_dedup_group} if story else set())

    # R11: 스토리 · 소재 confirmed 근거가 없을 때만, 고른 S/M 버튼 중 similar 태그가 겹친 첫 버튼 하나
    similar_button = None
    if story is None and material is None:
        similar_buttons = {_button_of(t) for t in similar}
        similar_button = next((b for b in (*selection.stories, *selection.materials) if b in similar_buttons), None)
    return Evidence(genre_label, story, material, similar_button)


def fill_template(template_id: str, slots: dict[str, str | None]) -> tuple[str, str] | None:
    """틀의 빈칸을 채워 (카드 문장, 상세 문장). 필요한 빈칸이 하나라도 비면 None (그 틀은 쓰지 않음)"""
    template = TEMPLATES_BY_ID[template_id]
    values = {slot: slots.get(slot) for slot in template.required_slots}
    if not all(values.values()):
        return None
    return template.reason_short.format_map(values), template.reason_detail.format_map(values)


def make_reason_text(isbn13: str, evidence: Evidence, selection: Selection, semantic: bool = False,
                     taste: bool = False) -> ReasonText:
    """근거 → 이유 문장 (우선순위 R01~R08 → R11 → R09 → R12 → R10)"""
    variant = variant_of(isbn13)
    story = evidence.story.reason_modifier if evidence.story else None
    material = evidence.material.reason_modifier if evidence.material else None
    slots = {"genre_label": evidence.genre_label, "story_modifier": story, "material_modifier": material,
             "verified_modifier": story or material}
    matched = "".join(kind for kind, value in (("G", evidence.genre_label), ("S", story), ("M", material)) if value)
    r11_label = label_of(evidence.similar_button) if evidence.similar_button else None

    # 1) 단정형 (confirmed 근거)
    if matched:
        chosen = {kind for kind, buttons in (("G", selection.genres), ("S", selection.stories),
                                             ("M", selection.materials)) if buttons}
        partial = matched in ("S", "M") and bool(chosen - {matched})  # 장르 없이 한쪽만 맞고, 고른 다른 묶음은 안 맞음
        template_id = "R08" if partial else TEMPLATE_BY_KINDS[matched] + variant
        texts = fill_template(template_id, slots)
        if texts:
            short, detail = texts
            # 장르만 맞고 similar 가 겹치면 상세에 비단정 문장 하나를 덧붙임 (R11 최대 1개)
            if matched == "G" and r11_label:
                detail = f"{detail} {fill_template('R11', {'selected_button_label': r11_label})[1]}"
                template_id += "+R11"
            return ReasonText(template_id, short, detail)

    # 2) R11 단독 (비단정)
    if r11_label:
        short, detail = fill_template("R11", {"selected_button_label": r11_label})
        return ReasonText("R11", short, detail)

    # 3) R09 의미 검색 · 4) R12 고른 취향(ai) · 5) R10 숨김
    if semantic:
        short, detail = fill_template("R09", {})
        return ReasonText("R09", short, detail)
    if taste:
        short, detail = fill_template("R12", {})
        return ReasonText("R12", short, detail)
    return ReasonText("R10", "", "")


def build_reason(isbn13: str, book_genres: list[str], book_tags: list[tuple[str, str]],
                 selection: Selection, semantic: bool = False, taste: bool = False) -> ReasonText:
    """책 하나의 이유 (근거 찾기 + 문장 만들기)"""
    return make_reason_text(isbn13, find_evidence(book_genres, book_tags, selection), selection, semantic, taste)
