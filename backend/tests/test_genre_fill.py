"""L5 4단계: 세부 장르 순위로 채우기(genre_fill.py) · GENRE_FILL 설정 테스트

실데이터처럼 **장르가 1개인 책이 대부분**인 후보를 쓴다. (함수만 시험 — 추천 흐름에는 아직 연결하지 않음)
"""
import random
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.config import get_genre_fill
from app.genre_fill import fill_by_genre, short_genres, split_quota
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
    # L5 보완(허락분): 뽑는 책은 그대로 로맨스 3 · 판타지 1 · 스릴러 1, 순서만 점수 순 (스릴러 0.95가 맨 앞)
    assert fill([R, F, T], "split") == [THRILLER[0], ROMANCE[0], FANTASY[0], ROMANCE[1], ROMANCE[2]]


def test_3개_선택_모두_가진_책_0권_sequential은_로맨스_5권():
    assert fill([R, F, T], "sequential") == ROMANCE[:5]


@BOTH_MODES
def test_2개를_모두_가진_책은_점수가_낮아도_뽑히고_자리는_점수_순(mode):
    # L5 보완(허락분): 옛 이름 test_2개를_모두_가진_책은_점수가_낮아도_맨_앞
    # 가장 먼저 뽑히는 것은 그대로, 보여 주는 자리는 점수 순 → 0.10 이라 맨 뒤
    both = (isbn(500), 0.10, [F, R])
    result = fill([R, F], mode, extra=[both])
    assert isbn(500) in result
    assert result[-1] == isbn(500)
    assert len(result) == 5


@BOTH_MODES
def test_3개_골랐을_때_2개만_가진_책은_맨_앞이_아니고_높은_순위_무리에_한_번(mode):
    two_of_three = (isbn(501), 0.30, [T, R])  # 3순위 · 1순위 → 1순위(로맨스) 무리에 한 번만
    result = fill([R, F, T], mode, top_k=50, extra=[two_of_three])
    assert result.count(isbn(501)) == 1
    romance_part = [i for i in result if i in ROMANCE or i == isbn(501)]
    assert romance_part == [*ROMANCE, isbn(501)]  # 로맨스 무리 안에서 점수 순 (0.30 이 마지막)
    # L5 보완(허락분): 옛 줄 "501 이 판타지 1번보다 앞"(무리 순서) → 점수 순이라 0.30 은 맨 뒤
    assert result[-1] == isbn(501)


def test_여러_장르_책은_가장_높은_순위_무리의_몫으로_뽑힘():
    # 스릴러 1순위 · 판타지 2순위 · 로맨스 3순위. 502 는 로맨스 · 스릴러 → 1순위(스릴러) 무리
    # 몫 3 · 1 · 1: 스릴러 무리 [0.95, 0.50, 502(0.40)] 3권 모두 → 502 가 뽑힘
    # (만약 로맨스 무리로 갔다면 로맨스 0.90 에 밀려 빠지고, 빈자리는 판타지 2번이 채웠을 것)
    result = fill([T, F, R], "split", extra=[(isbn(502), 0.40, [R, T])])
    assert result == [THRILLER[0], ROMANCE[0], FANTASY[0], THRILLER[1], isbn(502)]


def test_2순위_책이_0권이면_빈자리는_1순위_다음_책으로():
    assert fill([R, S], "split") == ROMANCE[:5]  # 3 · 2 에서 SF 2자리 → 로맨스 4 · 5번째
    # 3 · 1 · 1 에서 SF 1자리 → 로맨스 4번째. 순서는 점수 순 (L5 보완 허락분)
    assert fill([R, S, T], "split") == [THRILLER[0], *ROMANCE[:4]]


