# 읽어볼래 (readable)

**읽어볼래**는 도서관에 있지만 잘 알려지지 않은 **"숨은 책"**을 추천하는 웹 서비스입니다.
사용자가 홈 검색창에 "바다가 나오는 모험 이야기"처럼 읽고 싶은 책을 문장으로 쓰거나(문장만 쓰고 애매하면 추가 질문 최대 2번), 검색창의 **"취향 선택"** 팝업에서 장르(순위)·스토리·소재 버튼을 각 0~3개 고르면(PM 취향 버튼 30개, L8 · 문장과 함께 써도 됨, L6-2), 다음 조건을 만족하는 책을 최대 5권 골라 줍니다.
- 도서관에 **소장 중**이라 실제로 빌릴 수 있는 책 (대출 가능 여부는 도서관 홈페이지에서 확인)
- **인기 대출 목록에는 없는** 책

결과 화면에서는 책 상세 정보와 소장 도서관 홈페이지 링크까지 보여줍니다.
로그인하면 마음에 드는 책을 **내 책장**에 담아 둘 수 있습니다 (아이디·비밀번호 또는 구글 계정). 검색·추천은 로그인 없이도 됩니다.
지금은 AI 모델 대신 **임시 추천기·임시 추가 질문 판단기(Mock)**로 동작합니다. 기본은 **[샘플] 가짜 데이터**이고, L6(11/29)부터 PM이 준 **실데이터 책 8,731권 · 수요**를 내 PC DB에 불러와 `ml_mock` 추천기로 시연할 수 있습니다 (7-2, L8: PM 최종 데이터 11/30). 진짜 AI 모델은 AI팀과 연동할 예정입니다.
검색 문장·추가 질문 답·고른 취향은 **어디에도 저장하지 않습니다** (DB·로그·브라우저 저장소 모두. 구글 로그인에 다녀오는 몇 분 동안만 그 탭에 잠깐 두고 바로 지움).
단, L11.4(12/03, PM 승인)부터 **회원이 취향 모달에서 "내 취향 저장" 버튼을 누를 때만** 그 취향 1세트를 서버에 저장합니다 (자동 저장 · 자동 적용 없음, 검색 문장은 저장 안 함, 탈퇴하면 함께 삭제).

## 전체 구조

```
 [브라우저]  http://localhost:5173   (화면과 API를 같은 주소로 부름)
     │  화면: React + TypeScript (Vite 개발 서버)          ← frontend/
     │  axios로 /api/... 요청 (시간 제한 10초). 로그인 쿠키는 같은 주소라서 그냥 붙음
     ▼
 [Vite 프록시]  /api 로 시작하는 요청을 127.0.0.1:8000 으로 대신 전달 (배포에서는 Nginx가 같은 일)
     ▼
 [FastAPI]   http://127.0.0.1:8000   ── Docker 컨테이너 readable-api   ← backend/
     │  추가 질문 판단: 문장에 스토리·소재 단어가 없으면 질문 (최대 2번, Mock)
     │  추천 규칙: 소장 중 + 인기 제외 (+ L6: 실데이터 HIGH 제외)
     │  추천기: RECOMMENDER=mock(기본, [샘플] 책만 · 가짜 점수) / ml_mock(ML 규격 Mock: 취향 × 0.8 + 수요 × 0.2,
     │          L8: 실데이터 LOW 책 · 책 점수 하나(월간 대출량 예측) · 장르 버튼 순위로 5권 채우기)
     │  로그인: 아이디·비밀번호(Argon2id 해시) + 구글(OAuth, 설정이 있을 때만) → 세션 쿠키
     │  로그인·책장 API의 POST·DELETE는 요청 출처 검사 (http://localhost:5173 만)
     ▼
 [PostgreSQL 16]  127.0.0.1:5432      ── Docker 컨테이너 readable-db
        표 11개: 책·도서관 4개 (libraries / books / holdings / popularity_snapshots)
              + 로그인 4개 (users / sessions / bookshelf / oauth_accounts)
              + 수요 점수 2개 (demand_scores: [샘플]용 / genre_demand_scores: 실데이터, L8: 책 × 장르 버튼)
              + 도서 태그 1개 (book_tags: 책 × 표준 태그, L9: 결과 카드 해시태그 최대 3개)
        데이터는 Docker 볼륨(pgdata)에 저장 → 컨테이너를 꺼도 남음

 구글 로그인: [브라우저] → /api/auth/google/start → [구글 로그인 화면] → /api/auth/google/callback → 화면

 └──── FastAPI + PostgreSQL 은 Docker Compose(backend/docker-compose.yml)로 함께 켜고 끔 ────┘
```

