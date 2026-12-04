"""L9.3 2단계: 추천 이유 근거 찾기 + 문장 만들기 (app/reasons.py, DB 없이 순수 함수)

작업지시서 2단계 목록: 유형 7가지 · R08 · R09 · R10 · R11, similar 가 단정형에 안 들어감, 고르지 않은 버튼 안 씀,
R11 최대 1개, 같은 뜻 중복 제거, 같은 입력 = 같은 문장, 빈칸 남지 않음, 길이(카드 · 상세)
L9.4: R01 · R04 · R05 · R07 PM 12/02 새 문장(장르 자리 = 고른 버튼 글자) · R12 (taste=True 일 때만)
"""
import itertools

import pytest

from app.preferences import GENRE_BUTTONS, MATERIAL_BUTTONS, STORY_BUTTONS
from app.reason_templates import REASON_TEMPLATES, TAG_EXPRESSIONS
from app.reasons import (
    Selection,
    build_reason,
    fill_template,
    find_evidence,
    variant_of,
)
from app.taste_model import build_taste_request

EVEN = "9788900000002"  # 마지막 숫자 짝수 → A
ODD = "9788900000001"  # 홀수 → B
C, S = "confirmed", "similar"

# 쓰는 태그 (태그 사전 · PM 표현 그대로)
SF = "G010"  # GB03 'SF 작품을'
MYSTERY = "G003"  # GB02 '미스터리 작품을'
ADVENTURE = "S043"  # SB05 '모험 이야기를 담은'
GROWTH = "S001"  # SB01 '인물의 성장 과정을 다루는'
HEALING = "S003"  # SB01 '마음의 치유를 다루는' (사전 순서로 S001 뒤)
ROMANCE_S = "S015"  # SB02 '연애 이야기를 담은' (romance_general)
CAT = "M050"  # MB04 '고양이가 등장하는'
LOVE_M = "M001"  # MB01 '사랑에 관한 이야기를 담은' (romance_general)
JEALOUSY = "M006"  # MB01 '질투를 다루는'

CARD_MAX = 60  # 카드 1문장 최대 글자 수 (L9.3 59자 → L9.4 가장 긴 조합 R05 50자)
DETAIL_MAX = 120  # 상세 최대 글자 수 (L9.3 82자 → L9.4 가장 긴 조합 R07 79자)


def sel(genres=(), stories=(), materials=()) -> Selection:
    return Selection(tuple(genres), tuple(stories), tuple(materials))


# ---------- 유형 7가지 (R01 ~ R07) + A/B ----------


@pytest.mark.parametrize(("isbn", "variant"), [(EVEN, "A"), (ODD, "B")])
def test_R01_장르만(isbn, variant):
    r = build_reason(isbn, ["GB03"], [(SF, C)], sel(["GB03"]))
    assert r.template_id == f"R01{variant}"
    assert r.short == "선택하신 판타지·SF 장르를 반영하여 추천했어요."  # L9.4: A/B 같은 문장
    assert r.detail == r.short


def test_R02_스토리만_A_B():
    assert build_reason(EVEN, [], [(ADVENTURE, C)], sel(stories=["SB05"])).short == "모험 이야기를 담은 작품이라 추천했어요."
    r = build_reason(ODD, [], [(ADVENTURE, C)], sel(stories=["SB05"]))
    assert (r.template_id, r.short) == ("R02B", "찾으시는 취향에 맞춰 모험 이야기를 담은 작품을 골랐어요.")


def test_R03_소재만():
    r = build_reason(EVEN, [], [(CAT, C)], sel(materials=["MB04"]))
    assert (r.template_id, r.short) == ("R03A", "고양이가 등장하는 작품이라 추천했어요.")


def test_R04_장르_스토리():
    r = build_reason(EVEN, ["GB03"], [(SF, C), (ADVENTURE, C)], sel(["GB03"], ["SB05"]))
    assert r.template_id == "R04A"
    assert r.short == "선택하신 판타지·SF 장르에서 모험 이야기를 담은 책을 골랐어요."
    assert r.detail == r.short


def test_R05_장르_소재():
    r = build_reason(ODD, ["GB03"], [(SF, C), (CAT, C)], sel(["GB03"], materials=["MB04"]))
    assert (r.template_id, r.short) == ("R05B", "선택하신 판타지·SF 장르에서 고양이가 등장하는 책을 골랐어요.")
    assert r.detail == r.short


