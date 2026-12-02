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
- 추천기 선택: `.env`의 `RECOMMENDER` (`mock` · `ml_mock` · `ai`, 없으면 mock, 모르는 값이면 서버가 켜지지 않음). 서버가 켜질 때 한 번 읽으므로 바꾸면 `docker compose up -d --force-recreate api`.
  - `ai` (L9.2): **진짜 취향 AI** + 수요. `.env`에 `IREAD_TASTE_API_URL`(기본 주소, 끝의 `/recommend`는 서버가 붙임) · `IREAD_API_KEY`가 **둘 다** 있어야 서버가 켜짐 (오류에는 칸 이름만, 값은 안 보임)
    - 장르를 여러 개 고르면 장르마다 **동시에** 부름 (한 번 7초 · 전체 8초). 하나라도 실패(401 · 422 · 503 · 시간 초과 · 연결 실패 · 응답 검사 실패)하면 `/api/recommend`가 503 — `ml_mock`(가짜)으로 바꿔 보여 주지 않음
    - 점수: 취향은 AI 응답(장르 요청)마다, 수요는 합친 후보 안에서 각각 0~1로 맞춘 뒤 `TASTE_WEIGHT` : `DEMAND_WEIGHT` (결정기록 L9.2 ① · ⑨). 이유는 모든 책에 R09 임시 문장 (L9.3 전까지)
    - 로그에는 호출 수 · 권수 · 걸린 시간 · 오류 종류만 (`ai 추천: 취향 AI 호출 N번, …ms`, `취향 AI 호출 실패 (키 틀림(401))` 등). 검색 문장 · 키 · AI 응답 내용은 남지 않음
    - 규칙: [docs/AI팀_연동가이드.md](../docs/AI팀_연동가이드.md) 2장 · [docs/AI연동규약.md](../docs/AI연동규약.md) 11장
  - `ml_mock` (L4): 취향(가짜 취향 모델) × `TASTE_WEIGHT` + 수요 × `DEMAND_WEIGHT`. **수요 점수가 없는 책은 추천하지 않으므로** 기본 샘플 DB만 있으면 결과가 비어 있습니다 (문학 샘플 스크립트나 L6 실데이터로 채움)
    - L6: 실데이터 LOW 책은 `genre_demand_scores`(맡는 장르 점수 / 장르 0개면 평균), [샘플] 책은 `demand_scores`. HIGH 책은 제외. 세부 장르를 고르면 취향 모델을 장르마다 따로 부르고 `GENRE_FILL`로 5권 채우기
  - `mock` (기본): **[샘플] 책만** 후보 (L6). 실데이터를 넣어 둬도 결과 · ui-check가 그대로
  - `TASTE_WEIGHT`·`DEMAND_WEIGHT` (선택, 기본 0.8 / 0.2): 각각 0~1, 합 = 1. 어기면 `RECOMMENDER`와 상관없이 서버가 켜지지 않음 (`docker compose logs api`에 이유)
  - `GENRE_FILL` (L5, 선택, 기본 `split`): 세부 장르 순위로 채우는 방식 `split`(3개 3·1·1 · 2개 3·2 · 1개 전부, PM 확정 11/26) · `sequential`. 다 고른 책은 최종 점수 높은 순 · 같으면 isbn 순. 그 밖의 값이면 서버가 켜지지 않음. **L6부터 `ml_mock` 추천에 씀** (`app/genre_fill.py`, 기본 `mock` 추천기는 쓰지 않음)
  - L5: 취향 모델 응답이 노션 7번 약속과 다르면 `/api/recommend`가 503 (`ml_mock`에서만 생김)
  - 규칙: [docs/AI연동규약.md](../docs/AI연동규약.md) 10장
- 추가 질문 판단기 선택 (L3): `.env`의 `CLARIFIER` (지금은 `mock`만, 없거나 비면 mock, 모르는 값이면 서버가 켜지지 않음). `.env`에 넣지 않아도 됩니다.
  - `POST /api/preferences/clarify`: 로그인·쿠키 없음, 출처 검사 대상 아님 (`/api/recommend`와 같은 취급)
  - `/api/recommend`의 선택 칸 `answers`·`preferences`: 안 보내면 전과 완전히 같음. 규칙은 [docs/API명세.md](../docs/API명세.md)
  - 검색 문장·답·설문은 DB·로그 어디에도 저장하지 않습니다 (L11.4: 회원이 취향 모달에서 "내 취향 저장"을 누를 때만 그 취향 1세트를 `/api/saved-preferences` 로 따로 저장. 추천 요청은 그대로 저장 안 함)