- **Docker**: 프로그램을 "컨테이너"라는 상자에 담아, 어느 컴퓨터에서나 똑같이 실행하는 도구입니다. 우리 PC와 Azure VM에서 같은 방식으로 실행됩니다.
- **Docker Compose**: 컨테이너 여러 개(DB, API)를 파일 하나로 같이 관리하는 도구입니다.
- 모든 주소는 **내 컴퓨터(127.0.0.1 / localhost)에서만** 접속할 수 있게 열려 있습니다. 외부에 공개하는 방법은 [VM배포메모](docs/VM배포메모.md)를 참고하세요.

## 화면 흐름 (L6-2, 11/30)

```
 [홈 검색창]  문장 입력칸 + 적용한 취향 태그(장르는 "1순위 · ○○", L8: "스토리 · ○○" · "소재 · ○○", × 로 하나씩 빼기)
     │        왼쪽 "취향 선택"(골랐으면 "취향 수정 (n)") · 오른쪽 "책 추천받기"(문장 또는 취향이 있으면 켜짐)
     │
     ├─ "취향 선택" · 머리말 "취향으로 찾기" · 결과의 "취향 다시 고르기" ──▶ [취향 모달] (홈 위 팝업)
     │        탭 3개(L8: 장르 7 · 스토리 11 · 소재 12 버튼) 각 0~3개, "더보기" 없음
     │        "취향 적용하기" → 태그로 / × · Esc · 바깥 클릭 → 취소 (문장은 그대로)
     │
     └─ "책 추천받기"
          ├ 문장만        ──▶ [추가 질문] (서버가 애매하다고 볼 때만, 최대 2번) ──▶ [결과]
          ├ 취향만        ──────────────────────────────────────────────▶ [결과] (질문 없음)
          └ 문장 + 취향   ──────────────────────────────────────────────▶ [결과] (질문 없음, 둘 다 보냄)

 [결과] 위에 "처음 요청: “…”" · "고른 취향: …" (보낸 것만) → 카드 → [상세]
        "← 다시 검색"으로 돌아오면 마지막으로 보낸 문장과 태그가 그대로 (문장 없이 보냈으면 빈 칸)
```
- 고른 취향은 **앱이 켜져 있는 동안만** 기억합니다 (새로고침하면 사라짐). 예전 "취향 설문" 페이지는 L6-2에서 이 팝업으로 바뀌었습니다.

## 폴더 구조

```
readable/
  backend/    서버(API)와 DB
              FastAPI 코드(app/), 샘플 데이터 스크립트(scripts/), 테스트(tests/),
              Dockerfile, docker-compose.yml, .env.example
              → 자세한 내용: backend/README.md
  frontend/   화면
              React + TypeScript + Vite. 화면 8개(검색 / 추가 질문 / 결과 / 상세 / 로그인 / 회원가입 / 내 책장 / 내 정보) + 홈 위 취향 모달(L6-2), API 연결(src/api/)
              → 자세한 내용: frontend/README.md
  docs/       문서
              API·DB·AI 연동 공유 문서, 배포 메모, 작업 기록
  .gitattributes  줄바꿈을 LF로 통일 (Windows ↔ Linux VM)
```

## 필요한 프로그램

| 프로그램 | 용도 | 확인 명령 (PowerShell) |
|---|---|---|
| Git | 코드 받기 | `git --version` |
| Docker Desktop | DB와 API 실행 | `docker --version`, `docker compose version` |
| Node.js 22 이상 (npm 포함) | 화면 실행 | `node --version`, `npm --version` |
| Python 3.13 (선택) | 백엔드 **테스트만** 내 PC에서 실행할 때 | `python --version` |

- Docker Desktop은 **실행 중이어야** 합니다. 작업 표시줄에 고래 아이콘이 보여야 합니다.
- Python은 서버를 실행하는 데는 필요 없습니다. 서버는 Docker 안에서 돌아갑니다.

## 실행 순서 (Windows PowerShell)

### 1) 코드 받기
```powershell
cd C:\dev
git clone https://github.com/<GitHub계정>/readable.git
cd readable
```