def test_R06_스토리_소재_상세에_다른_쪽():
    a = build_reason(EVEN, [], [(ADVENTURE, C), (CAT, C)], sel(stories=["SB05"], materials=["MB04"]))
    assert (a.template_id, a.short) == ("R06A", "모험 이야기를 담은 작품이라 추천했어요.")
    assert a.detail == "모험 이야기를 담은 작품이에요. 고양이가 등장하는 책이기도 해요."
    b = build_reason(ODD, [], [(ADVENTURE, C), (CAT, C)], sel(stories=["SB05"], materials=["MB04"]))
    assert (b.template_id, b.short) == ("R06B", "고양이가 등장하는 작품이라 추천했어요.")


def test_R07_장르_스토리_소재():
    r = build_reason(EVEN, ["GB03"], [(SF, C), (ADVENTURE, C), (CAT, C)], sel(["GB03"], ["SB05"], ["MB04"]))
    assert r.template_id == "R07A"
    assert r.short == "선택하신 판타지·SF 장르에서 모험 이야기를 담은 책을 골랐어요."
    assert r.detail == "선택하신 판타지·SF 장르에서 모험 이야기를 담은 책을 골랐어요. 고양이가 등장하는 책이기도 해요."
    # L9.4: B 도 같은 문장 (예전 R07B 는 카드가 소재 쪽이었음)
    b = build_reason(ODD, ["GB03"], [(SF, C), (ADVENTURE, C), (CAT, C)], sel(["GB03"], ["SB05"], ["MB04"]))
    assert (b.template_id, b.short, b.detail) == ("R07B", r.short, r.detail)


# ---------- 장르 근거 ----------


def test_장르_G_태그가_없으면_버튼_글자_분류():
    """L9.4: G 태그가 없어도 있어도 장르 자리는 버튼 글자"""
    r = build_reason(EVEN, ["GB02"], [], sel(["GB02"]))
    assert r.short == "선택하신 추리·스릴러 장르를 반영하여 추천했어요."


def test_장르_similar_G_태그나_다른_버튼의_G_태그는_장르_표현에_안_씀():
    # GB02 를 골랐고 책은 GB02 · GB03 에 속함. SF(GB03) 는 confirmed 지만 고른 버튼이 아님, 미스터리는 similar
    ev = find_evidence(["GB02", "GB03"], [(SF, C), (MYSTERY, S)], sel(["GB02"]))
    assert ev.genre_label == "추리·스릴러"


def test_장르는_고른_순위가_높은_버튼_먼저():
    ev = find_evidence(["GB02", "GB03"], [(SF, C), (MYSTERY, C)], sel(["GB03", "GB02"]))
    assert ev.genre_label == "판타지·SF"


def test_책이_고른_장르에_속하지_않으면_장르_근거_없음():
    """G 태그가 confirmed 여도 책의 장르 버튼(major_genre_ids)에 없으면 쓰지 않음"""
    assert find_evidence(["GB05"], [(SF, C)], sel(["GB03"])).genre_label is None


# ---------- 스토리 · 소재 근거 ----------


def test_고르지_않은_버튼의_confirmed_태그는_안_씀():
    """모험(SB05) · 고양이(MB04)가 confirmed 여도 고른 버튼이 SB01 · MB01 이면 근거가 아님 → 숨김"""
    r = build_reason(EVEN, [], [(ADVENTURE, C), (CAT, C)], sel(stories=["SB01"], materials=["MB01"]))
    assert r.template_id == "R10" and r.short == r.detail == ""


def test_버튼_안에서는_태그_사전_순서_고른_버튼은_고른_순서():
    ev = find_evidence([], [(HEALING, C), (GROWTH, C), (ADVENTURE, C)], sel(stories=["SB05", "SB01"]))
    assert ev.story.tag_id == ADVENTURE  # 먼저 고른 버튼
    ev = find_evidence([], [(HEALING, C), (GROWTH, C)], sel(stories=["SB05", "SB01"]))
    assert ev.story.tag_id == GROWTH  # SB05 에 없으면 다음 버튼, 그 안에서는 사전 순(S001 → S003)


