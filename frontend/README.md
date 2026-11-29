# 읽어볼래 프론트엔드

React + TypeScript + Vite

## 처음 한 번만
```powershell
cd C:\dev\readable\frontend
npm install                       # package.json 에 적힌 패키지 설치 (node_modules 폴더 생성)
Copy-Item .env.example .env       # API 주소 설정 (비밀값은 절대 넣지 않기)
```

## 개발 서버
```powershell
npm run dev
```
- 브라우저에서 http://localhost:5173 (내 컴퓨터에서만 접속 가능, `--host` 사용 금지)
- 코드를 저장하면 화면이 바로 바뀝니다 (HMR)
- `.env`를 바꾸면 개발 서버를 껐다(Ctrl+C) 다시 켜야 적용됩니다

## 가짜 / 실제 API 바꾸기 (`.env` 한 줄)
```
VITE_API_MODE=real   # 실제 백엔드 (VITE_API_BASE_URL, 기본) — 백엔드가 켜져 있어야 함
VITE_API_MODE=mock   # 가짜 데이터 — 백엔드 없이 동작, 화면 위에 노란 "가짜 데이터 모드" 띠 표시
```
- 실제 모드는 백엔드 허용 주소(`CORS_ALLOW_ORIGINS`)가 `http://localhost:5173`이어야 합니다. 그래서 브라우저도 **localhost**로 여세요 (127.0.0.1:5173은 다른 주소로 취급됨).

## 같은 주소로 API 부르기 (로그인 L1, Vite 프록시)
```
VITE_API_BASE_URL=/   # .env 기본값. 화면(5173)과 같은 주소의 /api/... 로 부름
```
- `npm run dev`가 `/api`로 시작하는 요청을 `http://127.0.0.1:8000`(백엔드)으로 대신 전달합니다 (`vite.config.ts`의 `proxy`). 배포에서는 Nginx가 같은 일을 합니다.
- 같은 주소라서 로그인 쿠키가 그냥 붙고, CORS 설정을 바꿀 필요가 없습니다.
- 예전 값 `http://127.0.0.1:8000`도 검색·상세는 되지만, 로그인·내 책장은 쿠키가 붙지 않아 안 됩니다.
- `npm run preview`(4173)도 같은 프록시를 쓰지만, 4173은 백엔드 허용 주소에 없어서 로그인·책장 POST는 403입니다. 필요하면 `backend/.env`의 `CORS_ALLOW_ORIGINS`에 `,http://localhost:4173`을 더하세요.
- 가짜 모드의 [샘플] 계정: 아이디 `sample01` / 비밀번호 `sample1234` (메모리에만 저장, 새로고침하면 가입한 계정·책장이 사라짐)

## 구글 로그인 (L2)
- 로그인·회원가입 화면의 "구글로 계속하기"는 **백엔드 `.env`에 구글 설정 3개가 있을 때만** 보입니다 (`/api/auth/google/enabled`).
- 가짜(mock) 모드와 `VITE_API_BASE_URL`이 `/`가 아닐 때는 보이지 않습니다. 구글에서 돌아오는 주소가 `localhost:5173`이라, 화면과 API가 같은 주소여야 하기 때문입니다.
- 구글에서 돌아오면 주소가 `/?google=ok` 또는 `/?google=failed`가 되고, 화면이 읽은 뒤 바로 지웁니다.
- 로그인 전에 ♡를 누른 뒤 구글로 로그인하면, 그 책을 담고 내 책장으로 갑니다 (sessionStorage에 화면 이름·책 번호·시각만 10분 동안).
  - L3 7단계부터: 결과 화면(또는 결과에서 연 상세)에서 갔으면 **결과 화면으로 돌아와 다시 추천**하고 그 책을 담습니다. 이때 sessionStorage에 검색 문장·추가 질문 답·설문 값도 같이 저장합니다(키 6개, 쿠키·토큰 없음). 돌아와서 읽을 때 규칙에 안 맞으면 버리고 검색 화면으로 갑니다.
  - L6-2: 저장 형식은 그대로이고, 돌아오면 저장해 둔 문장 · 취향을 홈 검색창(입력칸 · 태그)에도 채웁니다. 홈에서 적용만 해 둔 취향 태그는 저장하지 않습니다.