### 2) 백엔드 설정 파일(.env) 만들기
```powershell
cd C:\dev\readable\backend
Copy-Item .env.example .env
notepad .env
```
- `POSTGRES_PASSWORD=` 뒤의 값을 **직접 정한 비밀번호로 바꾸고** 저장합니다.
- 나머지 값은 그대로 둬도 됩니다.
- `.env`는 git에 올라가지 않습니다. 비밀번호를 다른 사람에게 보내거나 문서에 적지 마세요.
- ⚠️ DB는 **처음 만들어질 때**의 비밀번호로 고정됩니다. 나중에 `.env`의 비밀번호만 바꾸면 접속이 안 됩니다.

### 3) DB + API 켜기, 샘플 데이터 넣기
```powershell
docker compose up -d --build                             # 처음에는 이미지를 만드느라 몇 분 걸림
docker compose ps                                        # readable-db, readable-api 둘 다 (healthy) 가 될 때까지 기다림
docker compose exec api python -m scripts.seed_sample    # 표 만들기 + [샘플] 데이터 (처음 한 번)
docker compose exec api python -m scripts.create_tables  # 없는 표만 만들기 (로그인용 표 · 수요 점수 표 demand_scores 등 기존 DB에 새 표가 생겼을 때. 여러 번 해도 안전)
```
확인: 브라우저에서 http://127.0.0.1:8000/health 를 열면 `{"status":"ok"}`가 보여야 합니다. API 문서는 http://127.0.0.1:8000/docs 에 있습니다.

- 샘플 데이터 스크립트는 여러 번 실행해도 데이터가 중복으로 쌓이지 않습니다.

### 4) 프론트엔드 설정과 실행
**새 PowerShell 창**을 열고 실행합니다. 이 창은 개발 서버가 계속 차지합니다.
```powershell
cd C:\dev\readable\frontend
Copy-Item .env.example .env      # 기본값 그대로 사용 (VITE_API_BASE_URL=/ → 같은 주소로 API 부르기, 실제 모드)
npm install                      # 처음 한 번 (node_modules 폴더 생성)
npm run dev
```
- ⚠️ 프론트 `.env`의 값은 브라우저에서 누구나 볼 수 있습니다. **비밀값은 절대 넣지 마세요.**

- `VITE_API_BASE_URL`은 **`/`로 둡니다.** 개발 서버가 `/api` 요청을 백엔드로 넘겨 줘서(Vite 프록시) 로그인 쿠키가 붙습니다. `http://127.0.0.1:8000`으로 바꾸면 검색은 되지만 로그인·내 책장·구글 로그인은 안 됩니다.

### 5) 화면 열기
브라우저에서 **http://localhost:5173** 을 엽니다. (`127.0.0.1:5173`이 아니라 **localhost**)
- 예를 들어 "재미있는 책 추천해 줘"로 검색하면 **추가 질문**(스토리 → 소재, L8)이 나오고, 답하면 [샘플] 책 카드와 "추가로 고른 취향"이 나옵니다. "마음이 편안해지는 성장 소설"은 질문 없이 바로 결과가 나옵니다.
- 검색창 안 **"취향 선택"**(또는 위쪽 "취향으로 찾기")을 누르면 팝업이 뜹니다. 장르 · 스토리 · 소재 버튼을 골라 (태그는 "스토리 · 만남·연애·이별" / "소재 · 사랑·연애"처럼 질문 이름을 붙여 보여 줌) "취향 적용하기" → "책 추천받기"를 누르면 추가 질문 없이 [샘플] 책 카드와 "고른 취향"이 나옵니다. 문장을 함께 적으면 결과 위에 "처음 요청"과 "고른 취향"이 같이 보입니다.
- 카드를 누르면 상세 화면과 소장 도서관 링크가 나옵니다.
- 오른쪽 위 **회원가입**으로 계정을 만들고, 카드의 ♡를 누르면 **내 책장**에 담깁니다. 위쪽 **"○○님"**을 누르면 내 정보(닉네임·로그인 방식)가 나옵니다.
- (L7) 내 정보에서 **닉네임 변경 · 비밀번호 변경(아이디 회원만) · 회원 탈퇴**를 할 수 있습니다. 비밀번호를 바꾸면 다른 기기는 로그아웃되고, 탈퇴는 확인 칸(아이디 회원 = 비밀번호, 구글 회원 = "탈퇴")을 채워야 버튼이 켜집니다. ⚠️ 시험 계정 `sample01`로 탈퇴하면 그 계정이 지워지므로 새 계정으로 해 보세요.

