# 읽어볼래 백엔드

## 처음 한 번만
```powershell
cd C:\dev\readable\backend
Copy-Item .env.example .env      # 그다음 .env 의 POSTGRES_PASSWORD 를 바꾸기

# (내 PC에서 테스트·개발할 때만) 파이썬 환경
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```
- `requirements.txt` = 서버 실행용 (Docker 이미지에 들어감)
- `requirements-dev.txt` = 서버 실행용 + 테스트 도구 (내 PC 전용)

## 방법 1: Docker로 DB + API 함께 실행 (기본)
```powershell
docker compose up -d --build                        # DB가 healthy 된 뒤 API가 켜짐
docker compose ps                                   # 둘 다 (healthy) 면 준비 완료
docker compose exec api python -m scripts.seed_sample   # 표 만들기 + [샘플] 데이터 (처음 한 번)
docker compose exec api python -m scripts.create_tables # 없는 표만 만들기 (로그인용 표 3개 + 구글 연결 표 1개 + 수요 점수 표 1개, 데이터는 그대로)
docker compose logs -f api                          # API 로그 보기 (나가기: Ctrl+C)
docker compose down                                 # 끄기 (데이터 유지)
```
- API: http://127.0.0.1:8000/docs (127.0.0.1에서만 접속 가능)
- 코드를 바꿨으면 `docker compose up -d --build`로 다시 만들기 (`--reload` 없음)
- 컨테이너 안에서 API는 `DB_HOST=db`로 DB에 접속합니다 (docker-compose.yml에서 지정)