- 헤더 "○○님"을 누르면 내 정보(닉네임·로그인 방식·로그아웃)가 나옵니다 (L3).
  - L7: 내 정보 아래에 **닉네임 변경**(저장하면 헤더 "○○님"도 바로 바뀜) · **비밀번호 변경**(아이디 회원만, 구글 회원에게는 칸이 없음) · **회원 탈퇴**(경고 + 확인 칸: 아이디 회원은 비밀번호, 구글 회원은 "탈퇴". 확인 전에는 버튼이 막힘)가 있습니다. 탈퇴하면 홈으로 가서 "탈퇴했어요…" 안내가 나오고 로그인이 풀립니다
  - L7: 서버의 400(현재 비밀번호 틀림 등)은 오류 종류 `bad_request`입니다. 401 과 달리 로그아웃으로 처리하지 않습니다. 화면 문장은 `utils/authMessage.ts`가 종류만 보고 고릅니다 (서버 문장을 쓰지 않음)
  - 가짜(mock) 모드도 같은 흐름입니다 (아이디 회원만. 가짜 모드에는 구글 회원이 없음)
- 요청 시간 제한은 10초입니다(`api/http.ts`). L3부터 넘으면 추천·상세 화면에 "시간이 너무 오래 걸렸어요"(다시 시도 있음)가 나옵니다. 로그인·회원가입·내 책장 문장은 지금처럼 "서버에 연결할 수 없어요"입니다.

## 상태 화면 확인용 (가짜 API 전용, 개발 서버에서만)
`VITE_API_MODE=mock`일 때만 동작합니다. 주소 뒤에 붙이면 켜지고, 지우면 꺼집니다. 배포용 빌드에서는 동작하지 않습니다.

| 주소 | 확인할 화면 |
|---|---|
| `http://localhost:5173/?mock_delay=5000` | 로딩 (모든 응답 5초 지연) |
| `http://localhost:5173/?mock_delay=7000` | 추천 로딩의 5초 지연 안내 "조금 더 시간이 걸리고 있어요…" (L3) |
| `http://localhost:5173/?mock_fail=network` | 요청 실패: 서버 연결 실패 (추천·상세 + 로그인·책장 요청 모두) |
| `http://localhost:5173/?mock_fail=server` | 요청 실패: 서버 오류 500 (추천·상세 + 로그인·책장 요청 모두) |
| `http://localhost:5173/?mock_fail=validation` | 요청 실패: 입력 형식 오류 422 (추천만) |
| `http://localhost:5173/?mock_fail=not_found` | 요청 실패: 책 없음 404 (상세만) |
| `http://localhost:5173/?mock_fail=timeout` | 요청 실패: 시간 초과 (추천만, 10초를 기다리지 않고 바로. L3) |


같이 쓰기: `?mock_delay=3000&mock_fail=network`
- L3 추가 질문 판단(clarify) 요청: `mock_delay`는 적용, `mock_fail`은 `network`·`server`일 때만 실패 (`validation`·`timeout`은 추천에만)
- 가짜 모드의 추가 질문 판단·설문 검사는 백엔드와 같은 규칙입니다 (`utils/preferenceRules.ts`)
- L5(11/26): 설문은 더는 거르지 않아서(언어권·형식 삭제) **설문으로는 결과 없음 화면이 나오지 않습니다** (전에 있던 "일본문학만 → 결과 없음" 줄은 지움). ui-check는 응답을 빈 목록으로 바꿔치기해서 확인합니다
- L6(11/29): 가짜 모드에 **[샘플] 사아도서관**(SAMPLE004, 주소 · 홈페이지 `""`)이 있어서 「바다로 간 고양이」가 "소장 도서관 4곳"입니다. 상세 화면에서 이 도서관은 링크 없이 "(홈페이지 링크 없음)"으로 보입니다 (실데이터 마포중앙도서관과 같은 모양)