### 6) (선택) 구글 로그인 켜기
구글 로그인은 설정이 있을 때만 켜집니다. 설정이 없으면 로그인 화면에 구글 버튼이 보이지 않고, 아이디 로그인은 그대로 됩니다.
1. Google Cloud 콘솔에서 OAuth 클라이언트를 만듭니다 (자세한 순서: `docs/구글로그인_작업지시.md` 5장). 승인된 리디렉션 URI는 정확히 `http://localhost:5173/api/auth/google/callback`
2. `backend\.env`에 세 줄을 **메모장으로 직접** 넣습니다 (보안 비밀은 채팅·문서·캡처에 붙여 넣지 않기)
   ```
   GOOGLE_CLIENT_ID=…
   GOOGLE_CLIENT_SECRET=…
   GOOGLE_REDIRECT_URI=http://localhost:5173/api/auth/google/callback
   ```
3. `docker compose up -d --force-recreate api` → 로그인 화면에 **"구글로 계속하기"**가 보이면 성공
- 셋 중 일부만 넣으면 서버가 켜지지 않습니다 (`docker compose logs api`에 비어 있는 칸 이름이 나옴).
- Google 콘솔이 "테스트" 상태이면 **테스트 사용자로 등록한 계정만** 로그인할 수 있습니다.
- 우리 서비스는 구글 고유 번호와 이름만 받습니다. 이메일·구글 토큰은 저장하지 않습니다.

### 7) (선택) ML 규격 Mock 추천기 시연 — 문학 샘플 넣기 / 지우기
진짜 ML이 오기 전에, ML팀 규격과 같은 모양의 **가짜 추천기(`ml_mock`)**를 켜 볼 수 있습니다.

**추천기 설정 4개** (`backend\.env`, 모두 선택. 틀리면 서버가 켜지지 않음)
| 이름 | 기본 | 뜻 |
|---|---|---|
| `RECOMMENDER` | `mock` | `mock`(지금까지와 같은 결과) · `ml_mock`(취향 × 가중치 + 수요 × 가중치) |
| `TASTE_WEIGHT` | `0.8` | 취향 점수 비율 (0~1) |
| `DEMAND_WEIGHT` | `0.2` | 수요 점수 비율 (0~1, 두 값의 합 = 1) |
| `GENRE_FILL` | `split` | (L5) 세부 장르 순위로 5권 채우는 방식: `split`(3개 1순위 3 · 2순위 1 · 3순위 1 / 2개 3 · 2 / 1개 5) · `sequential`(1순위부터 차례로). 기본 `split`은 PM 확정(11/26). 다 고른 책은 점수 높은 순으로 나옴. **L6부터 `ml_mock` 추천에 씀** |

```powershell
cd C:\dev\readable\backend
docker compose exec api python -m scripts.create_tables            # 수요 점수 표가 없으면 만들기 ("새로 만든 표: demand_scores")
docker compose exec api python -m scripts.seed_literature_sample   # [샘플] 문학책 15권 + 가짜 수요 점수 넣기
notepad .env                                                       # RECOMMENDER=ml_mock 으로 바꾸고 저장
docker compose up -d --force-recreate api
```
- 화면에서 "가족 이야기가 있는 따뜻한 성장 소설" → 여러 권, 이유가 `[샘플] 취향 키워드 '…'이 책 소개와 겹쳐요`
- ⚠️ 문학 샘플이 들어 있으면 **기본 추천기(mock)의 결과도 바뀝니다.** 시연이 끝나면 꼭 되돌리세요 (ui-check는 문학 샘플이 없는 상태 기준)
```powershell
notepad .env                                                       # RECOMMENDER 줄을 지우거나 mock 으로
docker compose up -d --force-recreate api
docker compose exec api python -m scripts.seed_literature_sample --remove   # 넣은 것만 지움 (내 책장에 담긴 책은 남기고 소장만 지움)
```
- 진짜 모델 붙이기: [docs/AI팀_연동가이드.md](docs/AI팀_연동가이드.md)

