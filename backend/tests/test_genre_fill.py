"""L5 4단계: 세부 장르 순위로 채우기(genre_fill.py) · GENRE_FILL 설정 테스트

실데이터처럼 **장르가 1개인 책이 대부분**인 후보를 쓴다. (함수만 시험 — 추천 흐름에는 아직 연결하지 않음)
"""
import random

import pytest
from fastapi.testclient import TestClient

from app.config import get_genre_fill
from app.genre_fill import fill_by_genre, split_quota
from app.main import app
from tests.conftest import _client_with, _make_session_factory

R, F, T, S = "로맨스", "판타지·무협", "추리·스릴러", "SF"  # SF 책은 후보에 없음
G, H = "성장·가족", "일상·힐링"


def isbn(n: int) -> str:
    return f"979000000{n:04d}"


# (isbn, 최종 점수, 장르 목록) — 대부분 장르 1개
BOOKS = [
    *[(isbn(100 + i), s, [R]) for i, s in enumerate([0.90, 0.85, 0.80, 0.75, 0.70, 0.65])],  # 로맨스 6권
    *[(isbn(200 + i), s, [F]) for i, s in enumerate([0.88, 0.60, 0.55])],  # 판타지 3권
    *[(isbn(300 + i), s, [T]) for i, s in enumerate([0.95, 0.50])],  # 스릴러 2권
    (isbn(400), 0.99, [G]),  # 고르지 않은 장르 (점수가 가장 높아도 안 들어가야 함)
    (isbn(401), 0.97, [H]),
    (isbn(402), 0.98, []),  # 장르 없음
]
NOT_IN_GENRE_TABLE = (isbn(403), 0.96)  # 책별 장르 목록에 아예 없는 책


def data(extra=()):
    books = [*BOOKS, *extra]
    candidates = [(i, s) for i, s, _ in books] + [NOT_IN_GENRE_TABLE]
    genres = {i: g for i, _, g in books}
    return candidates, genres


def fill(selected, mode, top_k=5, extra=()):
    candidates, genres = data(extra)
    return [i for i, _ in fill_by_genre(candidates, genres, selected, top_k, mode)]


ROMANCE = [isbn(100 + i) for i in range(6)]
FANTASY = [isbn(200 + i) for i in range(3)]
THRILLER = [isbn(300 + i) for i in range(2)]
BOTH_MODES = pytest.mark.parametrize("mode", ["split", "sequential"])


# ---------- 작업지시서 4단계 경우 ----------


@BOTH_MODES
def test_1개_선택은_그_장르_책만_5권(mode):
    assert fill([R], mode) == ROMANCE[:5]


def test_3개_선택_모두_가진_책_0권_split은_3_1_1():
    assert fill([R, F, T], "split") == [*ROMANCE[:3], FANTASY[0], THRILLER[0]]


def test_3개_선택_모두_가진_책_0권_sequential은_로맨스_5권():
    assert fill([R, F, T], "sequential") == ROMANCE[:5]


@BOTH_MODES
def test_2개를_모두_가진_책은_점수가_낮아도_맨_앞(mode):
    both = (isbn(500), 0.10, [F, R])
    result = fill([R, F], mode, extra=[both])
    assert result[0] == isbn(500)
    assert len(result) == 5


@BOTH_MODES
def test_3개_골랐을_때_2개만_가진_책은_맨_앞이_아니고_높은_순위_무리에_한_번(mode):
    two_of_three = (isbn(501), 0.30, [T, R])  # 3순위 · 1순위 → 1순위(로맨스) 무리에 한 번만
    result = fill([R, F, T], mode, top_k=50, extra=[two_of_three])
    assert result.count(isbn(501)) == 1
    romance_part = [i for i in result if i in ROMANCE or i == isbn(501)]
    assert romance_part == [*ROMANCE, isbn(501)]  # 로맨스 무리 안에서 점수 순 (0.30 이 마지막)
    assert result.index(isbn(501)) < result.index(FANTASY[0])