## 취향 설문 · 추가 질문의 값 (L6 설문 v3)
- **분위기 9개 · 주제 16개는 ID로 주고받고, 화면에는 표시 글자를 보여 줍니다.** 짝 목록은 `src/constants/preferences.ts`의 `MOOD_OPTIONS` · `TOPIC_OPTIONS`, 바꾸는 함수는 `labelOf()`
  - 예) 서버에 `warm_comforting` → 화면 "따뜻하고 위로되는", `family` → "가족과 부모·자녀"
  - 세부 장르 14개는 지금처럼 이름 그대로 (이름 = 보내는 값 = 화면 글자)
  - 추가 질문 화면은 서버가 준 선택지 ID를 `labelOf()`로 글자로 바꿔 그리고, 답은 ID로 보냅니다
  - 목록을 바꿀 때는 `backend/app/preferences.py`와 함께 바꿉니다 (백엔드 테스트가 PM 원본 JSON과 같은지 확인)
- 취향은 묶음마다 **0~3개**, 4번째는 안 골라지고 그 탭 아래 안내("장르는 3개까지 …" · "분위기는 3개까지 …" · "주제는 3개까지 …"). 넣기 · 빼기 · 3개 제한은 `togglePreference()` 하나(모달 · 태그 × 가 같이 씀)
- extra 주제 4개(과학과 미래 · 범죄와 미스터리 · 마법과 상상의 세계 · 문학과 예술)는 모달의 "더보기"를 눌러야 보입니다 (L6-2). 골라 두었으면 펼친 채로 열림

## 홈 검색창 + 취향 모달 (L6-2)
- 설문 페이지 대신 **홈 위 팝업**(`components/PreferenceModal.tsx`, HTML 기본 `<dialog>`). 여는 곳: 검색 상자 "취향 선택" · 머리말 "취향으로 찾기" · 결과의 "취향 다시 고르기" (홈이 아니면 홈으로 온 뒤)
  - 탭 3개(←/→/Home/End), 탭마다 고른 개수, 장르만 "n순위", 아래 요약 · 선택 초기화 · "취향 적용하기 (n)"
  - "취향 적용하기"를 눌러야 반영. × · Esc · 바깥 클릭 = 취소. 닫히면 연 버튼으로 포커스(그 버튼이 사라졌으면 검색 상자 버튼), 열린 동안 뒤 화면 스크롤 막힘, 550px 이하는 아래에서 올라옴
- 검색 상자 안 태그(`components/PreferenceTags.tsx`): 장르는 "1순위 · ○○", × 로 하나씩 빼기(장르는 순위 당겨짐)
- "책 추천받기"는 **문장 또는 취향**이 있으면 켜지고, 있는 것만 보냅니다
  - 문장만 → 추가 질문 화면 (서버가 애매하다고 볼 때만)
  - 취향만 → `{ preferences, top_k }`, 질문 없이 결과
  - 문장 + 취향 → `{ query, preferences, top_k }`, 질문 없이 결과
- 결과 위: 문장이 있으면 "처음 요청: “…”", 취향이 있으면 "고른 취향: …" (둘 다면 두 줄)
- 고른 취향은 앱이 켜져 있는 동안만 (`App.tsx`의 `appliedPrefs`). 돌아오면 검색창 문장은 마지막으로 보낸 그대로(문장 없이 보냈으면 빈 칸)

## 검사와 빌드
```powershell
npm run lint      # 코드 검사 (oxlint)
npm run build     # 타입 검사(tsc) + 배포용 파일 만들기 → dist/ 폴더
npm run preview   # dist/ 결과를 http://localhost:4173 에서 미리보기
```
- 배포할 때도 `.env`의 `VITE_API_BASE_URL=/` 그대로 `npm run build` (Nginx가 같은 주소로 묶어 줌)

