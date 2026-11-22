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
- 실제 모드는 백엔드 CORS 허용 주소가 `http://localhost:5173`이어야 합니다. 그래서 브라우저도 **localhost**로 여세요 (127.0.0.1:5173은 다른 주소로 취급됨).
- 요청 시간 제한은 10초입니다(`api/http.ts`). 넘으면 "서버에 연결할 수 없어요" 화면이 나옵니다.

## 상태 화면 확인용 (가짜 API 전용, 개발 서버에서만)
`VITE_API_MODE=mock`일 때만 동작합니다. 주소 뒤에 붙이면 켜지고, 지우면 꺼집니다. 배포용 빌드에서는 동작하지 않습니다.

| 주소 | 확인할 화면 |
|---|---|
| `http://localhost:5173/?mock_delay=5000` | 로딩 (모든 응답 5초 지연) |
| `http://localhost:5173/?mock_fail=network` | 요청 실패: 서버 연결 실패 (추천·상세) |
| `http://localhost:5173/?mock_fail=server` | 요청 실패: 서버 오류 500 (추천·상세) |
| `http://localhost:5173/?mock_fail=validation` | 요청 실패: 입력 형식 오류 422 (추천만) |
| `http://localhost:5173/?mock_fail=not_found` | 요청 실패: 책 없음 404 (상세만) |
| 장르 "종교"로 검색 | 결과 없음 |

같이 쓰기: `?mock_delay=3000&mock_fail=network`

## 검사와 빌드
```powershell
npm run lint      # 코드 검사 (oxlint)
npm run build     # 타입 검사(tsc) + 배포용 파일 만들기 → dist/ 폴더
npm run preview   # dist/ 결과를 http://localhost:4173 에서 미리보기
```
- 배포할 때는 `.env`의 `VITE_API_BASE_URL`만 VM 주소로 바꾸고 `npm run build`

## 폴더 구조
```
frontend/
  index.html        첫 HTML. 여기의 <div id="root"> 안에 React 화면이 그려짐
  src/
    main.tsx        React 시작점 (App을 화면에 붙임)
    App.tsx         지금 화면이 무엇인지 기억하고 화면 3개를 바꿔 끼움
    pages/          화면 3개
      SearchPage.tsx      검색 (문장 + 장르)
      ResultsPage.tsx     추천 결과 Top 5 카드
      BookDetailPage.tsx  책 상세 + 소장 도서관 링크
    components/     여러 화면이 쓰는 부품
      BookCard.tsx        결과 카드 한 장
      HomepageLink.tsx    https 주소만 새 탭 링크로
      status/             상태 화면 3개
        LoadingState.tsx    로딩
        EmptyState.tsx      결과 없음
        ErrorState.tsx      요청 실패
    hooks/useApi.ts  불러오기 공통 훅 (loading / success / error + 다시 시도)
    api/            데이터를 받는 창구 (화면은 api/index.ts 만 사용)
      index.ts            VITE_API_MODE 에 따라 http.ts 또는 mock.ts 연결
      http.ts             실제 API (axios, 시간 제한 10초, 에러 → ApiError)
      mock.ts             [샘플] 가짜 데이터 + 가짜 API
      mockOptions.ts      가짜 지연·실패 설정 (?mock_delay, ?mock_fail)
      errors.ts           ApiError (network / server / validation / not_found)
    utils/errorMessage.ts  에러 종류 → 사용자용 안내 문장
    types/api.ts    백엔드 schemas.py 와 같은 TypeScript 타입
    constants/genres.ts  장르 선택지 (백엔드 KDC 대분류와 같음)
    utils/url.ts    링크 안전 검사 (https만)
    config.ts       설정 모음 (API 주소)
    vite-env.d.ts   .env 값의 TypeScript 타입
    index.css       전체 스타일
  public/           그대로 복사되는 파일 (favicon 등)
  vite.config.ts    개발 서버 설정 (localhost:5173만)
  .env.example      설정 양식 (.env 는 git에 안 올라감)
```
