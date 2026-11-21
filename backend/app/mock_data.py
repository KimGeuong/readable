"""[샘플] 가짜 데이터.

※ 실제 책/도서관 정보가 아닙니다.
  - ISBN은 일부러 979000... 으로 시작하는 가짜 번호
  - 도서관 코드는 SAMPLE 로 시작
  - 제목/이름에는 [샘플] 표시
3단계부터 API는 이 파일을 읽지 않고 DB를 읽는다.
이 파일은 DB 샘플 넣기 스크립트(scripts/seed_sample.py)와 테스트만 사용한다.
"""
from datetime import date

LIBRARIES = [
    {"lib_code": "SAMPLE001", "name": "[샘플] 가나도서관", "address": "샘플시 가나구 1", "homepage": "https://example.com/lib1"},
    {"lib_code": "SAMPLE002", "name": "[샘플] 다라도서관", "address": "샘플시 다라구 2", "homepage": "https://example.com/lib2"},
]

# kdc 앞자리: 4=자연과학, 8=문학, 9=역사
BOOKS = [
    {"isbn13": "9790000000001", "title": "[샘플] 바다로 간 고양이", "authors": "샘플 작가1",
     "publisher": "샘플출판사", "kdc": "813", "description": "바다를 찾아 떠나는 고양이의 모험 이야기 (샘플)"},
    {"isbn13": "9790000000002", "title": "[샘플] 처음 만나는 우주", "authors": "샘플 작가2",
     "publisher": "샘플출판사", "kdc": "440", "description": "청소년을 위한 쉬운 천문학 입문서 (샘플)"},
    {"isbn13": "9790000000003", "title": "[샘플] 조선의 하루", "authors": "샘플 작가3",
     "publisher": "샘플출판사", "kdc": "911", "description": "조선 사람들의 하루 생활을 따라가는 역사책 (샘플)"},
    {"isbn13": "9790000000004", "title": "[샘플] 모두가 읽는 소설", "authors": "샘플 작가4",
     "publisher": "샘플출판사", "kdc": "813", "description": "요즘 가장 많이 빌려 가는 인기 소설 (샘플)"},
    {"isbn13": "9790000000005", "title": "[샘플] 숲의 과학", "authors": "샘플 작가5",
     "publisher": "샘플출판사", "kdc": "480", "description": "나무와 숲이 어떻게 살아가는지 알려주는 책 (샘플)"},
]

HOLDINGS = [
    {"lib_code": "SAMPLE001", "isbn13": "9790000000001", "reg_date": date(2025, 3, 2), "shelf": "[샘플] 문학 1열"},
    {"lib_code": "SAMPLE002", "isbn13": "9790000000001", "reg_date": date(2025, 5, 10), "shelf": None},
    {"lib_code": "SAMPLE001", "isbn13": "9790000000002", "reg_date": date(2024, 11, 20), "shelf": "[샘플] 과학 2열"},
    {"lib_code": "SAMPLE002", "isbn13": "9790000000003", "reg_date": None, "shelf": None},
    {"lib_code": "SAMPLE001", "isbn13": "9790000000004", "reg_date": date(2026, 1, 5), "shelf": "[샘플] 문학 3열"},
    {"lib_code": "SAMPLE002", "isbn13": "9790000000004", "reg_date": date(2026, 1, 7), "shelf": None},
    # 9790000000005 는 소장 도서관이 없는 책 (3단계 추천에서 빠져야 함)
]

# 인기 목록: scope 를 'sample-' 로 시작해서 샘플임을 표시
# 9790000000099 는 books 표에 없는 책 (인기 목록에는 우리가 모르는 책도 올 수 있음)
POPULARITY = [
    {"scope": "sample-national", "period": "2026-10", "isbn13": "9790000000004", "rank": 1, "loan_count": 120},
    {"scope": "sample-national", "period": "2026-10", "isbn13": "9790000000099", "rank": 2, "loan_count": None},
]