## 화면 자동 점검 (`npm run ui-check`)
화면 없는 브라우저(Edge 또는 Chrome)를 띄워 사람 대신 클릭·입력하면서, 디자인 v2의 "바뀌면 안 되는 동작" 48개와 로그인 L1 흐름 30개(로그인·회원가입·잠금 안내·♡ 이어서 담기·내 책장 빼기·375px), 구글 로그인 L2 11개(버튼은 사용 여부와 같은지, 돌아온 뒤 성공·실패 처리, 저장하는 값), 추가 질문·로딩 L3 점검(3단계: 시간 초과 3개, 4단계: 로딩바·안내·5초 지연 안내·검색 버튼을 두 번 눌러도 결과 화면은 한 번 8개, 5단계: 추가 질문 화면 19개(질문 2번·1번·0번, 이전·건너뛰기·바로 추천, 판단 실패, 키보드, 375px, "다음" 두 번 누르기), 6단계: 취향 설문·홈·헤더 13개(설문 5묶음·0개면 막힘·초기화·기억·결과 요약·키보드·375px·real 한국문학+소설), 7단계: 내 정보·구글 복귀 10개(헤더 "○○님" → 내 정보, 저장 값 검사 10가지(L5에서 15가지), real에서 /api/auth/me 바꿔치기로 구글 성공 복귀), 이후 단계마다 추가), 세부 장르 L5 7개(14개 글자·순서, 누른 순서 = 순위, 4번째 막힘, 빼면 당겨짐, 다시 고르기, real 서버 422/200), L5 보완 2개(카드 순서 = 서버 순서, 화면에 점수 숫자 없음), **설문 v3 L6 8개**(real 추가 질문 선택지가 ID 대신 글자 9개, 분위기 9 · 주제 16 글자와 순서, 4번째 분위기 · 4번째 주제 막힘, 빼면 다시 고르기, real 설문 요청에 query 없음 · 분위기 ID, 구글 복귀 분위기만 → 결과, 홈페이지 빈 글자 도서관 → 링크 없이 이름)를 확인합니다. (L5에서 설문 5묶음 → 3묶음, 설문 결과 1권 → 3권 등 기대값을 바꿈. L6에서 분위기 · 주제 글자 · 개수, "장르 없이 분위기만 → 이제 누를 수 있음", 구글 복귀 저장 값 규칙 15 → 18가지 등 21개를 새 규칙으로 바꿈), **취향 모달 · 검색창 L6-2 27개**(모달 17: 열기 · 탭 방향키 · 더보기 · 세 탭 4번째 막힘 · 순위 · ×/Esc/바깥 클릭 취소 · 적용 · 포커스 복귀 · 375px 아래에서 올라옴 / 검색창 6: 태그 · × · 버튼 켜짐 · 머리말과 "취향 다시 고르기"의 포커스 · 구글 복귀 태그 / 세 가지 요청 4: 문장만 → 질문, 취향만 · 문장 + 취향 → 질문 없음, real 요청 본문에 둘 다. 설문 화면 점검 28개는 같은 뜻의 모달 점검으로 바꿈), **내 정보 수정 · 탈퇴 L7 21개**(mock 15: 칸 순서 · 비밀번호 칸 type=password · 탈퇴 버튼 막힘 · 닉네임 규칙 · XSS 글자 그대로 · 저장 → 헤더 · 비밀번호 확인 다름 · 같음 · 틀림 · 성공 · 옛/새 비밀번호 로그인 · 정보 노출 · 탈퇴 틀림 · 성공 · 탈퇴 뒤 로그인 실패 · 375px / real 4: 새 계정으로 닉네임 · 틀림 400 · 성공(HttpOnly) · 탈퇴 / 구글 회원 2: 비밀번호 칸 없음 · "탈퇴" 입력 전 막힘. 기존 L3 내 정보 점검 1줄은 "비밀번호" 단어 검사 범위만 좁힘) 구글 점검은 진짜 구글로 가지 않습니다. (추천 이유가 빈 글자·공백뿐일 때 화면도 포함) 로그인 점검은 가짜(mock) 서버에서 하므로 실제 DB에 계정이 쌓이지 않습니다. 단 L7 real 점검은 매번 `l7…` 새 계정을 실제로 가입시켰다가 탈퇴로 지우고, 끝에 남았으면 한 번 더 지웁니다 (`sample01` 등 기존 계정은 건드리지 않음). 새 패키지는 필요 없습니다(Node 22 이상).

