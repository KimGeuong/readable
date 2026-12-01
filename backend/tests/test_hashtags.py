"""추천 결과 카드 해시태그 (L9 3단계, 결정기록 L9 ① ②)

- 고르기 규칙(pick_hashtags): 최대 3개 · confirmed 먼저 · 장르 → 스토리 → 소재 → 사전 순서 · 글자는 태그 사전에서
- 스위치 HASHTAG_FILL_WITH_SIMILAR: True(안 A, similar 로 채움) / False(안 B, confirmed 만) — 두 경우 모두 확인
- API: mock · ml_mock 둘 다 hashtags 칸, [샘플] 책 · 태그 없는 책은 빈 목록, 기존 칸 그대로, 로그에 남지 않음
"""
import logging

import pytest

from app import hashtags as hashtags_module
from app.hashtags import MAX_HASHTAGS, get_hashtags, pick_hashtags
from app.models import BookTag
from app.standard_tags import STANDARD_TAGS
from tests.conftest import _client_with, _make_session_factory
from tests.test_realdata_recommend import FANTASY_SF, Books

C, S = "confirmed", "similar"
# 태그 예 (사전 글자): G004 #본격 추리 · G010 #SF · S001 #성장 · S003 #치유 · M001 #사랑 · M002 #소꿉친구
OLD_KEYS = {"isbn13", "title", "score", "reason", "holdings"}


@pytest.fixture
def similar_off(monkeypatch):
    """안 B: confirmed 만 (테스트 동안만 상수를 False 로)"""
    monkeypatch.setattr(hashtags_module, "HASHTAG_FILL_WITH_SIMILAR", False)


# ---------- 고르기 규칙 ----------


def test_기본값은_안_A():
    assert hashtags_module.HASHTAG_FILL_WITH_SIMILAR is True and MAX_HASHTAGS == 3


def test_confirmed가_먼저_similar는_뒤():
    """similar 가 장르라도 confirmed(소재)보다 뒤"""
    assert pick_hashtags([("G010", S), ("M001", C)]) == ["#사랑", "#SF"]


def test_3개가_넘으면_자름():
    tags = [("G004", C), ("S001", C), ("M001", C), ("G010", S), ("S003", S)]
    assert pick_hashtags(tags) == ["#본격 추리", "#성장", "#사랑"]


def test_confirmed가_4개_이상이면_confirmed_안에서_3개():
    tags = [("M002", C), ("M001", C), ("S001", C), ("G010", C), ("G004", S)]
    assert pick_hashtags(tags) == ["#SF", "#성장", "#사랑"]  # 장르 → 스토리 → 소재, similar 는 자리 없음


def test_모자라면_similar로_채움():
    assert pick_hashtags([("S001", C), ("M002", S), ("G010", S), ("S003", S)]) == ["#성장", "#SF", "#치유"]


def test_같은_상태_안에서는_장르_스토리_소재_그다음_사전_순서():
    tags = [("M002", S), ("M001", S), ("S003", S), ("G010", S), ("G004", S)]
    assert pick_hashtags(tags) == ["#본격 추리", "#SF", "#치유"]


def test_들어온_순서와_상관없이_같은_결과():
    tags = [("G004", S), ("M001", C), ("S003", S), ("G010", C), ("S001", S)]
    assert pick_hashtags(tags) == pick_hashtags(list(reversed(tags))) == ["#SF", "#사랑", "#본격 추리"]


def test_태그_없는_책은_빈_목록():
    assert pick_hashtags([]) == []


def test_사전에_없는_태그는_보이지_않음():
    assert pick_hashtags([("Z999", C), ("S001", S)]) == ["#성장"]


def test_글자는_태그_사전에서_꺼낸_고정_글자():
    """모든 태그가 "#" + 사전 이름 (DB 글자를 쓰지 않음)"""
    for tag in STANDARD_TAGS:
        assert pick_hashtags([(tag.id, C)]) == ["#" + tag.canonical]


# ---------- 스위치: 안 B (confirmed 만) ----------


def test_안_B는_confirmed만(similar_off):
    assert pick_hashtags([("S001", C), ("M002", S), ("G010", S)]) == ["#성장"]


def test_안_B에서_confirmed가_없는_책은_빈_목록(similar_off):
    assert pick_hashtags([("G010", S), ("S003", S)]) == []


