"""L9.3 2단계: 이유 문장 틀 18종(L9.4 부터 R12 더해 19종) · 태그 표현 200개 상수 (app/reason_templates.py)

1) 원본 CSV 대조 — 원본(C:\\dev\\v6\\, 저장소 밖)이 없으면 이 묶음만 건너뜀 (L8 test_survey_v4.py 방식)
   원본 위치: 환경변수 READABLE_V6_DIR (없으면 C:\\dev\\v6)
2) 상수끼리 맞는지 (원본 없이도 항상 돔): 태그 사전과 같은 순서 · 빈 표현 없음 · 틀의 빈칸 = required_slots
"""
import csv
import hashlib
import io
import os
import re
from pathlib import Path

import pytest

from app.preferences import BUTTONS_BY_ID
from app.reason_templates import (
    EVIDENCE_POLICY,
    PM_1202_ADDED,
    PM_1202_CHANGED,
    REASON_TEMPLATES,
    TAG_EXPRESSIONS,
)
from app.standard_tags import STANDARD_TAGS
from tests.test_survey_v4 import pm_label  # L8.1 허락분(12/04): SB02 표시명 변경 예외 (한 곳에 둠)

V6_DIR = Path(os.environ.get("READABLE_V6_DIR", r"C:\dev\v6"))
TEMPLATES_PATH = V6_DIR / "recommendation_reason_templates_200_v1_1.csv"
EXPRESSIONS_PATH = V6_DIR / "keyword_expression_mapping_200_v1.csv"
# 작업지시서 L9.3 에 적힌 값 (1단계에서 일치 확인)
TEMPLATES_SHA256 = "932984a5e2e8c1fcbcf1c6100ef37652a8b3992517142ad2718a42f98702eb5a"
EXPRESSIONS_SHA256 = "1f010cc10aa81371c22974f203a350d20967a77a688fc3f238bbf38516cf204b"
EXPRESSION_COLUMNS = ("reason_type", "reason_modifier", "genre_noun", "genre_object", "display_dedup_group")
SLOT = re.compile(r"\{(\w+)\}")


def _read(path: Path) -> tuple[str, list[dict[str, str]]]:
    """(SHA-256, 줄 목록). UTF-8 BOM 은 떼고 읽는다"""
    raw = path.read_bytes()
    return hashlib.sha256(raw).hexdigest(), list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


# ---------- 1) 원본 CSV 대조 (파일이 없으면 건너뜀) ----------

needs_v6 = pytest.mark.skipif(not (TEMPLATES_PATH.exists() and EXPRESSIONS_PATH.exists()),
                              reason="원본 이유 템플릿 · 표현 CSV 가 없음 (저장소 밖 데이터)")


@pytest.fixture(scope="module")
def templates_csv():
    return _read(TEMPLATES_PATH)


@pytest.fixture(scope="module")
def expressions_csv():
    return _read(EXPRESSIONS_PATH)


@needs_v6
def test_원본_파일은_작업지시서의_판(templates_csv, expressions_csv):
    assert templates_csv[0] == TEMPLATES_SHA256
    assert expressions_csv[0] == EXPRESSIONS_SHA256
    assert len(templates_csv[1]) == 18 and len(expressions_csv[1]) == 200