**준비할 것**
1. 백엔드가 켜져 있고 [샘플] 데이터가 들어 있어야 합니다. `backend` 폴더에서 `docker compose up -d` (처음이면 `docker compose exec api python -m scripts.seed_sample`)
2. 이 폴더에서 **실제 모드**(`VITE_API_MODE=real`) 개발 서버가 켜져 있어야 합니다. 다른 창에서 `npm run dev`를 실행해 http://localhost:5173 이 열리면 됩니다.
3. Edge 또는 Chrome이 설치되어 있어야 합니다. 자동으로 못 찾으면 `UI_CHECK_BROWSER` 환경변수에 브라우저 실행 파일 경로를 넣으세요.

**실행 (한 줄)**
```powershell
npm run ui-check
```

**결과 보는 법**
- 화면에 항목마다 `PASS` / `FAIL`이 나오고, 마지막 줄에 `합계: 204개 중 204개 통과, 0개 실패`처럼 나옵니다(L7 기준, 백엔드에 구글 설정이 있을 때. 설정이 없으면 바꿔치기 점검 3개가 더 돌아 207개). L7 real 점검은 새 API 가 있는 백엔드가 필요하므로 백엔드 코드를 받은 뒤에는 `docker compose up -d --build` 먼저. `연결 복구 후 "다시 시도" → 카드` 점검은 가끔 실패하는 것으로 의심됩니다(원인 미확인) — 한 번 실패하면 다시 돌려 보세요. 검색 도우미가 기대한 화면(질문 / 판단 실패 / 바로 결과)을 못 보면 `검색 도우미: … 기대한 화면(…)이 나와야 함` FAIL 줄이 하나 더 생깁니다. 5초 지연 안내를 기다리느라 전보다 15초쯤 더 걸립니다. 하나라도 실패하면 종료 코드가 1입니다.
- `frontend/ui-check-output/` 폴더
  - `results.json`: 항목별 결과
  - `01_search_1280.png` ~ `13_empty_reason_results_1280.png`: 화면 사진 (넓은 화면 1280px, 휴대폰 375px)
  - 이 폴더는 실행할 때마다 다시 만들어지며 git에 올라가지 않습니다.

**알아 둘 점**
- 백엔드와 `.env`는 건드리지 않습니다.
  - "서버 연결 실패"는 백엔드를 끄지 않고, 브라우저만 오프라인으로 바꿔 확인합니다.
  - "추천 이유가 빈 글자·공백뿐"인 경우는 브라우저가 받은 응답의 이유만 바꿔치기해서 확인합니다.
  - 가짜(mock) 모드는 `.env`를 바꾸지 않고, 5175 포트에 임시 개발 서버를 띄워 확인한 뒤 끕니다. 5175가 사용 중이면 `UI_CHECK_MOCK_PORT`로 다른 포트를 지정하세요.
- 카드 3장, 취향 결과 3권 같은 기대값은 **[샘플] 데이터 기준**입니다 (L5 보완부터 화면에 점수 숫자는 없음).
- L6: 백엔드 DB에 **실데이터(8,731권)를 넣어 둬도 그대로 통과**합니다 — 기본 추천기 `RECOMMENDER=mock`은 [샘플] 책만 보기 때문. 단 `RECOMMENDER=ml_mock`으로 켜 두면 결과 책이 달라져 실패하므로, 시연 뒤에는 `mock`으로 되돌리고 돌리세요 (`backend/README.md` "L6 실데이터 … 되돌리기")