def test_안_B에서도_3개_제한과_순서는_같음(similar_off):
    tags = [("M002", C), ("M001", C), ("S001", C), ("G010", C), ("G004", S)]
    assert pick_hashtags(tags) == ["#SF", "#성장", "#사랑"]


# ---------- DB 조회 ----------


@pytest.fixture
def db():
    factory = _make_session_factory(with_sample=True)
    with factory() as session:
        yield session


def _add_tags(db, isbn13: str, tags: list[tuple[str, str]]) -> None:
    db.add_all(BookTag(isbn13=isbn13, tag_id=t, tag_status=s, dataset_version="book-tags-sha256-fake")
               for t, s in tags)
    db.commit()


def test_get_hashtags_여러_책을_한_번에(db):
    b = Books(db)
    tagged, untagged = b.add([FANTASY_SF]), b.add([FANTASY_SF])
    _add_tags(db, tagged, [("S001", S), ("G010", C), ("M001", S), ("S003", S)])
    assert get_hashtags(db, [tagged, untagged, "9790000000001"]) == {
        tagged: ["#SF", "#성장", "#치유"], untagged: [], "9790000000001": [],
    }
    assert get_hashtags(db, []) == {}


# ---------- API ----------


def _post(factory, monkeypatch, recommender: str, body: dict) -> dict:
    monkeypatch.setenv("RECOMMENDER", recommender)
    gen = _client_with(factory)
    client = next(gen)
    try:
        r = client.post("/api/recommend", json=body)
    finally:
        next(gen, None)
    assert r.status_code == 200
    return r.json()


@pytest.fixture
def tagged_factory():
    """[샘플] 책 + 장르 판타지·SF 실데이터 LOW 책 2권 (하나는 태그 4개, 하나는 태그 없음)"""
    factory = _make_session_factory(with_sample=True)
    with factory() as s:
        b = Books(s)
        tagged, untagged = b.add([FANTASY_SF], 0.9), b.add([FANTASY_SF], 0.1)
        _add_tags(s, tagged, [("M001", S), ("S001", C), ("G010", S), ("S003", S)])
    return factory, tagged, untagged


def test_API_기본_mock은_샘플_책이라_빈_목록_기존_칸_그대로(tagged_factory, monkeypatch):
    factory, _, _ = tagged_factory
    books = _post(factory, monkeypatch, "mock", {"query": "모험"})["books"]
    assert books
    for b in books:
        assert set(b) - {"hashtags", "cover_url", "reason_detail"} == OLD_KEYS  # 기존 칸 그대로 + 새 칸 (L9.1: cover_url · L9.3: reason_detail 도 추가)
        assert list(b).index("hashtags") == len(OLD_KEYS)  # hashtags 는 기존 칸 바로 뒤 (기존 칸 순서 그대로)
        assert b["hashtags"] == []


def test_API_ml_mock_실데이터_책에_해시태그(tagged_factory, monkeypatch):
    factory, tagged, untagged = tagged_factory
    books = _post(factory, monkeypatch, "ml_mock", {"preferences": {"genres": [FANTASY_SF]}})["books"]
    by_isbn = {b["isbn13"]: b["hashtags"] for b in books}
    assert by_isbn[tagged] == ["#성장", "#SF", "#치유"]  # confirmed 먼저 → similar 장르 · 스토리 순, 3개
    assert by_isbn[untagged] == []


def test_API_ml_mock_안_B(tagged_factory, monkeypatch, similar_off):
    factory, tagged, untagged = tagged_factory
    books = _post(factory, monkeypatch, "ml_mock", {"preferences": {"genres": [FANTASY_SF]}})["books"]
    by_isbn = {b["isbn13"]: b["hashtags"] for b in books}
    assert by_isbn[tagged] == ["#성장"] and by_isbn[untagged] == []


def test_API_로그에_검색_문장과_해시태그가_없음(tagged_factory, monkeypatch, caplog):
    factory, tagged, _ = tagged_factory
    with caplog.at_level(logging.DEBUG):
        books = _post(factory, monkeypatch, "ml_mock",
                      {"query": "아주비밀스러운우주문장", "preferences": {"genres": [FANTASY_SF]}})["books"]
    assert any(b["hashtags"] for b in books)  # 응답에는 해시태그가 있음
    for value in ["아주비밀스러운우주문장", "#성장", "#SF", "#치유", "S001", "G010", tagged]:
        assert value not in caplog.text