### 7-2) (선택) 실데이터 불러오기 · 시연 — 내 PC 전용 (L8: PM 최종 데이터 11/30)
PM이 준 실데이터(저장소 밖 `C:\dev\v5\`, **커밋하지 않음**)를 내 PC DB에 불러와 `ml_mock`으로 시연합니다. **운영 VM 적재: PM 허락 받음(11/30 20:33), VM 업데이트 때 적재** (순서는 `backend/README.md` "L8 데이터 적재 안내").
- 순서: ① `docker compose up -d --build` → `create_tables`(L8 새 칸 `major_genre_ids_json`, L9 새 표 `book_tags`) ② **도서 마스터** 로더 `--dry-run` → 불러오기 ③ **통합 수요** 로더 `--dry-run` → 불러오기 (도서가 먼저) ④ **도서별 태그**(L9) 로더 `--dry-run` → 불러오기 ⑤ `RECOMMENDER=ml_mock` → 시연 (카드마다 해시태그 2~3개) ⑥ `RECOMMENDER`를 되돌리고 ui-check
- 명령 · 파일 · SHA-256 · 기대 숫자(책 8,731 · LOW 4,088 · 수요 3,904줄 · 점수 있는 LOW 3,854권 · 태그 19,286줄): [backend/README.md](backend/README.md) "L8 데이터 적재 안내"
- L9 해시태그: 최대 3개 · confirmed 먼저 · 모자라면 similar 로 채움. confirmed 만 쓰려면 `backend/app/hashtags.py`의 `HASHTAG_FILL_WITH_SIMILAR = False` (결정기록 L9 ①)
- 실데이터는 DB에 남겨 둬도 됩니다. 기본 `mock` 추천기는 [샘플] 책만 봐서 화면 · ui-check 결과가 그대로입니다

## 끄기

```powershell
# 화면: 개발 서버 창에서 Ctrl+C

# DB + API (backend 폴더에서)
cd C:\dev\readable\backend
docker compose stop      # 잠깐 끄기 → 다시 켜기: docker compose start
docker compose down      # 컨테이너 정리 → 다시 켜기: docker compose up -d
```
위 명령들은 **DB 데이터를 지우지 않습니다.**

백엔드 코드나 `.env`를 바꿨을 때 다시 반영하는 방법입니다. DB 데이터는 그대로 남습니다.
```powershell
docker compose up -d --build              # 백엔드 코드를 바꿨을 때
docker compose up -d --force-recreate api # backend/.env 만 바꿨을 때
```

### ⚠️ DB 데이터가 지워지는 명령 (함부로 실행 금지)
| 명령 | 결과 |
|---|---|
| `docker compose down -v` | 컨테이너 + **DB 데이터(볼륨) 삭제** |
| `docker volume rm backend_pgdata` | **DB 데이터 삭제** |
| `docker system prune --volumes` | 쓰지 않는 볼륨 전부 삭제 (**DB 데이터가 포함될 수 있음**) |

`-v`는 "볼륨(데이터 저장 공간)까지 지우기"라는 뜻입니다. 실제 데이터를 넣은 뒤에는 특히 조심하세요.

## 자주 생기는 문제

| 증상 | 원인 | 해결 |
|---|---|---|
| 화면에 **"서버에 연결할 수 없어요"** | API가 꺼져 있음 (또는 인터넷 끊김) | `backend`에서 `docker compose ps`로 상태를 확인하고, `docker compose up -d`로 켠 뒤 화면의 "다시 시도"를 누르기 |
| 화면에 **"시간이 너무 오래 걸렸어요"** | 추천·상세 요청이 10초 넘게 응답하지 않음 (5초가 지나면 "조금 더 시간이 걸리고 있어요" 안내가 먼저 나옴) | "다시 시도"를 누르기 (문장·답·설문은 그대로). 계속되면 `docker compose logs -f api`로 로그 확인 |
| 검색 뒤 **"질문을 불러오지 못했어요"** | 추가 질문 판단 요청 실패 (API 꺼짐 등) | "다시 시도", 또는 "질문 없이 추천받기"로 바로 결과 보기. API 상태는 위와 같이 확인 |
| 백엔드 코드를 바꿨는데 추가 질문이 안 나오고 바로 결과 | API 컨테이너가 예전 이미지 그대로 (`/api/preferences/clarify` 없음 → 판단 실패) | `backend`에서 `docker compose up -d --build` |
| 로그인·회원가입·♡가 **"허용되지 않은 요청이에요"(403)** | 주소를 `http://127.0.0.1:5173`으로 열었음 (요청 출처 검사는 `http://localhost:5173`만 허용) | **`http://localhost:5173`** 으로 열기 |
| 구글 로그인 후 "구글 로그인에 실패했어요" | ① 주소를 `127.0.0.1:5173`으로 열었음(구글은 localhost로 돌려보내서 임시 쿠키가 안 맞음) ② 구글에서 "취소" ③ 10분 넘게 머무름 ④ 테스트 사용자가 아닌 계정 | `http://localhost:5173`에서 다시 시도. ④는 Google 콘솔의 테스트 사용자에 추가 |
| 구글 화면에 `redirect_uri_mismatch` | Google 콘솔의 리디렉션 URI와 `.env`의 `GOOGLE_REDIRECT_URI`가 다름 | 두 곳을 `http://localhost:5173/api/auth/google/callback`으로 똑같이 맞추고 `docker compose up -d --force-recreate api` |
| 검색하면 "일시적인 오류가 생겼어요" | 표와 샘플 데이터를 아직 넣지 않았음 (표가 없어 서버 오류) | 3)의 `docker compose exec api python -m scripts.seed_sample` 실행 |
| `RECOMMENDER=ml_mock`인데 결과가 하나도 없음 | 수요 점수가 없음 (수요 점수가 없는 책은 추천하지 않음) | 7)의 `seed_literature_sample` 또는 7-2)의 실데이터 불러오기 (표가 없다는 오류면 먼저 `create_tables`) |
| 새 코드를 받은 뒤 검색·상세가 "일시적인 오류가 생겼어요" | L6: `books`에 새 칸 8개가 아직 없음 (서버가 새 칸을 읽으려다 오류) | `docker compose up -d --build` 뒤 `docker compose exec api python -m scripts.create_tables` ("새로 붙인 칸: …" 확인) |
| ui-check의 `[샘플] 카드 3장 …` 점검이 실패 (L5 보완부터 화면에 추천 점수가 없어 옛 "추천 점수" 점검은 없어짐) | 문학 샘플이 남아 있거나 `RECOMMENDER=ml_mock` (결과 책이 달라짐) | `RECOMMENDER`를 `mock`으로 되돌리고 `seed_literature_sample --remove` |
| `docker` 명령이 오류 (`cannot connect` / `pipe` / `daemon`) | **Docker Desktop이 꺼져 있음** | Docker Desktop을 실행하고 고래 아이콘이 "running"이 된 뒤 다시 실행 |
| `port is already allocated` (8000 또는 5432) | 다른 프로그램(PC에 직접 설치한 PostgreSQL, 직접 켠 uvicorn 등)이 그 포트를 사용 중 | `Get-NetTCPConnection -LocalPort 8000` (또는 `5432`)로 사용 중인 프로그램 번호(OwningProcess)를 찾아 그 프로그램을 끄기 |
| `npm run dev`가 `Port 5173 is already in use` | 다른 창에서 개발 서버가 이미 켜져 있음 | 그 창에서 Ctrl+C. 다른 포트로 바꾸지 마세요. CORS 허용 주소가 5173이라서 다른 포트에서는 연결이 실패합니다 |
| API가 계속 (unhealthy) / 재시작 반복 | `.env` 값 오류 (DB 비밀번호 불일치, `RECOMMENDER`·`CLARIFIER` 오타, `TASTE_WEIGHT`·`DEMAND_WEIGHT` 합이 1이 아님, `GENRE_FILL`이 `split`·`sequential`이 아님, `CORS_ALLOW_ORIGINS`에 `*`, `COOKIE_SECURE` 오타, `GOOGLE_…` 세 줄 중 일부만 있음) | `docker compose logs api`에서 오류 문장 확인. 모르는 설정값이 있으면 서버가 일부러 켜지지 않습니다 |
| `.env`를 바꿨는데 그대로 | 다시 시작하지 않았음 | 백엔드: `docker compose up -d --force-recreate api` / 프론트: 개발 서버를 Ctrl+C로 껐다 `npm run dev` |

