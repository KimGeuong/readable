# 읽어볼래 백엔드

## 처음 한 번만
```powershell
cd C:\dev\readable\backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env      # 그다음 .env 의 POSTGRES_PASSWORD 를 바꾸기
```

## DB 실행 (Docker)
```powershell
docker compose up -d                       # PostgreSQL 켜기 (127.0.0.1:5432)
docker compose ps                          # 상태 확인 (healthy 이면 준비 완료)
.venv\Scripts\python -m scripts.seed_sample   # 표 만들기 + [샘플] 데이터 넣기
docker compose stop                        # 끄기 (데이터 유지)
docker compose down -v                     # 완전 삭제 (데이터까지 삭제, 주의)
```
DB 안 직접 보기:
```powershell
docker exec -it readable-db psql -U readable -d readable
# psql 안에서: \dt (표 목록), SELECT * FROM books; , \q (나가기)
```

## API 서버 실행
```powershell
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API 문서: http://127.0.0.1:8000/docs
- 테스트: `.venv\Scripts\python -m pytest -q` (메모리 SQLite 사용, Docker 꺼져 있어도 됨)
- ※ API는 PostgreSQL을 읽습니다. 서버 켜기 전에 DB 실행 + seed 가 되어 있어야 합니다.

## 폴더 구조
```
backend/
  app/
    main.py        앱 시작점, 라우터를 모음
    schemas.py     요청/응답 데이터 모양 (Pydantic)
    config.py      .env 에서 설정 읽기
    db.py          DB 연결 준비
    models.py      DB 표 4개 정의 (SQLAlchemy)
    crud.py        DB 조회 함수 (책, 소장, 도서관)
    recommender.py 추천 모듈 (isbn13 + score 반환, 나중에 AI로 교체)
    mock_data.py   [샘플] 가짜 데이터 (seed 스크립트와 테스트만 사용)
    routers/       주소별 기능 (health, recommend, books, libraries)
  scripts/
    seed_sample.py [샘플] 데이터를 DB에 넣는 스크립트
  tests/
    conftest.py    테스트 준비 (메모리 SQLite + 샘플 데이터)
    test_api.py    API 테스트
  docker-compose.yml  PostgreSQL 실행 설정
  .env.example     설정 양식 (.env 는 git에 안 올라감)
```
