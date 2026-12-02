"""API가 약속한 형식과 3단계 추천 규칙대로 동작하는지 확인하는 테스트

샘플 데이터(app/mock_data.py) 요약:
  1번 문학(813) 소장: SAMPLE001, SAMPLE002
  2번 과학(440) 소장: SAMPLE001
  3번 역사(911) 소장: SAMPLE002
  4번 문학(813) 소장 있음, 하지만 인기 목록 1위 → 추천 제외
  5번 과학(480) 소장 없음 → 추천 제외
"""
from app.recommender import fake_score

B1, B2, B3, B4, B5 = (f"979000000000{i}" for i in range(1, 6))


def isbns_of(response):
    return [b["isbn13"] for b in response.json()["books"]]


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# ---------- 추천 ----------

def test_recommend_형식(client):
    r = client.post("/api/recommend", json={"query": "모험 이야기", "top_k": 2})
    assert r.status_code == 200
    books = r.json()["books"]
    assert len(books) == 2
    for b in books:
        assert set(b) == {"isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"}  # L9: hashtags · L9.1: cover_url · L9.3: reason_detail 추가
        for h in b["holdings"]:
            assert set(h) == {"lib_code", "homepage"}


def test_recommend_인기책과_소장없는책_제외(client):
    r = client.post("/api/recommend", json={"query": "아무거나"})
    found = isbns_of(r)
    assert B4 not in found  # 인기 목록에 있음
    assert B5 not in found  # 소장 도서관 없음
    assert set(found) == {B1, B2, B3}


def test_recommend_점수순_정렬(client):
    r = client.post("/api/recommend", json={"query": "아무거나"})
    scores = [b["score"] for b in r.json()["books"]]
    assert scores == sorted(scores, reverse=True)
    # 점수는 recommender의 가짜 점수와 같아야 한다
    assert r.json()["books"][0]["score"] == fake_score("아무거나", isbns_of(r)[0])


def test_recommend_top_k(client):
    r = client.post("/api/recommend", json={"query": "아무거나", "top_k": 1})
    assert len(isbns_of(r)) == 1


def test_recommend_장르_이름(client):
    r = client.post("/api/recommend", json={"query": "소설", "genre": "문학"})
    assert isbns_of(r) == [B1]  # 문학 중 4번은 인기 책이라 빠짐


def test_recommend_장르_별칭(client):
    # "소설"로 보내도 "8"(문학)로 보낸 것과 응답이 완전히 같아야 한다 (응답 형식 그대로)
    by_alias = client.post("/api/recommend", json={"query": "모험", "genre": "소설"})
    by_code = client.post("/api/recommend", json={"query": "모험", "genre": "8"})
    assert by_alias.status_code == 200
    assert isbns_of(by_alias) == [B1]
    assert by_alias.json() == by_code.json()
    for b in by_alias.json()["books"]:
        assert set(b) == {"isbn13", "title", "score", "reason", "holdings", "hashtags", "cover_url", "reason_detail"}  # L9: hashtags · L9.1: cover_url · L9.3: reason_detail 추가


def test_recommend_장르_숫자(client):
    r = client.post("/api/recommend", json={"query": "과학", "genre": "4"})
    assert isbns_of(r) == [B2]  # 5번은 소장 없음이라 빠짐


def test_recommend_모르는_장르면_빈_결과(client):
    r = client.post("/api/recommend", json={"query": "x", "genre": "없는장르"})
    assert r.status_code == 200
    assert r.json() == {"books": [], "search_id": None, "rounds_left": 0}  # L11.1 허락분(12/02): 끝에 칸 2개 추가만


def test_recommend_도서관_필터(client):
    r = client.post("/api/recommend", json={"query": "x", "lib_codes": ["SAMPLE002"]})
    assert set(isbns_of(r)) == {B1, B3}
    for b in r.json()["books"]:
        assert [h["lib_code"] for h in b["holdings"]] == ["SAMPLE002"]


def test_recommend_query_없으면_422(client):
    r = client.post("/api/recommend", json={})
    assert r.status_code == 422


# ---------- 책 상세 ----------

def test_book_있음(client):
    r = client.get(f"/api/books/{B1}")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "[샘플] 바다로 간 고양이"
    assert [h["lib_code"] for h in body["holdings"]] == ["SAMPLE001", "SAMPLE002"]


def test_book_소장없는_책은_빈_소장목록(client):
    r = client.get(f"/api/books/{B5}")
    assert r.status_code == 200
    assert r.json()["holdings"] == []


def test_book_없으면_404(client):
    r = client.get("/api/books/0000000000000")
    assert r.status_code == 404
    assert r.json() == {"detail": "책을 찾을 수 없습니다"}


def test_docs에_404_표시(client):
    spec = client.get("/openapi.json").json()
    assert "404" in spec["paths"]["/api/books/{isbn13}"]["get"]["responses"]


# ---------- 도서관 ----------

def test_libraries(client):
    r = client.get("/api/libraries")
    assert r.status_code == 200
    assert [lib["lib_code"] for lib in r.json()] == ["SAMPLE001", "SAMPLE002"]


def test_libraries_없으면_빈_배열(empty_client):
    r = empty_client.get("/api/libraries")
    assert r.status_code == 200
    assert r.json() == []