## 방법 2: DB만 Docker, API는 내 PC에서 (코드 고치면서 바로 확인할 때)
```powershell
docker compose stop api                             # 8000번 포트를 비우기
docker compose up -d db
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- 이때는 `.env`의 `DB_HOST=127.0.0.1`로 접속합니다.

## 테스트
```powershell
.venv\Scripts\python -m pytest -q      # 메모리 SQLite 사용, Docker 꺼져 있어도 됨
```

## 설정
- 추천기 선택: `.env`의 `RECOMMENDER` (`mock` · `ml_mock`, 없으면 mock, 모르는 값이면 서버가 켜지지 않음). 서버가 켜질 때 한 번 읽으므로 바꾸면 `docker compose up -d --force-recreate api`.
  - `ml_mock` (L4): 취향(가짜 취향 모델) × `TASTE_WEIGHT` + 수요(`demand_scores` 표) × `DEMAND_WEIGHT`. **수요 점수가 없는 책은 추천하지 않으므로** 기본 샘플 DB만 있으면 결과가 비어 있습니다 (5단계 문학 샘플 스크립트로 채움)
  - `TASTE_WEIGHT`·`DEMAND_WEIGHT` (선택, 기본 0.8 / 0.2): 각각 0~1, 합 = 1. 어기면 `RECOMMENDER`와 상관없이 서버가 켜지지 않음 (`docker compose logs api`에 이유)
  - `GENRE_FILL` (L5, 선택, 기본 `split`): 세부 장르 순위로 채우는 방식 `split`(3개 3·1·1 · 2개 3·2 · 1개 전부, PM 확정 11/26) · `sequential`. 다 고른 책은 최종 점수 높은 순 · 같으면 isbn 순. 그 밖의 값이면 서버가 켜지지 않음. **지금은 검사만 하고 추천에는 아직 안 씀** (`app/genre_fill.py`, books에 장르 칸이 오면 연결)
  - L5: 취향 모델 응답이 노션 7번 약속과 다르면 `/api/recommend`가 503 (`ml_mock`에서만 생김)
  - 규칙: [docs/AI연동규약.md](../docs/AI연동규약.md) 10장
- 추가 질문 판단기 선택 (L3): `.env`의 `CLARIFIER` (지금은 `mock`만, 없거나 비면 mock, 모르는 값이면 서버가 켜지지 않음). `.env`에 넣지 않아도 됩니다.
  - `POST /api/preferences/clarify`: 로그인·쿠키 없음, 출처 검사 대상 아님 (`/api/recommend`와 같은 취급)
  - `/api/recommend`의 선택 칸 `answers`·`preferences`: 안 보내면 전과 완전히 같음. 규칙은 [docs/API명세.md](../docs/API명세.md)
  - 검색 문장·답·설문은 DB·로그 어디에도 저장하지 않습니다
- CORS 허용 주소: `.env`의 `CORS_ALLOW_ORIGINS` (쉼표로 여러 개, `*` 금지, 없으면 `http://localhost:5173`). 허용 메서드는 GET·POST만.
- 요청 출처 검사 (로그인 L1): `/api/auth/`·`/api/bookshelf`의 POST·DELETE는 `Origin`이 `CORS_ALLOW_ORIGINS` 목록에 있거나 없을 때만 통과, 아니면 403
  - Swagger(`http://127.0.0.1:8000/docs`)에서 로그인·책장 POST를 누르면 **403이 정상**입니다. 이 API들은 화면과 pytest로 확인하세요.
  - `npm run preview`(http://localhost:4173)에서 로그인까지 시험하려면 `.env`의 `CORS_ALLOW_ORIGINS`에 `,http://localhost:4173`을 더하고 api를 다시 시작하세요.
- 쿠키 Secure: `.env`의 `COOKIE_SECURE` (`true`/`false`, 없으면 `false`). 내 PC(http)는 `false`, 배포(https)는 `true`. 다른 값이면 서버가 켜지지 않습니다.
- 구글 로그인(선택): `.env`의 `GOOGLE_CLIENT_ID`·`GOOGLE_CLIENT_SECRET`·`GOOGLE_REDIRECT_URI`
  - 셋 다 비우면 구글 로그인만 꺼집니다 (버튼이 안 보이고 아이디 로그인은 그대로).
  - 일부만 넣거나, 돌아올 주소가 `https://…`·`http://localhost…`가 아니면 서버가 켜지지 않습니다.
  - client secret은 `.env`에만 직접 넣습니다 (`.env.example`·채팅·캡처 금지).

## 코드나 .env를 바꾼 뒤 다시 반영하기 (DB 데이터는 유지)
```powershell
docker compose up -d --build              # 백엔드 코드를 바꿨을 때: 이미지 다시 만들고 api 재시작
docker compose up -d --force-recreate api # .env 만 바꿨을 때: api 컨테이너만 새로 만들기
docker compose ps                         # 둘 다 (healthy) 인지 확인
```
⚠️ `docker compose down -v`는 DB 데이터까지 지우므로 이 용도로 쓰지 마세요.

## DB 안 직접 보기
```powershell
docker exec -it readable-db psql -U readable -d readable
# psql 안에서: \dt (표 목록), SELECT * FROM books; , \q (나가기)
```

### 새 표가 추가됐을 때 (예: 로그인용 users · sessions · bookshelf)
`create_tables`는 **DB에 없는 표만** 만들고, 기존 표와 데이터는 건드리지 않습니다. 여러 번 실행해도 안전합니다.
```powershell
docker compose exec api python -m scripts.create_tables
# 출력 예) 새로 만든 표: bookshelf, sessions, users
#         원래 있던 표 (그대로 둠): books, holdings, libraries, popularity_snapshots
```

### ML팀 수요 예측 CSV 불러오기 (L4)
표 `demand_scores`가 없으면 먼저 `create_tables`를 실행하세요 (출력: "새로 만든 표: demand_scores"). 파일은 컨테이너 안에서 보이는 곳(예: `backend/` 폴더 안)에 둡니다.
```powershell
docker compose exec api python -m scripts.load_demand_csv demand.csv --dry-run  # 검사만 (쓰지 않음)
docker compose exec api python -m scripts.load_demand_csv demand.csv            # 표 전체를 새 파일로 교체
```
- 한 줄이라도 오류면 아무것도 쓰지 않고 줄 번호·이유만 보여 줍니다 (값은 보여 주지 않음)
- 우리 DB에 없는 책은 건너뛰고 개수만 알려 줍니다. 쓸 줄이 0개면 아무것도 쓰지 않고 멈춥니다
- CSV 규칙: [docs/DB구조.md](../docs/DB구조.md) 9장, [docs/AI연동규약.md](../docs/AI연동규약.md) 10-1

### [샘플] 문학 샘플 넣기 / 지우기 (L4, `ml_mock` 시연용)
```powershell
docker compose exec api python -m scripts.seed_literature_sample           # 넣기: 문학책 15권(9790000000201~215) + 가짜 수요 20줄
docker compose exec api python -m scripts.seed_literature_sample --remove  # 지우기: 넣은 것만 (sample-fake-0.1 수요 · 201~215 소장 · 책)
```
- **시연 전에 넣고, ui-check 전에는 `--remove`** — 들어 있으면 기본 추천기(mock) 결과도 바뀝니다
- 여러 번 넣어도 안전 (이미 있는 줄은 건너뜀). `seed_sample`을 먼저 해야 함 ([샘플] 도서관이 필요)
- 누군가의 내 책장에 담긴 책은 지우지 않고 소장만 지운 뒤 개수만 알려 줍니다
- ML팀 수요 CSV를 불러오면(전체 교체) 가짜 수요 줄도 함께 사라집니다

### 표 구조가 바뀌었을 때 (예: 인덱스 추가)
`create_all`은 이미 있는 표를 고치지 않습니다. 둘 중 하나를 실행하세요.
```powershell
# 방법 A: 데이터는 두고 인덱스만 추가 (holdings.isbn13 인덱스)
docker exec readable-db psql -U readable -d readable -c "CREATE INDEX IF NOT EXISTS ix_holdings_isbn13 ON holdings (isbn13);"

# 방법 B: DB를 통째로 지우고 새로 만들기 (⚠️ 데이터 모두 삭제, 샘플 데이터만 있을 때만)
docker compose down -v
docker compose up -d --build
docker compose exec api python -m scripts.seed_sample
```

## 배포
Azure VM(Ubuntu) 배포 순서는 [docs/VM배포메모.md](../docs/VM배포메모.md)를 참고하세요.

## 폴더 구조
```
backend/
  app/
    main.py        앱 시작점, 라우터를 모음, 서버 시작 때 추천기 준비(lifespan)
    schemas.py     요청/응답 데이터 모양 (Pydantic)
    config.py      .env 에서 설정 읽기
    db.py          DB 연결 준비
    models.py      DB 표 정의 (SQLAlchemy). 책·도서관 4개 + 로그인용 3개(users, sessions, bookshelf) + 구글 연결 1개 + 수요 점수 1개(demand_scores, L4)
    clock.py       시간 도우미 (지금 UTC 시각, DB에서 꺼낸 시각을 UTC로 맞추기)
    security.py    비밀번호 해시(Argon2id), 세션 값 만들기·해시(SHA-256)
    auth_crud.py   로그인용 DB 함수 (사용자, 세션, 실패 횟수·잠금, 내 책장)
    origin_check.py 요청 출처 검사 (로그인·책장 API의 POST·DELETE)
    log_filter.py  접속 로그에서 구글 로그인 주소의 ? 뒤(code·state) 가리기
    google_oauth.py 구글 로그인 계산 (state·PKCE·nonce, 구글 주소, 임시 쿠키, 토큰 교환, id_token 검사, 닉네임 정리)
    crud.py        DB 조회 함수 (책, 소장, 도서관)
    recommender.py 추천 모듈 (isbn13 + score 반환, 나중에 AI로 교체)
    preferences.py 취향 항목 목록 3묶음(세부 장르 14 · 분위기 · 주제, L5) + 추가 질문 2개 정의 (서버에는 여기 한 곳만, L3)
    clarifier.py   추가 질문 판단 모듈 (Mock 단어 규칙, 나중에 AI로 교체, L3)
    taste_model.py 취향 모델 약속(PM 노션 7번 이름, L5) + 요청 만들기 + 가짜 취향 모델 + 응답 검사(틀리면 전체 거절) (L4 → L5)
    genre_fill.py  세부 장르 순위로 N권 채우기 split · sequential (L5, 아직 연결 안 함)
    ml_mock_recommender.py 추천기 ml_mock: 취향 후보 → 검사 → 한 번 더 거르기 → 수요 합치기 → 최종 점수 · 이유 (L4)
    mock_data.py   [샘플] 가짜 데이터 (seed 스크립트와 테스트만 사용)
    routers/       주소별 기능 (health, recommend, books, libraries, auth, bookshelf, google_auth, preferences)
  scripts/
    seed_sample.py [샘플] 데이터를 DB에 넣는 스크립트
    create_tables.py 없는 표만 만드는 스크립트 (데이터는 넣지 않음)
    load_demand_csv.py ML팀 수요 예측 CSV 검사 + demand_scores 표 전체 교체 (L4)
    seed_literature_sample.py [샘플] 문학책 15권 + 가짜 수요 넣기 / --remove (시연용, 따로 실행할 때만, L4)
  tests/
    conftest.py    테스트 준비 (메모리 SQLite + 샘플 데이터)
    test_api.py    API 테스트
    test_recommender.py 추천 모듈 테스트
    test_tables.py 로그인용 표 3개와 create_tables 테스트
    test_demand_csv.py 수요 점수 표와 CSV 불러오기 테스트 (L4)
    test_taste_model.py 취향 모델 약속 · 요청 만들기 · 가짜 취향 모델 · 응답 검사 테스트 (L4 → L5)
    test_genre_fill.py 장르 순위 채우기 · GENRE_FILL 설정 테스트 (L5)
    test_ml_mock_recommender.py ml_mock 추천기 · context · 가중치 설정 · mock 결과 그대로 테스트 (L4)
    test_literature_sample.py 문학 샘플 넣기 · --remove · 지운 뒤 mock 결과 원래대로 테스트 (L4)
    test_google_config.py 구글 로그인 설정(GOOGLE_… 셋 다/없음)과 oauth_accounts 표 테스트
    test_google_start.py 구글 로그인 enabled·start API 테스트 (구글에 접속하지 않음)
    test_google_callback.py 구글 로그인 callback 테스트 (토큰 교환을 가짜로 바꿔치기)
    test_log_filter.py 접속 로그 가리기 테스트
    test_auth_signup.py 회원가입 API 테스트
    test_auth_login.py 로그인·로그아웃·내 정보 테스트 (잠금 10분은 시계 바꿔치기)
    test_origin_cookie.py 요청 출처 검사와 COOKIE_SECURE 테스트
    test_bookshelf.py 내 책장 API 테스트
    test_clarify.py 추가 질문 판단 API 테스트 (시연 예, 최대 2번, 422 규칙, L3)
    test_recommend_preferences.py 추천의 answers·preferences 테스트 (전과 같음, 세부 장르 1~3개 · 순서, 로그, L3 → L5)
  Dockerfile          FastAPI 이미지 만드는 방법
  .dockerignore       이미지에서 뺄 파일 (.env, .venv, tests 등)
  docker-compose.yml  DB + API 함께 실행 설정
  requirements.txt    서버 실행용 패키지
  requirements-dev.txt 테스트 도구 포함 (내 PC 전용)
  .env.example     설정 양식 (.env 는 git에 안 올라감)
```
