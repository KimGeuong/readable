"""L9.3 3단계: 추천 응답의 이유 (router 연결, 결정기록 L9.3 ①~⑦)

- 실데이터 책: reason = 카드 1문장, reason_detail = 상세 문장 (PM 문장 틀), [시험용] · "인기 목록 밖" 없음
- 같은 뜻 묶음(romance_general: 연애 S015 · 사랑 M001)은 API 응답에서도 한 번만
- similar 는 상세의 R11 비단정 문장으로만
- [샘플] 책(기본 mock): reason 지금 그대로, reason_detail = null
- 같은 요청 두 번 = 같은 문장
"""
import pytest

from tests.test_hashtags import C, S, _add_tags, _post
from tests.conftest import _make_session_factory
from tests.test_realdata_recommend import FANTASY_SF, Books

FORBIDDEN = ("[시험용]", "[샘플]", "인기 목록 밖")


@pytest.fixture
def books_factory():
    """[샘플] 책 + 판타지·SF 실데이터 책 3권 (ISBN 끝자리 1 · 2 · 3 → B · A · B)

    romance: 연애(S015) · 사랑(M001, 같은 묶음) · 질투(M006) · SF(G010) 모두 confirmed
    similar: SF(G010) confirmed + 모험(S043) similar
    plain: 태그 없음
    """
    factory = _make_session_factory(with_sample=True)
    with factory() as s:
        b = Books(s)
        romance, similar, plain = b.add([FANTASY_SF], 0.9), b.add([FANTASY_SF], 0.8), b.add([FANTASY_SF], 0.7)
        _add_tags(s, romance, [("S015", C), ("M001", C), ("M006", C), ("G010", C)])
        _add_tags(s, similar, [("G010", C), ("S043", S)])
    return factory, romance, similar, plain


def _reasons(factory, monkeypatch, prefs: dict) -> dict[str, tuple[str, str | None]]:
    books = _post(factory, monkeypatch, "ml_mock", {"preferences": prefs})["books"]
    return {b["isbn13"]: (b["reason"], b["reason_detail"]) for b in books}


def test_API_같은_뜻_묶음_연애_사랑은_한_번만(books_factory, monkeypatch):
    """연애(S015)와 사랑(M001)이 둘 다 confirmed · 둘 다 고른 버튼 → 연애만, 소재는 다음 후보 질투(M006)"""
    factory, romance, _, _ = books_factory
    short, detail = _reasons(factory, monkeypatch, {"genres": [FANTASY_SF], "moods": ["SB02"], "topics": ["MB01"]})[romance]
    # R07B (ISBN 끝자리 1 → B). L9.4: A/B 같은 문장, 카드는 스토리 쪽 · 상세에 소재
    assert short == "선택하신 판타지·SF 장르에서 연애 이야기를 담은 책을 골랐어요."
    assert detail == "선택하신 판타지·SF 장르에서 연애 이야기를 담은 책을 골랐어요. 질투를 다루는 책이기도 해요."
    assert "사랑에 관한" not in short + detail


def test_API_similar_는_상세의_R11_로만(books_factory, monkeypatch):
    factory, _, similar, _ = books_factory
    short, detail = _reasons(factory, monkeypatch, {"genres": [FANTASY_SF], "moods": ["SB05"]})[similar]
    assert short == "선택하신 판타지·SF 장르를 반영하여 추천했어요."  # R01A (끝자리 2 → A), 모험은 카드에 없음
    assert detail == short + " 선택하신 ‘판타지·모험’ 취향과 관련이 있을 것으로 보이는 작품이에요."
    assert "모험 이야기를 담은" not in detail


def test_API_태그가_없어도_고른_장르에_속하면_버튼_글자_분류(books_factory, monkeypatch):
    factory, _, _, plain = books_factory
    short, detail = _reasons(factory, monkeypatch, {"genres": [FANTASY_SF]})[plain]
    assert short == detail == "선택하신 판타지·SF 장르를 반영하여 추천했어요."  # R01B (끝자리 3)


def test_API_실데이터_이유에_시험용_샘플_인기_목록_밖이_없음(books_factory, monkeypatch):
    factory, *_ = books_factory
    reasons = _reasons(factory, monkeypatch, {"genres": [FANTASY_SF], "moods": ["SB02", "SB05"], "topics": ["MB01"]})
    assert reasons
    for short, detail in reasons.values():
        assert short and detail and not any(w in short + detail for w in FORBIDDEN)


def test_API_같은_요청이면_같은_문장(books_factory, monkeypatch):
    factory, *_ = books_factory
    prefs = {"genres": [FANTASY_SF], "moods": ["SB02", "SB05"], "topics": ["MB01"]}
    assert _reasons(factory, monkeypatch, prefs) == _reasons(factory, monkeypatch, prefs)


def test_API_추가_질문_답도_고른_버튼(books_factory, monkeypatch):
    """설문에는 장르만, 스토리(SB02)는 추가 질문 답으로 → 연애 근거가 이유에 들어감 (결정기록 L9.3 ②)"""
    factory, romance, _, _ = books_factory
    books = _post(factory, monkeypatch, "ml_mock", {
        "query": "설레는 이야기",
        "preferences": {"genres": [FANTASY_SF]},
        "answers": [{"question_id": "mood", "choices": ["SB02"], "text": None, "skipped": False}],
    })["books"]
    detail = next(b["reason_detail"] for b in books if b["isbn13"] == romance)
    assert "연애 이야기를 담은" in detail


def test_API_ml_mock_은_R12_안_씀_근거가_없으면_숨김(books_factory, monkeypatch):
    """L9.4: R12 는 진짜 AI(ai) 에서만. ml_mock 은 버튼을 골라도 근거 없는 책은 지금처럼 숨김"""
    factory, *_ = books_factory
    reasons = _reasons(factory, monkeypatch, {"moods": ["SB01"]})  # 성장·인생: 세 책 모두 이 버튼 태그 없음
    assert reasons and all(r == ("", "") for r in reasons.values())


def test_API_샘플_책은_이유_그대로_reason_detail_null(books_factory, monkeypatch):
    factory, *_ = books_factory
    books = _post(factory, monkeypatch, "mock", {"query": "모험"})["books"]
    assert books
    assert all(b["reason"] == "[샘플] '모험' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)" for b in books)
    assert all(b["reason_detail"] is None for b in books)