def test_같은_뜻_묶음은_한_번만_소재는_다음_후보():
    # 연애(S015)와 사랑(M001)은 같은 묶음 romance_general → 소재는 질투(M006)
    ev = find_evidence([], [(ROMANCE_S, C), (LOVE_M, C), (JEALOUSY, C)], sel(stories=["SB02"], materials=["MB01"]))
    assert (ev.story.tag_id, ev.material.tag_id) == (ROMANCE_S, JEALOUSY)
    # 다음 후보가 없으면 소재 근거 없음 → 스토리만 (R08: 소재도 골랐지만 한쪽만 맞음)
    r = build_reason(EVEN, [], [(ROMANCE_S, C), (LOVE_M, C)], sel(stories=["SB02"], materials=["MB01"]))
    assert "사랑에 관한" not in r.detail and r.template_id == "R08"


# ---------- R08 일부만 맞음 ----------


def test_R08_스토리_소재를_골랐는데_한쪽만_맞음():
    r = build_reason(EVEN, [], [(ADVENTURE, C)], sel(stories=["SB05"], materials=["MB04"]))
    assert r.template_id == "R08"
    assert r.short == "요청하신 취향 중 일부에 맞는 작품이에요."
    assert r.detail == "요청하신 취향 중 일부에 맞는 작품이에요. 모험 이야기를 담은 작품이라 추천했어요."
    r = build_reason(EVEN, [], [(CAT, C)], sel(stories=["SB05"], materials=["MB04"]))
    assert r.template_id == "R08" and "고양이가 등장하는" in r.detail


def test_장르가_맞으면_R08_대신_장르가_든_틀():
    r = build_reason(EVEN, ["GB03"], [(SF, C), (ADVENTURE, C)], sel(["GB03"], ["SB05"], ["MB04"]))
    assert r.template_id == "R04A"


# ---------- R11 비단정 (similar) ----------


def test_similar_는_단정형_틀에_안_들어감_R11_만():
    r = build_reason(EVEN, [], [(ADVENTURE, S)], sel(stories=["SB05"]))
    assert r.template_id == "R11"
    assert r.short == r.detail == "선택하신 ‘판타지·모험’ 취향과 관련이 있을 것으로 보이는 작품이에요."
    assert "모험 이야기를 담은" not in r.detail  # similar 태그 표현은 문장에 없음


def test_장르만_확인이면_카드는_장르_상세에_R11_덧붙임():
    r = build_reason(ODD, ["GB03"], [(SF, C), (ADVENTURE, S)], sel(["GB03"], ["SB05"]))
    assert r.template_id == "R01B+R11"
    assert r.short == "선택하신 판타지·SF 장르를 반영하여 추천했어요."
    assert r.detail == "선택하신 판타지·SF 장르를 반영하여 추천했어요. 선택하신 ‘판타지·모험’ 취향과 관련이 있을 것으로 보이는 작품이에요."


def test_R11_은_최대_1개_고른_순서로_첫_번째_스토리_먼저():
    tags = [(GROWTH, S), (ADVENTURE, S), (CAT, S)]
    r = build_reason(EVEN, [], tags, sel(stories=["SB05", "SB01"], materials=["MB04"]))
    assert r.detail.count("선택하신") == 1 and "‘판타지·모험’" in r.detail
    r = build_reason(EVEN, [], [(CAT, S)], sel(stories=["SB05"], materials=["MB04"]))
    assert "‘일상·취미·생활’" in r.short


def test_L8_1_R11_에는_스토리_SB02_새_표시명_소재_MB01_은_그대로():
    """L8.1(12/04): R11 문장에 들어가는 버튼 글자 — SB02 는 "만남·연애·이별", MB01 은 "사랑·연애" (근거 태그 · ID 는 그대로)"""
    r = build_reason(EVEN, [], [(ROMANCE_S, S)], sel(stories=["SB02"]))
    assert r.template_id == "R11"
    assert r.short == r.detail == "선택하신 ‘만남·연애·이별’ 취향과 관련이 있을 것으로 보이는 작품이에요."
    r = build_reason(EVEN, [], [(LOVE_M, S)], sel(materials=["MB01"]))
    assert r.short == "선택하신 ‘사랑·연애’ 취향과 관련이 있을 것으로 보이는 작품이에요."


def test_스토리_소재_confirmed_근거가_있으면_R11_안_씀():
    r = build_reason(EVEN, [], [(ADVENTURE, C), (CAT, S)], sel(stories=["SB05"], materials=["MB04"]))
    assert "선택하신" not in r.detail


def test_R11_도_고른_버튼만():
    r = build_reason(EVEN, [], [(CAT, S)], sel(stories=["SB05"]))  # MB04 는 안 고름
    assert r.template_id == "R10"


