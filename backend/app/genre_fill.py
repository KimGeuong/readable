"""장르 순위로 추천 N권 채우기 (L5 4단계, 작업지시서 1-4)

L6 5단계부터 ml_mock 추천기에 연결됨. L8 4단계: 장르 = 장르 버튼 ID(GB01~GB07), 책의 장르 = books.major_genre_ids_json.
함수의 규칙은 L5 · L6 그대로 (작업지시서 L8 0-3 "배분은 버튼 기준, L5 · L6 규칙 그대로").

입력: 후보 (isbn13, 최종 점수) · 책마다 장르 목록 · 고른 장르(순위 순, 1~3개) · top_k · 방식
출력: 채운 후보 (isbn13, 최종 점수) 목록

공통 규칙 (노션 + PM 답)
  1. 고른 장르를 하나도 안 가진 책은 넣지 않는다 (무관한 책으로 채우지 않음)
  2. 2개 이상 골랐으면, 고른 장르를 **모두** 가진 책을 가장 먼저 뽑는다 (보여 주는 자리는 점수 순)
  3. 같은 무리 안에서는 최종 점수 높은 순, 같으면 isbn13 순 (다시 돌려도 같은 순서)
  4. top_k 권이 안 되면 있는 만큼만 (조건을 몰래 풀지 않음)

2번 다음 남은 자리 (책이 여러 장르면 그중 **가장 높은 순위** 무리에 한 번만 넣는다)
  - sequential: 1순위 무리 → 2순위 → 3순위 순서로 채운다
  - split: 남은 자리를 순위별로 나눈다 (5권: 3·1·1, 2개 골랐으면 3·2, 1개면 전부 — PM 확정 11/26)
           어떤 순위 책이 모자라면 그 빈자리는 다른 순위의 다음 책으로 1순위부터 채운다
  나오는 순서 (L5 보완, PM 확정 11/26): 다 고른 뒤 **최종 점수 높은 순, 같으면 isbn13 순** (두 방식 모두)
    → "어떤 책을 뽑을지"(위 규칙)와 "어떤 순서로 보여 줄지"(점수 순)를 나눈 것
"""
import math
from collections.abc import Mapping, Sequence

GENRE_FILL_SPLIT = "split"
GENRE_FILL_SEQUENTIAL = "sequential"
GENRE_FILL_MODES = (GENRE_FILL_SPLIT, GENRE_FILL_SEQUENTIAL)
DEFAULT_GENRE_FILL = GENRE_FILL_SPLIT  # PM 확정 (11/26, 결정기록 L5 ⑤ · L5 보완 ③)

# split 비율: 고른 장르 수 → 순위별 비율 (5권이면 3·1·1 / 3·2 / 5)
SPLIT_RATIOS: dict[int, tuple[int, ...]] = {1: (1,), 2: (3, 2), 3: (3, 1, 1)}

Candidate = tuple[str, float]  # (isbn13, 최종 점수)


def _round_half_up(value: float) -> int:
    """반올림 (파이썬 round 는 0.5 를 짝수 쪽으로 보내서 2.5 → 2 가 됨. 여기서는 2.5 → 3)"""
    return math.floor(value + 0.5)


def split_quota(slots: int, genre_count: int) -> list[int]:
    """split 방식에서 순위별 자리 수

    1순위는 나머지 전부 (그래서 합은 항상 slots, 1순위가 가장 많다)
      - 3개: 2 · 3순위는 비율대로 반올림 (0.5 는 올림)
        예) 5자리 3·1·1 / 10자리 6·2·2 / 4자리 2·1·1 / 2자리 2·0·0
      - 2개: 2순위는 비율(2/5)대로 **버림** (김경 결정 11/26, 결정기록 L5 보완 ①)
        반올림하면 4자리 2·2 · 2자리 1·1 로 1순위와 같아져서 "1순위를 더 많이"가 깨짐
        예) 5자리 3·2 / 4자리 3·1 / 3자리 2·1 / 2자리 2·0 / 10자리 6·4
      - 1개: 전부
    """
    ratios = SPLIT_RATIOS[genre_count]
    total = sum(ratios)
    round_fn = math.floor if genre_count == 2 else _round_half_up
    rest = [round_fn(slots * r / total) for r in ratios[1:]]
    return [slots - sum(rest), *rest]


def _by_score(chosen: list[Candidate]) -> list[Candidate]:
    """보여 줄 순서: 최종 점수 높은 순, 같으면 isbn13 순 (다시 돌려도 같은 순서)"""
    return sorted(chosen, key=lambda c: (-c[1], c[0]))


def _check_selected(selected: Sequence[str]) -> None:
    if not 1 <= len(selected) <= len(SPLIT_RATIOS) or len(set(selected)) != len(selected):
        raise ValueError("고른 장르는 서로 다른 1~3개여야 합니다.")


