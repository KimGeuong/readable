// 앱 설정을 한곳에 모은 파일
// 화면 코드는 import.meta.env 를 직접 읽지 않고, 여기서 꺼낸 값만 사용한다.

// ---------- 가짜(mock) / 실제(real) API ----------
export type ApiMode = 'mock' | 'real'

const rawMode = (import.meta.env.VITE_API_MODE ?? 'real').trim().toLowerCase()
if (rawMode !== 'mock' && rawMode !== 'real') {
  // 오타가 있는데 조용히 한쪽으로 동작하면 헷갈리므로 바로 알린다
  throw new Error(`VITE_API_MODE 는 mock 또는 real 이어야 합니다. (지금 값: "${rawMode}")`)
}

/** 어떤 API를 쓸지 (없으면 real) */
export const API_MODE: ApiMode = rawMode

// ---------- 백엔드 주소 ----------
//   VITE_API_BASE_URL=/                      → 화면과 같은 주소로 부른다 (기본. 개발: Vite 프록시, 배포: Nginx)
//   VITE_API_BASE_URL=http://127.0.0.1:8000  → 다른 주소로 직접 부른다 (검색·상세만 됨. 로그인 쿠키는 붙지 않음)
//   값이 아예 없으면(빈 글자 포함) 설정 실수이므로 바로 에러
const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').trim()

if (API_MODE === 'real' && !rawBaseUrl) {
  // .env 를 만들지 않았거나 이름을 틀렸을 때 바로 알 수 있게
  throw new Error(
    'VITE_API_BASE_URL 이 설정되지 않았습니다. frontend/.env.example 을 복사해 .env 를 만드세요.',
  )
}

/** 백엔드 주소 (끝의 / 는 제거해서 저장). '/' 이면 빈 글자 '' = 같은 주소의 /api/... 로 부름 */
export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, '')
