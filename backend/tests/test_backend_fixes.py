"""백엔드 보완(L0) 테스트 — docs/백엔드보완_작업지시.md
- B1 검색 문장 검증: 앞뒤 공백을 빼고 비면 422, 500자를 넘으면 422
- B2 추천 이유: 공백만 있는 이유도 기본 문장 (3단계에서 추가)
- B3 ISBN 형식: 13자리 숫자가 아니면 DB를 찾지 않고 404 (4단계에서 추가)

기존 테스트(test_api.py 등)는 고치지 않고, 새 규칙의 테스트만 이 파일에 모은다.
"""
import pytest

from app.schemas import QUERY_MAX_LENGTH

B1 = "9790000000001"


# ---------- B1. 검색 문장 검증 ----------

@pytest.mark.parametrize(
    "blank",
    ["   ", "\t\n", "　"],  # 스페이스만 / 탭·줄바꿈만 / 전각 공백(한글 입력기에서 자주 들어감)
    ids=["스페이스", "탭줄바꿈", "전각공백"],
)
def test_B1_공백만_있는_문장은_422(client, blank):
    r = client.post("/api/recommend", json={"query": blank})
    assert r.status_code == 422


def test_B1_앞뒤_공백은_빼고_같은_응답(client):
    # "  모험  " 은 "모험" 으로 처리 → 결과·점수·이유 문장까지 완전히 같아야 한다
    padded = client.post("/api/recommend", json={"query": "  모험  "})
    plain = client.post("/api/recommend", json={"query": "모험"})
    assert padded.status_code == 200
    assert padded.json() == plain.json()
    assert len(plain.json()["books"]) > 0  # 빈 결과끼리 같은 것이 아님을 확인


def test_B1_500자는_200(client):
    r = client.post("/api/recommend", json={"query": "가" * QUERY_MAX_LENGTH})
    assert r.status_code == 200


def test_B1_앞뒤_공백을_빼고_500자면_200(client):
    # 길이는 공백을 뺀 뒤에 잰다 (보낸 글자는 504자)
    r = client.post("/api/recommend", json={"query": "  " + "가" * QUERY_MAX_LENGTH + "  "})
    assert r.status_code == 200


def test_B1_501자는_422(client):
    r = client.post("/api/recommend", json={"query": "가" * (QUERY_MAX_LENGTH + 1)})
    assert r.status_code == 422


def test_B1_최대_길이는_프론트와_같은_500자():
    # 프론트 입력칸 maxLength=500 과 어긋나지 않게 숫자 자체도 확인
    assert QUERY_MAX_LENGTH == 500