def test_2순위_책이_0권이면_빈자리는_1순위_다음_책으로():
    assert fill([R, S], "split") == ROMANCE[:5]  # 4 · 1 에서 SF 1자리 → 로맨스 5번째
    assert fill([R, S, T], "split") == [*ROMANCE[:4], THRILLER[0]]  # 3 · 1 · 1 에서 SF 1자리 → 로맨스 4번째


def test_top_k_10이면_6_2_2_빈자리는_1순위부터_차례로():
    # 로맨스 · 판타지 · 스릴러 10권: 몫 6 · 2 · 2 / 모두 책이 넉넉 → 그대로
    assert fill([R, F, T], "split", top_k=10) == [*ROMANCE, *FANTASY[:2], *THRILLER]
    # 스릴러가 1순위 · 판타지 2순위 · 로맨스 3순위: 몫 6 · 2 · 2 → 스릴러 2권뿐 → 빈 4자리는 판타지(남은 1권) → 로맨스
    assert fill([T, F, R], "split", top_k=10) == [*THRILLER, *FANTASY, *ROMANCE[:5]]


@BOTH_MODES
def test_전체가_3권뿐이면_3권만_채우지_않음(mode):
    assert fill([F], mode) == FANTASY  # 5권 요청 · 판타지 3권


@BOTH_MODES
@pytest.mark.parametrize("selected", [[R], [R, F], [R, F, T], [T, S, F], [S]])
def test_고른_장르가_없는_책은_절대_안_들어감(mode, selected):
    result = fill(selected, mode, top_k=50)
    _, genres = data()
    assert all(set(genres.get(i, [])) & set(selected) for i in result)
    for outsider in (isbn(400), isbn(401), isbn(402), isbn(403)):
        assert outsider not in result


def test_고른_장르_책이_하나도_없으면_빈_목록():
    assert fill([S], "split") == [] and fill([S], "sequential") == []


@BOTH_MODES
def test_같은_책이_두_번_와도_한_번만(mode):
    candidates, genres = data()
    doubled = candidates + [(ROMANCE[0], 0.10), (ROMANCE[1], 0.99)]
    result = [i for i, _ in fill_by_genre(doubled, genres, [R, F], 50, mode)]
    assert len(result) == len(set(result))
    assert result[0] == ROMANCE[1]  # 같은 책이면 점수가 높은 쪽(0.99)으로


@BOTH_MODES
def test_다시_돌려도_같은_순서_입력_순서와_상관없음(mode):
    candidates, genres = data()
    first = fill_by_genre(candidates, genres, [R, F, T], 5, mode)
    for seed in range(5):
        shuffled = candidates[:]
        random.Random(seed).shuffle(shuffled)
        assert fill_by_genre(shuffled, genres, [R, F, T], 5, mode) == first


def test_같은_점수면_isbn_순():
    candidates = [(isbn(903), 0.5), (isbn(901), 0.5), (isbn(902), 0.5)]
    genres = {i: [R] for i, _ in candidates}
    assert [i for i, _ in fill_by_genre(candidates, genres, [R], 5, "split")] == [isbn(901), isbn(902), isbn(903)]


def test_점수도_그대로_돌려줌():
    candidates, genres = data()
    assert fill_by_genre(candidates, genres, [T], 5, "split") == [(THRILLER[0], 0.95), (THRILLER[1], 0.50)]


# ---------- 모두 가진 책 · 남은 자리 ----------


def test_모두_가진_책이_top_k보다_많으면_top_k까지만():
    extra = [(isbn(600 + i), 0.5 - i * 0.01, [R, F]) for i in range(7)]
    assert fill([R, F], "split", extra=extra) == [isbn(600 + i) for i in range(5)]


def test_split_몫은_모두_가진_책을_넣고_남은_자리로_나눔():
    # 모두 가진 책 1권 → 남은 4자리를 4 : 1 비율 → 반올림하면 3 · 1
    result = fill([R, F], "split", extra=[(isbn(500), 0.10, [R, F])])
    assert result == [isbn(500), *ROMANCE[:3], FANTASY[0]]