- CORS 허용 주소: `.env`의 `CORS_ALLOW_ORIGINS` (쉼표로 여러 개, `*` 금지, 없으면 `http://localhost:5173`). 허용 메서드는 GET·POST만.
- 요청 출처 검사 (로그인 L1): `/api/auth/`·`/api/bookshelf`의 POST·DELETE는 `Origin`이 `CORS_ALLOW_ORIGINS` 목록에 있거나 없을 때만 통과, 아니면 403
  - Swagger(`http://127.0.0.1:8000/docs`)에서 로그인·책장 POST를 누르면 **403이 정상**입니다. 이 API들은 화면과 pytest로 확인하세요.
  - `npm run preview`(http://localhost:4173)에서 로그인까지 시험하려면 `.env`의 `CORS_ALLOW_ORIGINS`에 `,http://localhost:4173`을 더하고 api를 다시 시작하세요.
- 쿠키 Secure: `.env`의 `COOKIE_SECURE` (`true`/`false`, 없으면 `false`). 내 PC(http)는 `false`, 배포(https)는 `true`. 다른 값이면 서버가 켜지지 않습니다.
- 구글 로그인(선택): `.env`의 `GOOGLE_CLIENT_ID`·`GOOGLE_CLIENT_SECRET`·`GOOGLE_REDIRECT_URI`
  - 셋 다 비우면 구글 로그인만 꺼집니다 (버튼이 안 보이고 아이디 로그인은 그대로).
  - 일부만 넣거나, 돌아올 주소가 `https://…`·`http://localhost…`가 아니면 서버가 켜지지 않습니다.
  - client secret은 `.env`에만 직접 넣습니다 (`.env.example`·채팅·캡처 금지).
- 대출 가능 여부 (L10, 선택): `.env`의 `DATA4LIBRARY_API_KEY`(정보나루 인증키) · `DATA4LIBRARY_DAILY_LIMIT`(하루 호출 상한, 비면 400)
  - 키가 비면 대출 상태 기능만 꺼집니다 (`/api/availability`는 모두 `unknown`, 화면은 "상태 확인 불가", 추천은 그대로)
  - 키에 공백 · 한글이 있거나 상한이 1~30000 정수가 아니면 서버가 켜지지 않습니다 (오류에는 칸 이름만)
  - 새 표 2개(`book_availability` · `availability_call_counts`)는 `create_tables`로 만들어야 합니다 (아래 "새 표가 추가됐을 때")
  - `docker compose logs api` 에는 실패만 `정보나루 호출 실패 (HTTP 오류(406)), 39ms` 처럼 **오류 종류 · 시간**으로 남음 (키 · 정보나루 주소 · ISBN 없음). 성공 요약(`대출 조회: n권, 외부 호출 k번`)은 INFO 라서 지금 로그 설정에서는 보이지 않음 → 호출 수는 아래 표로 확인
  - 오늘 호출 수 보기: `docker exec -it readable-db psql -U readable -d readable -c "SELECT * FROM availability_call_counts ORDER BY day DESC LIMIT 3;"`
  - 규칙: [docs/API명세.md](../docs/API명세.md) 12장 · [docs/DB구조.md](../docs/DB구조.md) 12 · 13장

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

### L8 데이터 적재 안내 — PM 최종 데이터 11/30 (지금 기준)

데이터 파일은 저장소 밖에 있습니다 (커밋하지 않음). Docker 컨테이너 안에서는 이 폴더가 안 보이므로 **`docker compose cp`로 파일을 api 컨테이너의 `/tmp`에 복사한 뒤 컨테이너 안에서** 로더를 실행합니다 (VM 에는 `.venv`가 없어서 이 방식이 기본). 명령은 모두 `backend` 폴더에서.

| 파일 (`C:\dev\v5\`) | 행 | SHA-256 | 쓰는 곳 |
|---|---:|---|---|
| `book_db_master.csv` | 8,731 | `eebb5c8fb26010cf00886a9297c8922cd110c4eb4ff66caa1b3671afcab3610a` | 도서 로더 → `books` (추가/갱신) |
| `book_demand_integrated_rank_2026.csv` | 8,490 | `6ba46897d4cabe4a1307c3ffe61d90d1cb0aa3e73833cad75f6f0a5d7001bb9c` | 수요 로더 → `genre_demand_scores` (전체 교체) |
| `book_demand_rank_by_genre_2026.csv` | 11,654 | `fed4aaee6d8fe54e91c84c784cfb2437548c036b3bb7eaf46045abb294437422` | 쓰지 않음 (통합 파일과 점수가 같음, detail · G 계열이 섞여 있음) |
| `book_standard_tags.csv` | 19,286 | `53e2dfb688828da943e0445f731a39e03cd10942d753cce4888be3d5df203ddf` | **L9** 태그 로더 → `book_tags` (전체 교체) → 결과 카드 해시태그 |
| `tag_button_mapping.csv` | 190 | `060c7aa9…f458fea` | 적재하지 않음. 태그 사전 대조 테스트에만 |

버튼 · 태그 사전(`C:\dev\v4\`)은 적재하지 않습니다 — 코드 상수(`app/preferences.py` · `app/standard_tags.py`)로 들어 있고 `tests/test_survey_v4.py`가 원본과 대조합니다.

**순서: ① create_tables → ② 도서 → ③ 수요 → ④ 태그 (L9)** (수요 · 태그 로더는 책 표를 보므로 도서가 먼저. 거꾸로 하면 "도서 마스터를 먼저 적재해 주세요"로 멈춤. 태그는 수요 뒤에 넣어야 dry-run 의 "추천 대상 중 confirmed 있는 책" 숫자가 맞게 나옴)
```powershell
# 0) 새 코드 반영 (API 컨테이너)
docker compose up -d --build

# ① 새 칸 붙이기 (처음 한 번. 서버를 켜는 것만으로는 붙지 않음 — 결정기록 L8 ④)
docker compose exec api python -m scripts.create_tables
#   → 새로 붙인 칸: books.major_genre_ids_json (L5 상태 DB 라면 L6 칸 8개 + 이 칸, 새 표 genre_demand_scores). 두 번째부터는 "없음"

# ② 도서 마스터: 컨테이너로 복사 → 늘 --dry-run 먼저 → 실제. SHA-256 이 다르면 멈춤
docker compose cp C:\dev\v5\book_db_master.csv api:/tmp/master.csv
docker compose exec api python -m scripts.load_books_csv /tmp/master.csv --dry-run --expect-sha256 eebb5c8fb26010cf00886a9297c8922cd110c4eb4ff66caa1b3671afcab3610a
docker compose exec api python -m scripts.load_books_csv /tmp/master.csv --expect-sha256 eebb5c8fb26010cf00886a9297c8922cd110c4eb4ff66caa1b3671afcab3610a
#   기대: 8731권 (LOW 4088 · HIGH 4643), dataset_version book-master-sha256-eebb5c8fb260
#         L6 를 넣었던 DB 라면 "새로 넣을 책 0 · 바뀔 책 8731", 칸별 description 748 · publisher 17 · cover_image_url 4 ·
#         major_genre_ids_json 8731 · dataset_version 8731 (책은 지우지 않음 → 내 책장 안전, 옛 키워드 칸은 그대로)

# ③ 통합 수요: 같은 방식 (늘 --dry-run 먼저, 표 전체 교체)
docker compose cp C:\dev\v5\book_demand_integrated_rank_2026.csv api:/tmp/demand.csv
docker compose exec api python -m scripts.load_genre_demand_csv /tmp/demand.csv --dry-run --expect-sha256 6ba46897d4cabe4a1307c3ffe61d90d1cb0aa3e73833cad75f6f0a5d7001bb9c
docker compose exec api python -m scripts.load_genre_demand_csv /tmp/demand.csv --expect-sha256 6ba46897d4cabe4a1307c3ffe61d90d1cb0aa3e73833cad75f6f0a5d7001bb9c
#   기대: 점수 있는 LOW 책 3854권 → 3904줄 (GB01 16 · GB02 67 · GB03 54 · GB04 100 · GB05 1820 · GB06 462 · GB07 1385)
#         HIGH 4636줄 안 넣음 · 점수 없는 LOW 234권 줄 없음 · 장르 버튼(GB) 없는 책 0권 (0이어야 정상)

# ④ 도서별 태그 (L9): 같은 방식 (늘 --dry-run 먼저, 표 전체 교체). ①의 create_tables 가 새 표 book_tags 를 만들어 둬야 함
docker compose cp C:\dev\v5\book_standard_tags.csv api:/tmp/tags.csv
docker compose exec api python -m scripts.load_book_tags_csv /tmp/tags.csv --dry-run --expect-sha256 53e2dfb688828da943e0445f731a39e03cd10942d753cce4888be3d5df203ddf
docker compose exec api python -m scripts.load_book_tags_csv /tmp/tags.csv --expect-sha256 53e2dfb688828da943e0445f731a39e03cd10942d753cce4888be3d5df203ddf
#   기대: 넣을 줄 19286줄 — confirmed 3482 · similar 15804 · 태그가 붙은 책 8731권 (HIGH 4643 · LOW 4088)
#         추천 대상(수요 점수 있는 LOW) 3854권 중 confirmed 태그가 있는 책 1271권 · dataset_version book-tags-sha256-53e2dfb68882
```
- **VM 에서는** `docker compose cp` 앞의 파일 경로(`C:\dev\v5\…`)만 VM 에 올려 둔 파일 경로로 바꾸면 됩니다. 나머지 명령 · SHA-256 · 기대 숫자는 같습니다
- 내 PC 대안 (`.venv`가 있을 때): `.venv\Scripts\python -m scripts.create_tables`, `.venv\Scripts\python -m scripts.load_books_csv "C:\dev\v5\book_db_master.csv" --dry-run --expect-sha256 …` 처럼 `docker compose exec api python` 대신 `.venv\Scripts\python`, 파일은 원래 경로 그대로 (`.env`의 DB 정보로 `127.0.0.1:5432`에 접속)
- 수요 표 칸 `demand_percentile_within_genre`: **이름은 percentile이지만 값은 월간 대출량 예측(0 이상 실수)** (결정기록 L8 ⑤)
- 로더 공통: 한 줄이라도 오류면 아무것도 안 씀(줄 번호 · 이유만, 값은 안 보임). 옛(L6) 형식 파일 · 장르별 수요 파일을 주면 알아듣는 안내로 멈춤
- 김경 PC: 11/30 적재 완료 (도서 8,731권 갱신 · 수요 3,904줄), 12/01 태그 19,286줄 (L9)
- 태그 로더: 태그 이름 · 종류 · 버튼이 태그 사전과 다르거나 사전 밖 태그면 줄 오류. 근거 글 · 점수 칸은 읽지 않음 (결정기록 L9 ⑤)
- **VM 적재 (L9)**: 강의실에서 따로 — 새 코드 반영 뒤 ① create_tables(새 표 `book_tags`) → ④ 태그만 넣으면 됨 (도서 · 수요가 이미 들어 있으면 ② ③ 은 다시 안 해도 됨)
- 운영 VM 적재: PM 허락 받음(11/30 20:33). VM 업데이트 때 이 순서대로

**시연 (실데이터 추천, L8)** — `.env`는 직접 고칩니다
1. `backend/.env`에 `RECOMMENDER=ml_mock` → `docker compose up -d --force-recreate api` → `docker compose ps`가 (healthy)
2. 화면에서 취향 모달 → 장르 1 · 2 · 3개(로맨스 포함) · 스토리 · 소재를 골라 결과 확인 (5권, [시험용] 이유, L9: 카드마다 해시태그 2~3개, L9.1: 카드 · 상세에 실제 책 표지)
3. 끝나면 `.env`의 `RECOMMENDER`를 `mock`(또는 줄 삭제) → `docker compose up -d --force-recreate api` → `frontend`에서 `npm run ui-check` (L9.3: 233개). 실데이터는 DB에 남겨 둬도 됨 (기본 `mock` 추천기는 [샘플] 책만 봄 → 해시태그 줄 없음 · 기본 표지)
- 코드를 바꾼 뒤(L9 · L9.1 처럼)는 `--force-recreate` 대신 `docker compose up -d --build` (API 이미지를 새로 만듦)

### L6 실데이터 불러오기 · 시연 · 되돌리기 (L8 부터는 위 안내를 씀 — 아래 파일 · 명령은 옛 형식이라 지금 로더가 거절함, 기록용)

데이터 파일은 저장소 밖(`C:\dev\v3\`)에 있습니다. Docker 컨테이너 안에서는 이 폴더가 안 보이므로 **내 PC의 파이썬 환경(.venv)으로** 실행합니다 (`.env`의 DB 정보로 `127.0.0.1:5432`에 접속). 명령은 모두 `backend` 폴더에서.

```powershell
# 0) 새 코드 반영 + 새 칸 · 새 표 만들기 (처음 한 번. 이걸 안 하면 서버가 책을 읽다가 오류)
docker compose up -d --build
.venv\Scripts\python -m scripts.create_tables
#   → 새로 만든 표: genre_demand_scores / 새로 붙인 칸: books.publication_year_raw, … (8개). 두 번째부터는 "없음"

# 1) 책 8,731권 (검사만 → 불러오기). SHA-256 이 다르면 멈춤
$books = "C:\dev\v3\01_도서정보\books_catalog_db_proposal.csv"
.venv\Scripts\python -m scripts.load_books_csv $books --dry-run --expect-sha256 0b766298cc9a2c0dd11dd3c3fee459855d90344350fb83da7fb80bb8b5e6d2dc
.venv\Scripts\python -m scripts.load_books_csv $books --expect-sha256 0b766298cc9a2c0dd11dd3c3fee459855d90344350fb83da7fb80bb8b5e6d2dc
#   → 검사 통과: 8731권 (LOW 4088 · HIGH 4643) · 새로 넣을 책 8731 · 마포중앙도서관(MAPO_CENTRAL) 소장 새 연결 8731줄
#   다시 돌리면 "새로 넣을 책 0 · 바뀔 책 0 · 그대로 8731" (책은 지우지 않음 → 내 책장 안전)

# 2) 장르별 수요 3,886줄 (책을 먼저!)
$demand = "C:\dev\v3\02_수요예측\demand_scores_LOW_by_genre_STAGING_REVIEW_ONLY.csv"
.venv\Scripts\python -m scripts.load_genre_demand_csv $demand --dry-run --expect-sha256 ec777063fc6e34b7920efe38f2fca51e9f324722c6fa9646f53a230a719eb1a2
.venv\Scripts\python -m scripts.load_genre_demand_csv $demand --expect-sha256 ec777063fc6e34b7920efe38f2fca51e9f324722c6fa9646f53a230a719eb1a2
#   → 검사 1 통과: 3886줄 · 책 3855권 / genre_demand_scores 표를 새 파일로 교체했어요: 3886줄

# 3) 숫자 확인 (추천 후보 = LOW ∩ 소장 ∩ 수요 = 3855권, 수요 없는 LOW = 233권)
docker exec readable-db psql -U readable -d readable -c "SELECT count(DISTINCT b.isbn13) FROM books b JOIN holdings h ON h.isbn13 = b.isbn13 JOIN genre_demand_scores g ON g.isbn13 = b.isbn13 WHERE b.source_group = 'LOW';"
```
- 로더 규칙: 한 줄이라도 오류면 아무것도 안 씀(줄 번호 · 이유만, 값은 안 보임). 책은 추가/갱신만, 수요는 표 전체 교체. 자세히는 [docs/DB구조.md](../docs/DB구조.md) 2장 · 10장

**시연 (실데이터 추천)** — `.env`는 직접 고칩니다
1. `backend/.env`에 `RECOMMENDER=ml_mock` → `docker compose up -d --force-recreate api` → `docker compose ps`가 (healthy)
2. 화면에서 ① 문장만 ② 취향만(예: 장르 2개 + 분위기) ③ 문장 + 추가 질문 → 결과 · 상세(소장 "마포중앙도서관 (홈페이지 링크 없음)") 캡처
3. 로그에 검색 문장이 없는지: `docker compose logs api --since 10m | Select-String "<검색 문장 일부>"` → 아무것도 안 나와야 정상 (남는 것은 `ml_mock 추천: 모델 …, 호출 N번, …권, …ms` 같은 숫자뿐)

**되돌리기 → 점검**
1. `.env`의 `RECOMMENDER` 줄을 지우거나 `mock` → `docker compose up -d --force-recreate api`
2. `frontend`에서 `npm run ui-check` → 156개 통과. **실데이터는 DB에 남겨 둬도 됩니다** — 기본 `mock` 추천기는 [샘플] 책만 보기 때문 (결정기록 L6 ⑦). 문학 샘플을 넣었다면 그것만 `--remove`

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

### VM 배포 때 할 일 — 진짜 취향 AI 같이 띄우기 (L9.2, 아직 하지 않음)

> L9.2 에서는 코드 · 설정 양식만 준비했고, `docker-compose.yml` 은 바꾸지 않았습니다 (작업지시서 범위 밖). 아래는 강의실에서 VM 에 올릴 때의 순서입니다.
> AI 이미지 이름 · 컨테이너 안 포트 · AI 쪽 키 설정 이름 · 모델 저장 폴더는 **AI팀 패키지 안내를 그대로** 따릅니다 (아래 `<…>` 자리).

1. **compose 에 AI 서비스 추가** (`backend/docker-compose.yml`, 이때 새로 바꿈)
   ```yaml
     taste-ai:                       # 서비스 이름 = api 컨테이너가 부르는 주소의 호스트 이름
       image: <AI팀 이미지>            # 또는 build: <AI 패키지 폴더>
       restart: unless-stopped
       env_file: <AI용 env 파일>       # AI 쪽 키 설정 (AI팀 안내 이름). git 에 올리지 않음
       volumes:
         - taste-model:<AI 모델 저장 폴더>   # 모델을 한 번만 내려받게 (컨테이너를 다시 만들어도 남음)
       # ports: 를 적지 않는다 → VM 밖은 물론 VM 안에서도 compose 네트워크 밖에서는 못 부름
   volumes:
     taste-model:
   ```
   - **포트를 열지 않습니다.** api 컨테이너는 같은 compose 네트워크 안에서 **서비스 이름**으로 부르므로 `ports:` 가 필요 없습니다. 디버깅으로 잠깐 열어야 하면 반드시 `"127.0.0.1:<VM 포트>:<AI 포트>"` (우리 8000 과 겹치지 않게, `127.0.0.1:` 은 절대 빼지 않음)
   - `api` 의 `depends_on` 에 AI 가 "healthy" 일 때까지 기다리게 **넣지 않는 것**을 권함: 모델 준비가 늦어도 로그인 · 책장 · 상세는 바로 쓰도록. 준비 전 추천은 503
2. **`backend/.env` 에 IREAD_ 설정** (직접 입력, 채팅 · 캡처 금지)
   ```
   IREAD_TASTE_API_URL=http://taste-ai:<AI 컨테이너 안 포트>   # localhost 아님! 컨테이너 안의 localhost 는 api 자기 자신
   IREAD_API_KEY=<AI 쪽에 설정한 키와 같은 값>
   ```
   - 이때는 아직 `RECOMMENDER=mock` 그대로 (AI 가 준비된 뒤에 바꿈)
3. **AI 먼저 띄우고 첫 기동을 기다림**: `docker compose up -d taste-ai` → `docker compose logs -f taste-ai`
   - **첫 기동 때 모델을 내려받습니다.** 몇 분 걸릴 수 있고(AI팀 안내 시간 · 모델 크기 확인), VM 이 인터넷에 나갈 수 있어야 하며, 디스크 · 메모리 여유를 미리 확인 (`df -h`, `free -h`)
   - 준비 전에는 AI 가 503 → 우리 `/api/recommend` 도 503 (의도대로, 가짜로 바꾸지 않음). 두 번째 기동부터는 볼륨에 모델이 있어 빠름
   - 모델이 다 올라온 뒤 첫 요청이 느리면 한 번 7초 · 전체 8초 제한에 걸릴 수 있음 → 그때는 결정기록 L9.2 ③ 의 시간을 다시 의논
4. **추천기 바꾸기**: `.env` 의 `RECOMMENDER=ai` → `docker compose up -d --force-recreate api` → `docker compose ps` 가 (healthy)
   - 서버가 안 켜지면 `docker compose logs api` — "비어 있는 칸: IREAD_…" 처럼 **이름만** 나옴
5. **확인**: 사이트에서 장르 1 · 2 · 3개로 추천 → 5권 · 이유 R09 문장. `docker compose logs api --since 10m` 에 `취향 AI 응답: N권, …ms` 가 보이고, 검색 문장 · 키는 없어야 정상. 장르별 권수가 5권보다 적으면 결정기록 L9.2 ⑧ (GB01 은 후보가 16권뿐)
6. **되돌리기**: `.env` 의 `RECOMMENDER=mock` → `docker compose up -d --force-recreate api`. AI 컨테이너는 그대로 둬도 됨 (`docker compose stop taste-ai` 로 멈출 수 있음, 모델 볼륨은 남음 — `down -v` 금지)

### VM 배포 때 할 일 — 대출 가능 여부 켜기 (L10)

1. **새 코드 반영**: `docker compose up -d --build`
2. **새 표 만들기** (처음 한 번, 서버를 켜는 것만으로는 안 생김): `docker compose exec api python -m scripts.create_tables`
   - 출력에 `새로 만든 표: availability_call_counts, book_availability` (두 번째부터는 "없음")
3. **`backend/.env` 에 키 넣기** (VM 에서 직접 입력. 채팅 · 캡처 · git 금지)
   ```
   DATA4LIBRARY_API_KEY=<정보나루 인증키>
   DATA4LIBRARY_DAILY_LIMIT=400     # VM IP 를 정보나루에 등록하면 한도 30,000 → 그때 올려도 됨
   ```
   → `docker compose up -d --force-recreate api` → `docker compose ps` 가 (healthy)
4. **확인**: 사이트에서 실데이터 추천 → 카드에 "대출 가능 (조회 기준) · …" 등이 보임. `docker compose logs api --since 10m | grep 정보나루` 에 실패가 없어야 정상
   - `HTTP 오류(406)` 이면 옛 코드(Accept 헤더) → 1번 다시. VM IP 가 막히면 다른 HTTP 오류 번호가 나옴 → 정보나루에 IP 등록 확인
   - 같은 결과를 한 번 더 열어도 `availability_call_counts` 의 오늘 숫자가 늘지 않으면 정상 (12시간 캐시. 위 "설정"의 psql 명령)
5. **끄기**: `.env` 의 `DATA4LIBRARY_API_KEY=` 를 비우고 `--force-recreate api` (표 · 데이터는 그대로, 화면은 "상태 확인 불가")

### VM 배포 때 할 일 — 추천 반응 버튼 (L11.2)

1. **새 코드 반영**: `docker compose up -d --build` (api · 프론트 모두)
2. **새 표 만들기** (처음 한 번, 서버를 켜는 것만으로는 안 생김): `docker compose exec api python -m scripts.create_tables`
   - 출력에 `새로 만든 표: recommendation_feedback` (두 번째부터는 "없음"). 기존 표 · 데이터는 그대로
   - 표를 만들기 전에 반응 버튼을 누르면 저장이 실패하고 화면에 "반응을 저장하지 못했어요" (상세 · ♡ · 추천은 그대로)
3. **확인**: 회원으로 로그인 → 추천 결과에서 책 상세 → 좋아요 · 별로예요 등을 몇 개 누름 → 아래 집계
4. **집계 (읽기만, DB 에 쓰지 않음)**: `docker compose exec api python -m scripts.feedback_summary`
   ```
   추천 반응 집계 (읽기 전용)
   전체 3건
     좋아요(positive) 2건 66.7%
     보통이에요(neutral) 0건 0.0%
     별로예요(negative) 1건 33.3%
   recommender 별
     ml_mock 전체 3 · 좋아요 2 · 보통이에요 0 · 별로예요 1
   ```
   - 회원 번호 · 아이디 · 책 번호는 나오지 않음 (숫자만). 반응이 없으면 "아직 반응이 없어요"
   - 내 PC: `.venv\Scripts\python -m scripts.feedback_summary` (backend 폴더에서)

### VM 배포 때 할 일 — 내 취향 저장 (L11.4)

1. **새 코드 반영**: `docker compose up -d --build` (api · 프론트 모두)
2. **새 표 만들기** (처음 한 번, 서버를 켜는 것만으로는 안 생김): `docker compose exec api python -m scripts.create_tables`
   - 출력에 `새로 만든 표: saved_preferences` (두 번째부터는 "없음"). 기존 표 · 데이터는 그대로
   - 표를 만들기 전에 취향 모달을 열면 "저장한 취향을 확인하지 못했어요", 저장하면 "취향을 저장하지 못했어요" (모달 · 추천은 그대로)
3. **확인**: 회원으로 로그인 → "나의 취향" → 몇 개 고르고 [내 취향 저장] → × 로 닫고 새로고침 → 다시 열어 [불러오기] → 같은 취향 → [지우기]
4. **저장된 줄 수만 보기** (내용은 보지 않음): `docker exec -it readable-db psql -U readable -d readable -c "SELECT count(*) FROM saved_preferences;"`
   - 회원 탈퇴 → 그 회원의 줄은 DB 가 같이 지움 (ON DELETE CASCADE)

## 폴더 구조
```
backend/
  app/
    main.py        앱 시작점, 라우터를 모음, 서버 시작 때 추천기 준비(lifespan)
    schemas.py     요청/응답 데이터 모양 (Pydantic)
    config.py      .env 에서 설정 읽기
    db.py          DB 연결 준비
    models.py      DB 표 정의 (SQLAlchemy). 책·도서관 4개 + 로그인용 3개(users, sessions, bookshelf) + 구글 연결 1개 + 수요 점수 2개(demand_scores L4, genre_demand_scores L6). L6: books 에 실데이터 칸 8개 추가, L8: 장르 버튼 칸 major_genre_ids_json 추가, L11.2: 추천 반응 recommendation_feedback, L11.4: 저장한 취향 saved_preferences
    clock.py       시간 도우미 (지금 UTC 시각, DB에서 꺼낸 시각을 UTC로 맞추기)
    security.py    비밀번호 해시(Argon2id), 세션 값 만들기·해시(SHA-256)
    auth_crud.py   로그인용 DB 함수 (사용자, 세션, 실패 횟수·잠금, 내 책장)
    origin_check.py 요청 출처 검사 (로그인·책장·추천 반응(L11.2)·저장한 취향(L11.4) API의 POST·PUT·DELETE)
    log_filter.py  접속 로그에서 구글 로그인 주소의 ? 뒤(code·state) 가리기
    google_oauth.py 구글 로그인 계산 (state·PKCE·nonce, 구글 주소, 임시 쿠키, 토큰 교환, id_token 검사, 닉네임 정리)
    crud.py        DB 조회 함수 (책, 소장, 도서관)
    recommender.py 추천 모듈 (isbn13 + score 반환, 나중에 AI로 교체)
    preferences.py 취향 버튼 30개(장르 7 GB · 스토리 11 SB · 소재 12 MB, L8) + 추가 질문 2개 정의 (서버에는 여기 한 곳만, L3)
    standard_tags.py 표준 태그 200개 (버튼마다, Mock 취향 모델의 단어 사전, L8 · 해시태그 글자, L9)
    hashtags.py    결과 카드 해시태그 고르기: 최대 3개 · confirmed 먼저 · 스위치 HASHTAG_FILL_WITH_SIMILAR (L9)
    clarifier.py   추가 질문 판단 모듈 (Mock 단어 규칙, 나중에 AI로 교체, L3)
    taste_model.py 취향 모델 약속(PM 노션 7번 이름, L5) + 요청 만들기 + 가짜 취향 모델(L8: 버튼 태그 단어 · 장르 버튼) + 응답 검사(틀리면 전체 거절) (L4 → L8)
    genre_fill.py  장르 순위로 N권 채우기 split · sequential (L5, L6에서 ml_mock 에 연결, L8: 장르 버튼)
    ml_mock_recommender.py 추천기 ml_mock: 취향 후보(버튼마다) → 검사 → 한 번 더 거르기 → 수요(책 점수 하나) → 최종 점수 → 장르 채우기 · 이유 (L4 → L8). L9.2: 호출 · 최종 점수 · 이유를 메서드로 나눔
    ai_taste.py    진짜 취향 AI 호출부: 요청 JSON(moods · topics 앞 3개) · HTTP(X-API-Key · 7초 · 64KB · 리다이렉트/프록시 안 씀) · 응답 검사(틀리면 전체 거절) (L9.2)
    ai_recommender.py 추천기 ai: ml_mock 흐름 그대로 + 장르별 동시 호출(전체 8초) · 응답마다 취향 0~1 · 수요 0~1 뒤 80:20 · R09 이유 (L9.2)
    library_api.py 정보나루 bookExist 한 번 부르기 + 응답 검사(Y/N 아니면 실패) · urllib · 3초 · 16KB · Accept */* · 리다이렉트/프록시 안 씀 (L10)
    availability.py 대출 상태: 캐시 12시간 · 하루 상한(KST) · 재시도 1번 · 실패 10분 쉼 · 같은 ISBN 중복 합치기 · 전체 8초 (L10)
    search_store.py 같은 취향으로 다른 책 보기: 첫 추천 후보를 서버 메모리에 30분 · 최대 500개 · 잠금 · 최대 3번 (L11.1, 서버를 다시 켜면 비어서 시작)
    mock_data.py   [샘플] 가짜 데이터 (seed 스크립트와 테스트만 사용)
    routers/       주소별 기능 (health, recommend, books, libraries, auth, bookshelf, google_auth, preferences, availability, feedback(L11.2 추천 반응), saved_preferences(L11.4 저장한 취향))
  scripts/
    seed_sample.py [샘플] 데이터를 DB에 넣는 스크립트
    create_tables.py 없는 표만 만들고, 있는 표에는 없는 칸만 붙이는 스크립트 (데이터는 넣지 않음, L6 칸 붙이기)
    load_demand_csv.py ML팀 수요 예측 CSV 검사 + demand_scores 표 전체 교체 (L4)
    load_books_csv.py PM 도서 마스터(65칸) 검사 + books 추가/갱신(지우지 않음) + MAPO_CENTRAL 소장 (L6 → L8)
    load_genre_demand_csv.py PM 통합 수요 파일 검사 · 책 표(장르 버튼)와 맞춰 줄 만들기 + genre_demand_scores 표 전체 교체 (L6 → L8)
    load_book_tags_csv.py PM 도서-태그 파일(17칸) 검사 · 태그 사전 대조 + book_tags 표 전체 교체 (L9)
    seed_literature_sample.py [샘플] 문학책 15권 + 가짜 수요 넣기 / --remove (시연용, 따로 실행할 때만, L4)
    feedback_summary.py 추천 반응 집계 — 전체 · 반응별 · 추천 방식별 숫자만, 읽기만 (L11.2)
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
    test_recommend_preferences.py 추천의 answers·preferences 테스트 (전과 같음, 묶음마다 0~3개 · 순서, 로그, L3 → L6)
    test_books_csv.py 도서 마스터 로더 · books 칸 붙이기(L5 DB · 서버 시작으로는 안 붙음) · 빈 홈페이지 도서관 API (L6 → L8)
    test_genre_demand_csv.py 수요 표 · 통합 수요 로더 (점수 없는 책 줄 없음 · major 만 · 도서 먼저) (L6 → L8)
    test_book_tags_csv.py 태그 표 · 태그 로더 (사전 밖 · 버튼 다름 · 도서 없음 거부, 출력에 값 없음) (L9)
    test_hashtags.py 해시태그 고르기 (confirmed 먼저 · 최대 3 · 안 B) · 추천 응답 hashtags 칸 · 로그에 안 남음 (L9)
    test_survey_v4.py 버튼 30 · 태그 200 상수 ↔ PM 원본 CSV 대조(파일 없으면 건너뜀) · 요청 규칙 · 요청 JSON 모양 (L8, L6 test_survey_v3 대신)
    test_realdata_recommend.py 실데이터 추천: 책 점수 하나 · 장르 버튼 채우기 · 버튼마다 부르기 · 점수 없는 책 제외 · HIGH 제외 (L6 → L8)
    test_ai_taste.py 취향 AI 호출부 · 응답 검사 · IREAD_ 설정 (가짜 AI 서버 http.server, 진짜 AI · 인터넷 접속 없음) (L9.2)
    test_ai_recommender.py 추천기 ai: 장르 0~3개 · 동시 호출 시간 · 하나 실패면 503 · 다른 장르 책 · 점수 섞기(요청마다) · R09 · 서버 시작 (L9.2)
    test_library_api.py 정보나루 설정 · 새 표 2개 · 호출부 · 응답 검사 · Accept 406 · 키가 로그/오류에 없음 (가짜 정보나루 http.server) (L10)
    test_availability.py 대출 상태 API: 캐시 · 실패 때 이전 값 유지 · 10분 쉼 · 재시도 · 하루 상한 · 전체 8초 · 동시 요청 1번 · 추천 API 그대로 (L10)
    test_recommend_more.py 같은 취향으로 다른 책 보기: 5·5·2 · 4번째 거절 · 30분 · 500개 · 동시 20번 · 422/404 · 재시작 · 로그 · 가짜 AI 호출 0 · 장르 배분 · 이유 그대로 (L11.1)
    test_feedback.py 추천 반응 표 · API: 저장 · 바꿈 · 취소 · 멱등 · 401/404/422 · 남의 것 못 봄 · 끼어든 저장도 한 줄 · 탈퇴 0줄 · 출처 403 · 추천 응답 그대로 (L11.2)
    test_feedback_summary.py 추천 반응 집계 스크립트: 0건 · 건수 · 비율 · 추천 방식별 · 회원 · 책 정보 출력 없음 · DB 그대로 (L11.2)
    test_saved_preferences.py 저장한 취향 표 · API: 저장 · 덮어쓰기 · 지우기 · 401/422 · 남의 것 못 봄 · 끼어든 저장도 한 줄 · 탈퇴 0줄 · 없는 ID 빼고 불러오기 · 출처 403 · 추천 응답 그대로 (L11.4)
    fixtures/      가짜 실데이터 CSV (ISBN 990…, 몇 줄). 실제 데이터 파일은 저장소에 넣지 않음
  Dockerfile          FastAPI 이미지 만드는 방법
  .dockerignore       이미지에서 뺄 파일 (.env, .venv, tests 등)
  docker-compose.yml  DB + API 함께 실행 설정
  requirements.txt    서버 실행용 패키지
  requirements-dev.txt 테스트 도구 포함 (내 PC 전용)
  .env.example     설정 양식 (.env 는 git에 안 올라감)
```