def test_장르_버튼의_similar_는_R11_에_안_씀():
    r = build_reason(EVEN, [], [(SF, S)], sel(["GB03"]))  # 책이 GB03 에 속하지 않음
    assert r.template_id == "R10"


# ---------- R09 · R10 ----------


def test_R09_는_의미_검색이고_다른_근거가_없을_때만():
    r = build_reason(EVEN, [], [], sel(), semantic=True)
    assert (r.template_id, r.short) == ("R09", "입력하신 내용과 책 소개가 관련 있는 작품으로 찾았어요.")
    assert build_reason(EVEN, ["GB03"], [], sel(["GB03"]), semantic=True).template_id == "R01A"  # 장르가 우선
    assert build_reason(EVEN, [], [(ADVENTURE, S)], sel(stories=["SB05"]), semantic=True).template_id == "R11"


def test_R10_근거가_없으면_숨김():
    r = build_reason(EVEN, [], [], sel())
    assert (r.template_id, r.short, r.detail) == ("R10", "", "")
    assert build_reason(EVEN, [], [(ADVENTURE, C)], sel()).template_id == "R10"  # 아무것도 안 고름


# ---------- 같은 입력 = 같은 문장, 안전 ----------


def test_같은_입력이면_같은_문장_태그_순서가_달라도():
    tags = [(SF, C), (ADVENTURE, C), (CAT, C), (GROWTH, S)]
    s = sel(["GB03"], ["SB05", "SB01"], ["MB04"])
    first = build_reason(ODD, ["GB03"], tags, s)
    assert all(build_reason(ODD, ["GB03"], list(p), s) == first for p in itertools.permutations(tags))


def test_variant_는_ISBN_마지막_숫자():
    assert [variant_of(i) for i in ("9788900000000", "9788900000005", "9788900000008", "")] == ["A", "B", "A", "A"]


def test_사전에_없는_태그나_HTML_모양_값은_무시():
    tags = [("<script>", C), ("X999", C), (ADVENTURE, "unknown")]
    r = build_reason(EVEN, ["<b>"], tags, sel(stories=["SB05"]))
    assert r.template_id == "R10"


def test_추가_질문_답도_고른_버튼_설문_다음_순서_중복_제거():
    request = build_taste_request("", [
        {"question_id": "mood", "choices": ["SB05", "SB01"], "text": None, "skipped": False},
        {"question_id": "theme", "choices": [], "text": None, "skipped": True},
    ], {"genres": ["GB03"], "moods": ["SB01"], "topics": ["MB04"]})
    assert Selection.from_request(request) == sel(["GB03"], ["SB01", "SB05"], ["MB04"])


# ---------- 빈칸 · 길이 (모든 표현) ----------


def _all_slots():
    """모든 표현 조합에 쓸 빈칸 값 목록 (L9.4: 장르는 장르 버튼 글자 7개)"""
    genres = [b.label for b in GENRE_BUTTONS]
    stories = [e.reason_modifier for e in TAG_EXPRESSIONS if e.reason_type == "story"]
    materials = [e.reason_modifier for e in TAG_EXPRESSIONS if e.reason_type == "material"]
    labels = [b.label for b in (*STORY_BUTTONS, *MATERIAL_BUTTONS)]
    return genres, stories, materials, labels


def test_모든_표현으로_채워도_빈칸이_남지_않음():
    genres, stories, materials, labels = _all_slots()
    for template in REASON_TEMPLATES:
        for g, s, m, label in zip(itertools.cycle(genres), stories, itertools.cycle(materials), itertools.cycle(labels)):
            slots = {"genre_label": g, "story_modifier": s, "material_modifier": m,
                     "verified_modifier": s, "selected_button_label": label}
            short, detail = fill_template(template.template_id, slots)
            assert not any(ch in short + detail for ch in "{}"), template.template_id


def test_빈칸이_비면_그_틀은_쓰지_않음():
    assert fill_template("R04A", {"genre_label": "판타지·SF", "story_modifier": None}) is None
    assert fill_template("R04A", {"genre_label": "판타지·SF", "story_modifier": ""}) is None