## 시연 안전장치: 가짜 데이터 모드

시연 중에 백엔드에 문제가 생기면, 화면만 가짜 데이터로 계속 보여줄 수 있습니다.

1. `frontend\.env`에서 한 줄을 바꿉니다.
   ```
   VITE_API_MODE=mock
   ```
2. 개발 서버를 껐다 켭니다. `Ctrl+C` 후 `npm run dev`를 실행합니다.
3. 화면 위에 노란색 **"가짜 데이터 모드"** 띠가 보이면 성공입니다. 이때는 백엔드 없이 동작합니다.
4. 끝나면 `VITE_API_MODE=real`로 되돌리고 개발 서버를 다시 켭니다.

가짜 모드에서만 쓸 수 있는 상태 화면 확인용 주소(`?mock_delay=`, `?mock_fail=`)는 [frontend/README.md](frontend/README.md)에 있습니다.

## 테스트

```powershell
# 백엔드 (처음 한 번: 파이썬 환경 만들기)
cd C:\dev\readable\backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt

.venv\Scripts\python -m pytest -q     # 1733개 passed 면 성공 (L11.1. L10 은 1663, L9.4 · L9.5 · L9.6 뒤 1707. 원본 CSV 가 없는 PC 에서는 원본 대조 테스트 13개가 건너뜀). 메모리 SQLite를 써서 Docker가 꺼져 있어도 되고, 실제 DB·진짜 구글·진짜 AI에 접속하지 않음

# 프론트엔드
cd C:\dev\readable\frontend
npm run lint      # 코드 검사 (oxlint)
npm run build     # 타입 검사 + 배포용 파일 만들기 (dist/)
npm run ui-check  # 화면 자동 점검 (개발 서버와 백엔드가 켜져 있어야 함)
```
- `ui-check`는 구글 설정이 있으면 **299개**, 없으면 **302개**를 확인합니다 (L11.1. D1 은 272 / 275, L10 은 256 / 259, L9.3은 233 / 236, L9.1은 223 / 226, L9는 214 / 217, L8은 206 / 209, L7은 204 / 207, L6-2는 183 / 186). 설정이 없을 때만 "구글 버튼이 보이는 모양"을 응답 바꿔치기로 확인하는 3개가 더 돕니다 (설정이 있으면 진짜 버튼을 확인).
  - 5초 지연 안내 등을 기다리느라 한 번 도는 데 몇 분 걸립니다. 백엔드 코드를 바꿨다면 먼저 `docker compose up -d --build`
  - **`RECOMMENDER=mock` + 문학 샘플 없음** 상태에서 돌립니다 (7) 참고). 실데이터는 들어 있어도 됩니다
  - 백엔드 테스트 1733개 = L10 까지 1663 + L9.4 · L9.5 · L9.6 44 + **L11.1 26**(같은 취향으로 다른 책 보기: 기억 저장소 · 횟수 · 부족 · 30분 · 500개 · 동시 20번 · API mock · 가짜 AI 호출 0 · 장르 배분 · 이유 그대로). L10 까지 내역: L8까지 1272 + L9 63(태그 로더 45 · 해시태그 고르기 · API 18) + L9.1 43(표지 주소 정리 규칙 · 추천 · 상세 API) + L9.2 105(AI 호출부 · 응답 검사 · 설정 74, 가짜 AI 서버 · 추천기 `ai` 31) + L9.3 49(이유 상수 · CSV 대조 8 · 근거 찾기 · 문장 만들기 32 · 추천 응답 이유 9) + L10 131(정보나루 설정 · 표 · 호출부 · 응답 검사 · Accept 406 79, 대출 상태 API · 캐시 · 상한 · 재시도 · 중복 합치기 52). L8까지 내역: L3까지 549 + L4 172(수요 CSV 61 · 취향 모델 46 · ml_mock 49 · 문학 샘플 16) + L5 122(설문 +9 · AI 규격 이름 +37 · 장르 채우기 +76, 언어권·형식 테스트를 지운 뒤의 순증) + L5 보완 67(장르 2개 3·2 · 점수 순) + L6 208(책 로더 56 · 장르별 수요 58 · 설문 v3 50 · 추천 연결 41 · 이유 앞머리 3) + L7 114(닉네임 · 비밀번호 변경 72 · 탈퇴 42, 이름에 공격 이름) + L8 40(버튼 · 태그 CSV 대조 +11 · 새 로더 +32 · 책 점수 하나 −3: 없어진 장르 평균 규칙 7가지가 새 규칙 3개로)
  - ui-check 의 L7 real 점검은 매번 `l7…` 새 계정을 가입시켜 닉네임 · 비밀번호 변경 · 탈퇴까지 하고, 끝에 그 계정이 남았으면 지웁니다 (`sample01` 등 기존 계정은 그대로). 실제 DB 에 쓰므로 백엔드를 새 코드로 켠 뒤 돌리세요
  - 점검 목록: 디자인 v2 48개 + 로그인 L1 30개 + 구글 L2 11개 + 추가 질문·로딩 L3 53개 + 세부 장르 L5 7개 + L5 보완 2개(카드 순서 = 서버 순서 · 화면에 점수 숫자 없음) + L6 8개(설문 v3 글자 · 묶음마다 3개 · 요청에 문장 없음 · 빈 홈페이지 도서관 등) + L6-2 27개(취향 모달 17 · 검색창 태그 · 헤더 · 구글 복귀 6 · 세 가지 요청 4. 설문 점검 28개는 같은 뜻의 모달 점검으로 바꿈) + L7 21개(내 정보 수정 · 탈퇴: mock 15 · real 새 계정 4 · 구글 회원 2) + L8 2개(real 옛 설문 값 → 422 · 스토리/소재 "사랑·연애" 구분. 버튼 30개로 바뀌며 40개 점검의 글자 · 개수를 같은 뜻으로 바꿈) + L9 8개(카드 해시태그: 순서 · 최대 3개 · 빈 목록이면 줄 없음 · HTML 로 해석 안 함 · 상세에는 없음 · 375px 2개 · mock [샘플] 줄 없음) + L9.1 9개(책 표지: img 속성 · 실패하면 기본 표지 · null 이면 기본 표지 · 상자 크기 그대로 · 상세 · 375px 4개) + L9.3 10개(추천 이유) + L10 23개(대출 상태: 4가지 · 조회 중 · 이전 조회 · 실패해도 결과 정상 · 안내 문구 · 도서관 링크 · 375px · real 응답 바꿔치기) + D1 16개(디자인 시안 v12) + L11.1 27개(같은 취향으로 다른 책 보기: `?mock_more=few · many · expired` · 상세 복귀 · 375px · real 바꿔치기) (자세한 내용: frontend/README.md)
  - ⚠️ `연결 복구 후 "다시 시도" → 카드` 점검이 가끔 실패하는 것으로 의심됩니다 (원인 미확인). 한 번 실패하면 다시 돌려 보세요