def _split_groups(
    ordered: Sequence[Candidate], book_genres: Mapping[str, Sequence[str]], selected: Sequence[str]
) -> tuple[list[Candidate], list[list[Candidate]]]:
    """후보를 "모두 가진 책"과 순위별 무리로 나눈다 (받은 순서 그대로, L9.5 에서 함수로 뺌 — 규칙은 그대로)

    - 규칙 1: 고른 장르가 하나도 없는 책은 어디에도 넣지 않음
    - 규칙 2: 2개 이상 골랐고 고른 장르를 모두 가진 책 → 모두 가진 책
    - 나머지: 가진 장르 중 가장 높은 순위 무리에 한 번만
    """
    rank_of = {genre: i for i, genre in enumerate(selected)}  # 0 = 1순위
    all_match: list[Candidate] = []
    groups: list[list[Candidate]] = [[] for _ in selected]
    for candidate in ordered:
        ranks = {rank_of[g] for g in book_genres.get(candidate[0], ()) if g in rank_of}
        if not ranks:
            continue
        if len(selected) >= 2 and len(ranks) == len(selected):
            all_match.append(candidate)
        else:
            groups[min(ranks)].append(candidate)
    return all_match, groups


def short_genres(
    isbns: Sequence[str],
    book_genres: Mapping[str, Sequence[str]],
    selected: Sequence[str],
    top_k: int,
) -> list[str]:
    """후보가 그 장르 몫보다 적은 장르 (순위 순) — L9.5 ai 추천기의 "보충 호출" 판단

    fill_by_genre 와 같은 무리 나누기 + split 몫(모두 가진 책을 먼저 뺀 남은 자리 기준)으로 센다.
    sequential 설정이어도 같은 몫으로 판단 (결정기록 L9.5 ①). 몫이 0인 장르는 모자라지 않음
    """
    _check_selected(selected)
    unique = [(isbn13, 0.0) for isbn13 in dict.fromkeys(isbns)]  # 같은 책은 한 번만 (점수는 세는 데 안 씀)
    all_match, groups = _split_groups(unique, book_genres, selected)
    slots = top_k - len(all_match)
    if slots <= 0:
        return []
    quota = split_quota(slots, len(selected))
    return [genre for genre, q, group in zip(selected, quota, groups) if len(group) < q]


def fill_by_genre(
    candidates: Sequence[Candidate],
    book_genres: Mapping[str, Sequence[str]],
    selected: Sequence[str],
    top_k: int,
    mode: str = DEFAULT_GENRE_FILL,
) -> list[Candidate]:
    """고른 장르 순위로 top_k 권을 채운다 (위 설명의 규칙)"""
    if mode not in GENRE_FILL_MODES:
        raise ValueError("GENRE_FILL 방식은 split 또는 sequential 이어야 합니다.")
    _check_selected(selected)
    if top_k <= 0:
        return []

    # 규칙 3: 점수 높은 순, 같으면 isbn 순. 같은 책이 두 번 오면 앞(점수 높은 것)만
    ordered: list[Candidate] = []
    seen: set[str] = set()
    for isbn13, score in sorted(candidates, key=lambda c: (-c[1], c[0])):
        if isbn13 not in seen:
            seen.add(isbn13)
            ordered.append((isbn13, score))

    # 규칙 1 · 2 + 가장 높은 순위 무리에 한 번만
    all_match, groups = _split_groups(ordered, book_genres, selected)

    picked = all_match[:top_k]
    slots = top_k - len(picked)

    if mode == GENRE_FILL_SEQUENTIAL:
        rest = [c for group in groups for c in group]
        return _by_score(picked + rest[:slots])

    # split: 1) 순위별 몫만큼 → 2) 빈자리는 1순위 무리부터 다음 책으로 → 3) 점수 순으로 내보냄
    quota = split_quota(slots, len(selected))
    taken = [min(q, len(group)) for q, group in zip(quota, groups)]
    empty = slots - sum(taken)
    for i, group in enumerate(groups):
        extra = min(empty, len(group) - taken[i])
        taken[i] += extra
        empty -= extra
    return _by_score(picked + [c for group, n in zip(groups, taken) for c in group[:n]])


def pick_candidates(
    candidates: Sequence[Candidate],
    book_genres: Mapping[str, Sequence[str]],
    selected: Sequence[str],
    top_k: int,
    mode: str = DEFAULT_GENRE_FILL,
) -> list[Candidate]:
    """후보에서 top_k 권 고르기 — 장르를 골랐으면 장르 채우기, 아니면 점수 순 (최종 점수 ↓ → isbn ↑)

    L11.1: ml_mock 추천기 7) 단계를 규칙 그대로 함수로 뺐다. 첫 추천과 "같은 취향으로 다른 책 보기"가
    **같은 함수**를 써서, 다시 고를 때도 장르 배분 · 순서 규칙이 똑같다 (복사하지 않음)
    """
    if selected:
        return fill_by_genre(candidates, book_genres, selected, top_k, mode)
    return sorted(candidates, key=lambda pair: (-pair[1], pair[0]))[:top_k]
