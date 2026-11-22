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
    api/            데이터를 받는 창구 (화면은 api/index.ts 만 사용)
      index.ts            지금은 mock.ts 를 연결 (R4에서 실제 API로 교체)
      mock.ts             [샘플] 가짜 데이터 + 가짜 API
      errors.ts           NotFoundError 등 에러 종류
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