## 문서

| 문서 | 내용 |
|---|---|
| [backend/README.md](backend/README.md) | 백엔드 실행 방법 2가지, 설정, DB 직접 보기, 폴더 구조 |
| [frontend/README.md](frontend/README.md) | 화면 실행, mock/real 전환, 상태 화면 확인 주소, 폴더 구조 |
| [docs/API명세.md](docs/API명세.md) | API 20개(기존 4 + 로그인 4 + 내 책장 3 + 구글 3 + 추가 질문 1 + L7 회원정보 수정 · 탈퇴 3 + L10 대출 상태 1 + L11.1 같은 취향으로 다른 책 보기 1)의 요청·응답 예시, 쿠키, 오류 코드, `/api/recommend`의 선택 칸 `answers`·`preferences` |
| [docs/L7_보안점검표.md](docs/L7_보안점검표.md) | L7 회원정보 수정 · 탈퇴: 공격별 막는 코드 위치 · 테스트 이름 · 결과, 점검을 점검하기, 남은 한계, 증거 캡처 방법 |
| [docs/DB구조.md](docs/DB구조.md) | 표 11개(책·도서관 4 + 로그인 4 + 수요 점수 2 + 도서 태그 1), 표 연결, AI팀 CSV 칸과 주의사항, 수요 예측 CSV 불러오기, 실데이터 칸 · 수요 · 로더 (L8: 장르 버튼 칸 · 월간 대출량, L9: `book_tags`) |
| [docs/AI연동규약.md](docs/AI연동규약.md) | AI 추천 모델 입출력, 전달 방식 비교, 회의에서 정할 것, 추가 질문 판단기(Clarifier) 약속·취향 항목·ML팀 답변(11/25), L4 취향 모델 약속·출력 검사·`ml_mock` |
| [docs/AI팀_연동가이드.md](docs/AI팀_연동가이드.md) | **AI팀용 한 장 정리**: 바꿀 파일·클래스·`RECOMMENDER` 이름, 요청·응답 JSON, 백엔드 거르기 규칙, 수요 CSV·오류 메시지, 점수 식·설정·10초 제한, 확인 체크리스트 |
| [docs/VM배포메모.md](docs/VM배포메모.md) | Azure VM(Ubuntu) 배포: Docker, Nginx, HTTPS, 방화벽, 프론트 올리기 |
| [docs/작업일지.md](docs/작업일지.md) | 단계별로 한 일, 문제와 해결 |
| [docs/기술스택.md](docs/기술스택.md) | 쓰는 기술: 무엇 / 왜 / 어디에 |
| [docs/결정기록.md](docs/결정기록.md) | 중요한 선택: 무엇을 / 왜 / 다른 선택지 |
| [docs/요구사항추적표.md](docs/요구사항추적표.md) | 기획 요구사항별 진행 상태 |
| [docs/발표예상질문.md](docs/발표예상질문.md) | 발표에서 나올 질문과 답 |

---

> 이 저장소는 포트폴리오 열람용입니다. 코드의 복제 · 재사용 · 배포를 허용하지 않습니다.