@needs_v6
def test_문장_틀_상수가_원본과_같음(templates_csv):
    """notes(설명) 칸을 뺀 모든 칸이 같다. 순서도 원본 줄 순서

    L9.4: PM 12/02 채팅으로 바뀐 틀(PM_1202_CHANGED 8줄)과 새 R12(PM_1202_ADDED)만 빼고 나머지는 계속 한 글자 대조.
    바뀐 줄도 원본에 같은 순서로 있는지(틀 번호 · 종류 · A/B · ui_action)는 확인한다
    """
    def row(t):
        return (t["template_id"], t["match_type"], t["variant"], tuple(s for s in t["required_slots"].split("|") if s),
                t["reason_short"], t["reason_detail"], t["apply_condition"], t["ui_action"])
    original = [row(r) for r in templates_csv[1]]
    ours = [(t.template_id, t.match_type, t.variant, t.required_slots, t.reason_short, t.reason_detail,
             t.apply_condition, t.ui_action) for t in REASON_TEMPLATES if t.template_id not in PM_1202_ADDED]
    assert [r for r in original if r[0] not in PM_1202_CHANGED] == [t for t in ours if t[0] not in PM_1202_CHANGED]
    assert [(r[0], r[1], r[2], r[7]) for r in original] == [(t[0], t[1], t[2], t[7]) for t in ours]
    assert PM_1202_CHANGED <= {r[0] for r in original} and not PM_1202_ADDED & {r[0] for r in original}


@needs_v6
def test_표현_상수가_원본과_같음(expressions_csv):
    """표현 6칸이 같다 (evidence_policy 는 모든 줄이 같은 값이라 상수 하나와 비교)"""
    rows = expressions_csv[1]
    assert [(r["tag_id"], *(r[c] for c in EXPRESSION_COLUMNS)) for r in rows] == [
        (e.tag_id, *(getattr(e, c) for c in EXPRESSION_COLUMNS)) for e in TAG_EXPRESSIONS]
    assert {r["evidence_policy"] for r in rows} == {EVIDENCE_POLICY}


@needs_v6
def test_표현_원본의_앞_칸은_L8_태그_사전과_같음(expressions_csv):
    """앞 칸(tag_id · button_id · button_label · canonical_tag · display_hashtag)이 태그 사전 · 버튼 상수와 같다"""
    rows = expressions_csv[1]
    assert [(r["tag_id"], r["button_id"], r["canonical_tag"], r["display_hashtag"]) for r in rows] == [
        (t.id, t.button_id, t.canonical, t.hashtag) for t in STANDARD_TAGS]
    # L8.1 허락분(12/04): 글자는 pm_label 로 (SB02 표시명 변경 예외)
    assert all(pm_label(r["button_id"], r["button_label"]) == BUTTONS_BY_ID[r["button_id"]].label for r in rows)


# ---------- 2) 상수끼리 (원본 없이도) ----------


def test_표현_200개는_태그_사전과_같은_순서():
    assert [e.tag_id for e in TAG_EXPRESSIONS] == [t.id for t in STANDARD_TAGS]
    assert len(TAG_EXPRESSIONS) == 200


def test_종류별로_필요한_표현이_비어_있지_않음():
    """장르는 genre_object · 스토리 · 소재는 reason_modifier 가 있어야 문장을 만들 수 있다"""
    kinds = {"G": "genre", "S": "story", "M": "material"}
    for e in TAG_EXPRESSIONS:
        assert e.reason_type == kinds[e.tag_id[0]], e.tag_id
        if e.reason_type == "genre":
            assert e.genre_object and not e.reason_modifier, e.tag_id
        else:
            assert e.reason_modifier and not e.genre_object, e.tag_id
        assert e.display_dedup_group, e.tag_id


def test_표현에_빈칸_기호나_HTML_모양_글자가_없음():
    """표현이 틀에 들어가도 { } 나 < > 가 생기지 않는다"""
    for e in TAG_EXPRESSIONS:
        for text in (e.reason_modifier, e.genre_object):
            assert not re.search(r"[{}<>]", text), e.tag_id


def test_문장_틀의_빈칸은_required_slots_와_같음():
    assert len(REASON_TEMPLATES) == 19  # L9.4: 원본 18 + R12
    for t in REASON_TEMPLATES:
        used = set(SLOT.findall(t.reason_short)) | set(SLOT.findall(t.reason_detail))
        assert used == set(t.required_slots), t.template_id
        assert (t.ui_action == "hide") == (t.template_id == "R10")