def test_top_k_10이면_6_2_2_빈자리는_1순위부터_차례로():
    # 로맨스 · 판타지 · 스릴러 10권: 몫 6 · 2 · 2 / 모두 책이 넉넉 → 그대로 뽑고 점수 순 (L5 보완 허락분)
    assert fill([R, F, T], "split", top_k=10) == [
        THRILLER[0], ROMANCE[0], FANTASY[0], *ROMANCE[1:], FANTASY[1], THRILLER[1],
    ]
    # 스릴러가 1순위 · 판타지 2순위 · 로맨스 3순위: 몫 6 · 2 · 2 → 스릴러 2권뿐 → 빈 4자리는 판타지(남은 1권) → 로맨스
    # 뽑힌 책: 스릴러 2 · 판타지 3 · 로맨스 5 → 점수 순
    assert fill([T, F, R], "split", top_k=10) == [
        THRILLER[0], ROMANCE[0], FANTASY[0], *ROMANCE[1:5], FANTASY[1], FANTASY[2], THRILLER[1],
    ]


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
    # 모두 가진 책 1권 → 남은 4자리를 3 : 2 비율 → 2순위 1.6 을 버림 → 3 · 1
    # L5 보완(허락분): 순서는 점수 순 → 모두 가진 책(0.10)이 맨 뒤
    result = fill([R, F], "split", extra=[(isbn(500), 0.10, [R, F])])
    assert result == [ROMANCE[0], FANTASY[0], ROMANCE[1], ROMANCE[2], isbn(500)]


def test_sequential_은_1순위를_다_쓰고_2순위():
    # 판타지 3권을 다 쓰고 스릴러 2권. L5 보완(허락분): 순서는 점수 순
    assert fill([F, T], "sequential") == [THRILLER[0], FANTASY[0], FANTASY[1], FANTASY[2], THRILLER[1]]


# ---------- L5 보완: 2개 선택 3 · 2 + 점수 순 (작업지시서 2단계) ----------


def test_2개_선택은_3_2():
    # 로맨스 3 (0.90 · 0.85 · 0.80) + 판타지 2 (0.88 · 0.60) → 점수 순
    assert fill([R, F], "split") == [ROMANCE[0], FANTASY[0], ROMANCE[1], ROMANCE[2], FANTASY[1]]


def test_2순위_책이_1권뿐이면_1순위로_보충해_4_1():
    # 성장·가족 책은 1권(0.99)뿐 → 몫 3 · 2 중 빈 1자리는 로맨스 4번째
    assert fill([R, G], "split") == [isbn(400), *ROMANCE[:4]]


def test_3순위_책이라도_점수가_높으면_1순위_책보다_앞():
    result = fill([R, F, T], "split")
    assert result[0] == THRILLER[0]  # 3순위 스릴러 0.95
    assert result.index(THRILLER[0]) < result.index(ROMANCE[0])  # 1순위 로맨스 0.90 보다 앞


@BOTH_MODES
@pytest.mark.parametrize("selected", [[R], [R, F], [F, R], [R, F, T], [T, F, R], [R, G], [R, S, T]])
@pytest.mark.parametrize("top_k", [1, 3, 5, 10])
def test_결과는_항상_점수_높은_순_같으면_isbn_순(mode, selected, top_k):
    candidates, genres = data(extra=[(isbn(500), 0.10, [R, F]), (isbn(503), 0.85, [F])])  # 503: 로맨스 1번과 같은 점수
    result = fill_by_genre(candidates, genres, selected, top_k, mode)
    assert result == sorted(result, key=lambda c: (-c[1], c[0]))


def test_같은_점수면_isbn_작은_책이_앞_무리가_달라도():
    # 로맨스 2번(0.85, 1순위)과 503(0.85, 2순위 판타지) → isbn 이 작은 로맨스 2번이 앞
    result = fill([F, R], "split", extra=[(isbn(503), 0.85, [F])])
    assert result.index(ROMANCE[1]) + 1 == result.index(isbn(503))


# ---------- split 몫 (top_k 가 5가 아닐 때, 결정기록 L5 ⑤ · L5 보완 ①) ----------