## 폴더 구조
```
frontend/
  index.html        첫 HTML. 여기의 <div id="root"> 안에 React 화면이 그려짐
  src/
    main.tsx        React 시작점 (App을 화면에 붙임)
    App.tsx         지금 화면이 무엇인지 기억하고 화면 3개를 바꿔 끼움
    pages/          화면 6개 (검색 · 결과 · 상세 + 로그인 L1: 로그인 · 회원가입 · 내 책장. 구글 버튼은 로그인·회원가입 안에)
      SearchPage.tsx      검색 (문장 + 취향 태그 + "취향 선택" · "책 추천받기", L6-2. 예전 SurveyPage 는 L6-2에서 취향 모달로 바뀜)
      MyInfoPage.tsx      내 정보 (헤더 "○○님", L3) + 닉네임 변경 · 비밀번호 변경 · 회원 탈퇴 (L7)
      ResultsPage.tsx     추천 결과 Top 5 카드
      BookDetailPage.tsx  책 상세 + 소장 도서관 링크
      ClarifyPage.tsx     추가 질문 (검색 뒤 최대 2번, L3)
    components/     여러 화면이 쓰는 부품
      BookCard.tsx        결과 카드 한 장
      HomepageLink.tsx    https 주소만 새 탭 링크로
      GoogleButton.tsx    "또는" 줄 + 구글로 계속하기 + 안내 (구글 로그인 L2)
      PreferenceModal.tsx 취향 모달 (<dialog>, 탭 3개 각 0~3개, 장르 순위, 더보기, 적용 · 취소, L6-2)
      PreferenceTags.tsx  검색 상자 안 적용한 취향 태그 + × (L6-2)
      status/             상태 화면 3개
        LoadingState.tsx    로딩
        EmptyState.tsx      결과 없음
        ErrorState.tsx      요청 실패
    hooks/useApi.ts  불러오기 공통 훅 (loading / success / error + 다시 시도)
    api/            데이터를 받는 창구 (화면은 api/index.ts 만 사용)
      index.ts            VITE_API_MODE 에 따라 http.ts 또는 mock.ts 연결
      http.ts             실제 API (axios, 시간 제한 10초, 에러 → ApiError)
      mock.ts             [샘플] 가짜 데이터 + 가짜 API (가짜 로그인·책장 포함, 샘플 계정 sample01)
      mockOptions.ts      가짜 지연·실패 설정 (?mock_delay, ?mock_fail)
      errors.ts           ApiError (network / server / validation / not_found + unauthorized / conflict / too_many + timeout)
    utils/errorMessage.ts  에러 종류 → 사용자용 안내 문장
    constants/preferences.ts  취향 항목 3묶음(장르 14 · 분위기 9 · 주제 16, ID ↔ 글자 labelOf) + 추가 질문 2개 (백엔드 preferences.py 와 같음, L3 → L6)
    utils/preferenceRules.ts  답·설문 검사(각 0~3 · ID), "문장 또는 취향" 검사, 칩 넣기 · 빼기(togglePreference, L6-2), 추가 질문 판단(Mock), 합친 문장 (백엔드와 같은 규칙, L3 → L6)
    types/api.ts    백엔드 schemas.py 와 같은 TypeScript 타입
    constants/genres.ts  장르 선택지 (백엔드 KDC 대분류와 같음)
    utils/url.ts    링크 안전 검사 (https만)
    utils/authRules.ts  회원가입 입력 규칙 (백엔드 schemas.py 와 같음)
    utils/authMessage.ts  로그인·회원가입 실패 → 화면 문장
    utils/googleReturn.ts  구글에 다녀오는 동안의 기억 (?google=ok|failed 읽고 지우기, sessionStorage)
    config.ts       설정 모음 (API 주소)
    vite-env.d.ts   .env 값의 TypeScript 타입
    index.css       전체 스타일
  public/           그대로 복사되는 파일 (favicon 등)
  scripts/ui-check.mjs  화면 자동 점검 (npm run ui-check)
  vite.config.ts    개발 서버 설정 (localhost:5173만, /api 프록시 → 127.0.0.1:8000)
  .env.example      설정 양식 (.env 는 git에 안 올라감)
```