def test_sequential_은_1순위를_다_쓰고_2순위():
    assert fill([F, T], "sequential") == [*FANTASY, *THRILLER]


# ---------- split 몫 (top_k 가 5가 아닐 때, 결정기록 L5 ⑤) ----------


@pytest.mark.parametrize("slots,count,expected", [
    (5, 3, [3, 1, 1]), (5, 2, [4, 1]), (5, 1, [5]),
    (10, 3, [6, 2, 2]), (50, 3, [30, 10, 10]), (7, 3, [5, 1, 1]), (8, 3, [4, 2, 2]),
    (4, 3, [2, 1, 1]), (3, 3, [1, 1, 1]), (2, 3, [2, 0, 0]), (1, 3, [1, 0, 0]), (0, 3, [0, 0, 0]),
    (3, 2, [2, 1]), (2, 2, [2, 0]), (1, 2, [1, 0]), (10, 2, [8, 2]),
    (1, 1, [1]), (50, 1, [50]),
])
def test_split_몫(slots, count, expected):
    assert split_quota(slots, count) == expected


@pytest.mark.parametrize("count", [1, 2, 3])
def test_split_몫_합은_항상_자리_수_1순위가_가장_많음(count):
    for slots in range(0, 61):
        quota = split_quota(slots, count)
        assert sum(quota) == slots and all(q >= 0 for q in quota)
        assert quota[0] == max(quota)


# ---------- 잘못된 입력 ----------


@pytest.mark.parametrize("mode", ["", "random", "Split", None])
def test_모르는_방식이면_오류(mode):
    candidates, genres = data()
    with pytest.raises(ValueError):
        fill_by_genre(candidates, genres, [R], 5, mode)


@pytest.mark.parametrize("selected", [[], [R, F, T, S], [R, R]])
def test_고른_장르는_서로_다른_1에서_3개(selected):
    candidates, genres = data()
    with pytest.raises(ValueError):
        fill_by_genre(candidates, genres, selected, 5, "split")


@pytest.mark.parametrize("top_k", [0, -1])
def test_top_k가_0이하면_빈_목록(top_k):
    candidates, genres = data()
    assert fill_by_genre(candidates, genres, [R], top_k, "split") == []


# ---------- GENRE_FILL 설정 ----------


@pytest.mark.parametrize("raw,expected", [
    (None, "split"), ("", "split"), ("   ", "split"),
    ("split", "split"), ("sequential", "sequential"), (" SEQUENTIAL ", "sequential"), ("Split", "split"),
])
def test_GENRE_FILL_통과(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv("GENRE_FILL", raising=False)
    else:
        monkeypatch.setenv("GENRE_FILL", raw)
    assert get_genre_fill() == expected


@pytest.mark.parametrize("raw", ["random", "split,sequential", "순서대로", "순차", "split sequential"])
def test_GENRE_FILL_이상한_값이면_오류_값은_메시지에_없음(monkeypatch, raw):
    monkeypatch.setenv("GENRE_FILL", raw)
    with pytest.raises(ValueError) as e:
        get_genre_fill()
    assert raw not in str(e.value)


def test_GENRE_FILL_이상한_값이면_서버_시작_실패(monkeypatch):
    monkeypatch.setenv("GENRE_FILL", "random")
    with pytest.raises(ValueError, match="GENRE_FILL"):
        with TestClient(app):
            pass


def test_GENRE_FILL은_아직_추천_결과를_바꾸지_않음(monkeypatch):
    """연결하지 않았으므로 split · sequential 어느 쪽이든 추천 결과가 같다 (결정기록 L5 ⑥)"""
    bodies = [{"query": "모험"}, {"query": "취향 선택", "preferences": {"genres": [R, F, T]}}]
    results = {}
    for mode in ("split", "sequential"):
        monkeypatch.setenv("GENRE_FILL", mode)
        gen = _client_with(_make_session_factory(with_sample=True))
        c = next(gen)
        try:
            results[mode] = [c.post("/api/recommend", json=b).json() for b in bodies]
        finally:
            next(gen, None)
    assert results["split"] == results["sequential"]
    assert results["split"][0]["books"]
