"""[샘플] 1단계용 가짜 데이터.

※ 실제 책/도서관 정보가 아닙니다. ISBN도 일부러 979000... 으로 만든 가짜 번호입니다.
3단계에서 DB 조회로 바뀌면 이 파일은 더 이상 쓰지 않습니다.
"""

LIBRARIES = [
    {"lib_code": "SAMPLE001", "name": "[샘플] 가나도서관", "address": "샘플시 가나구 1", "homepage": "https://example.com/lib1"},
    {"lib_code": "SAMPLE002", "name": "[샘플] 다라도서관", "address": "샘플시 다라구 2", "homepage": "https://example.com/lib2"},
]

BOOKS = [
    {"isbn13": "9790000000001", "title": "[샘플] 바다로 간 고양이", "authors": "샘플 작가1",
     "publisher": "샘플출판사", "kdc": "813", "description": "바다를 찾아 떠나는 고양이의 모험 이야기 (샘플)"},
    {"isbn13": "9790000000002", "title": "[샘플] 처음 만나는 우주", "authors": "샘플 작가2",
     "publisher": "샘플출판사", "kdc": "440", "description": "청소년을 위한 쉬운 천문학 입문서 (샘플)"},
    {"isbn13": "9790000000003", "title": "[샘플] 조선의 하루", "authors": "샘플 작가3",
     "publisher": "샘플출판사", "kdc": "911", "description": "조선 사람들의 하루 생활을 따라가는 역사책 (샘플)"},
]

# 어떤 도서관이 어떤 책을 가지고 있는지 (lib_code, isbn13)
HOLDINGS = [
    ("SAMPLE001", "9790000000001"),
    ("SAMPLE002", "9790000000001"),
    ("SAMPLE001", "9790000000002"),
    ("SAMPLE002", "9790000000003"),
]