@pytest.mark.parametrize("slots,count,expected", [
    (5, 3, [3, 1, 1]), (5, 2, [3, 2]), (5, 1, [5]),
    (10, 3, [6, 2, 2]), (50, 3, [30, 10, 10]), (7, 3, [5, 1, 1]), (8, 3, [4, 2, 2]),
    (4, 3, [2, 1, 1]), (3, 3, [1, 1, 1]), (2, 3, [2, 0, 0]), (1, 3, [1, 0, 0]), (0, 3, [0, 0, 0]),
    # 2개: 2순위 = 자리 × 2/5 버림 (L5 보완 허락분: 5 → 4·1 은 3·2, 10 → 8·2 는 6·4)
    (3, 2, [2, 1]), (2, 2, [2, 0]), (1, 2, [1, 0]), (10, 2, [6, 4]),
    (4, 2, [3, 1]), (7, 2, [5, 2]), (8, 2, [5, 3]), (50, 2, [30, 20]), (0, 2, [0, 0]),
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


def test_2개_선택_몫은_1순위가_항상_2순위보다_많음():
    # 버림을 고른 까닭 (반올림이면 4자리 2·2, 2자리 1·1 로 같아짐)
    for slots in range(1, 61):
        first, second = split_quota(slots, 2)
        assert first > second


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


def test_GENRE_FILL은_기본_mock_추천기_결과를_바꾸지_않음(monkeypatch):
    """L6 5단계 허락분: 예전 이름 test_GENRE_FILL은_아직_추천_결과를_바꾸지_않음 ("아직 연결 안 함"이 더는 사실이 아님)

    장르 채우기는 ml_mock 추천기에 연결했다. 기본 mock 추천기(ui-check 용)는 장르 채우기를 쓰지 않으므로
    split · sequential 어느 쪽이든 결과가 같다 (내용 · 기대값은 예전 그대로).
    ml_mock 에서 두 방식이 실제로 다른 결과를 내는지는 test_realdata_recommend.py 가 확인한다
    """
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


# ---------- L9.5: 모자란 장르 (ai 추천기의 보충 호출 판단) ----------


def books_of(*groups) -> tuple[list[str], dict[str, list[str]]]:
    """(장르 목록, 권수) 묶음 → isbn 목록 · 책별 장르"""
    isbns, genres, n = [], {}, 0
    for book_genres, count in groups:
        for _ in range(count):
            n += 1
            isbns.append(isbn(n))
            genres[isbn(n)] = list(book_genres)
    return isbns, genres


@pytest.mark.parametrize("groups, selected, top_k, expected", [
    ([([R], 6), ([T], 1)], [R, F, T], 5, [F]),  # 몫 3·1·1 → 판타지 0권만 모자람
    ([([R], 2), ([F], 1), ([T], 1)], [R, F, T], 5, [R]),  # 1순위 몫 3 > 2권
    ([([R], 3), ([F], 2)], [R, F], 5, []),  # 3·2 딱 맞음
    ([([R], 5)], [R, F], 5, [F]),  # 1순위가 넘쳐도 2순위 몫(2)은 모자람
    ([], [R, F, T], 5, [R, F, T]),  # 하나도 없으면 모두 (순위 순)
    ([([R], 1)], [R, F, T], 2, [R]),  # 2자리 → 몫 2·0·0: 몫 0인 판타지 · 스릴러는 모자라지 않음
])
def test_short_genres_몫보다_적은_장르를_순위_순으로(groups, selected, top_k, expected):
    isbns, genres = books_of(*groups)
    assert short_genres(isbns, genres, selected, top_k) == expected


def test_short_genres_모두_가진_책이_먼저_자리를_차지하고_남은_자리로_몫():
    """두 장르를 모두 가진 책 4권 → 남은 1자리, 몫 1·0 → 로맨스 무리 0권이라 로맨스만 모자람"""
    isbns, genres = books_of(([R, F], 4))
    assert short_genres(isbns, genres, [R, F], 5) == [R]
    isbns, genres = books_of(([R, F], 5))  # 모두 가진 책으로 다 참 → 모자란 장르 없음
    assert short_genres(isbns, genres, [R, F], 5) == []


def test_short_genres_같은_책은_한_번만_고르지_않은_장르_책은_세지_않음():
    isbns, genres = books_of(([R], 1), ([G], 9))
    assert short_genres(isbns * 5, genres, [R], 5) == [R]  # 로맨스 1권을 5번 받아도 1권


def test_short_genres_결과가_fill_by_genre와_맞음():
    """모자란 장르가 없으면 fill_by_genre 가 몫대로 채운다 (같은 무리 나누기를 쓰는지)"""
    candidates, genres = data()
    selected = [R, F, T]
    assert short_genres([i for i, _ in candidates], genres, selected, 5) == []
    picked = fill_by_genre(candidates, genres, selected, 5)
    assert Counter(next(g for g in selected if g in genres[i]) for i, _ in picked) == Counter({R: 3, F: 1, T: 1})