def test_가장_긴_조합도_카드_상세_길이_안():
    """글자 수는 표현 길이의 합이라, 종류마다 가장 긴 표현을 넣은 경우가 가장 길다"""
    genres, stories, materials, labels = _all_slots()
    longest = {"genre_label": max(genres, key=len), "story_modifier": max(stories, key=len),
               "material_modifier": max(materials, key=len), "verified_modifier": max(stories + materials, key=len),
               "selected_button_label": max(labels, key=len)}
    r11 = fill_template("R11", longest)[1]
    for template in REASON_TEMPLATES:
        short, detail = fill_template(template.template_id, longest)
        if template.match_type == "G":
            detail = f"{detail} {r11}"  # 장르 + R11 상세
        assert len(short) <= CARD_MAX and len(detail) <= DETAIL_MAX, (template.template_id, len(short), len(detail))


# ---------- L9.4: PM 12/02 새 문장 · R12 ----------


def test_L9_4_장르_든_틀은_PM_새_문장_A_B_같음():
    """작업지시서 0장 표 그대로 (장르 = 판타지·SF, 스토리 = 모험, 소재 = 고양이)"""
    slots = {"genre_label": "판타지·SF", "story_modifier": "모험 이야기를 담은", "material_modifier": "고양이가 등장하는"}
    r04 = "선택하신 판타지·SF 장르에서 모험 이야기를 담은 책을 골랐어요."
    expected = {
        "R01": ("선택하신 판타지·SF 장르를 반영하여 추천했어요.",) * 2,
        "R04": (r04, r04),
        "R05": ("선택하신 판타지·SF 장르에서 고양이가 등장하는 책을 골랐어요.",) * 2,
        "R07": (r04, r04 + " 고양이가 등장하는 책이기도 해요."),
    }
    for number, texts in expected.items():
        assert fill_template(number + "A", slots) == fill_template(number + "B", slots) == texts, number


def test_L9_4_confirmed_G_태그가_있어도_문장에는_버튼_글자():
    """SF(G010) confirmed 가 있어도 "SF 작품" 이 아니라 고른 버튼 글자 "판타지·SF" """
    for isbn in (EVEN, ODD):
        for stories, materials, tags in (((), (), [(SF, C)]), (["SB05"], (), [(SF, C), (ADVENTURE, C)]),
                                         ((), ["MB04"], [(SF, C), (CAT, C)]),
                                         (["SB05"], ["MB04"], [(SF, C), (ADVENTURE, C), (CAT, C)])):
            r = build_reason(isbn, ["GB03"], tags, sel(["GB03"], stories, materials))
            assert "선택하신 판타지·SF 장르" in r.short and "SF 작품" not in r.short + r.detail, r.template_id


def test_L9_4_similar_는_여전히_단정_틀에_안_들어감():
    r = build_reason(EVEN, ["GB03"], [(SF, S), (ADVENTURE, S), (CAT, S)], sel(["GB03"], ["SB05"], ["MB04"]), taste=True)
    assert r.template_id == "R01A+R11"
    assert "모험 이야기를 담은" not in r.detail and "고양이가 등장하는" not in r.detail


R12_TEXT = "선택하신 취향을 고려하여 추천한 작품이에요."


def test_L9_4_R12_는_taste_일_때만_근거가_없으면():
    r = build_reason(EVEN, [], [], sel(stories=["SB05"]), taste=True)
    assert (r.template_id, r.short, r.detail) == ("R12", R12_TEXT, R12_TEXT)
    assert build_reason(EVEN, [], [], sel(stories=["SB05"])).template_id == "R10"  # taste 아님(ml_mock 등) → 숨김


def test_L9_4_장르만_골랐는데_책이_장르_밖이면_R12():
    assert build_reason(EVEN, ["GB05"], [(SF, C)], sel(["GB03"]), taste=True).template_id == "R12"


def test_L9_4_우선순위_근거_R11_R09_가_R12_보다_먼저():
    assert build_reason(EVEN, ["GB03"], [], sel(["GB03"]), taste=True).template_id == "R01A"
    assert build_reason(EVEN, [], [(ADVENTURE, C)], sel(stories=["SB05"]), taste=True).template_id == "R02A"
    assert build_reason(EVEN, [], [(ADVENTURE, C)], sel(stories=["SB05"], materials=["MB04"]), taste=True).template_id == "R08"
    assert build_reason(EVEN, [], [(ADVENTURE, S)], sel(stories=["SB05"]), taste=True).template_id == "R11"
    assert build_reason(EVEN, [], [], sel(stories=["SB05"]), semantic=True, taste=True).template_id == "R09"


def test_L9_4_has_any_는_장르_스토리_소재_중_하나라도():
    assert not sel().has_any()
    assert all(s.has_any() for s in (sel(["GB03"]), sel(stories=["SB05"]), sel(materials=["MB04"])))
