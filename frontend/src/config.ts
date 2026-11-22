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
const rawBaseUrl = import.meta.env.VITE_API_BASE_URL

if (API_MODE === 'real' && !rawBaseUrl) {
  // .env 를 만들지 않았거나 이름을 틀렸을 때 바로 알 수 있게
  throw new Error(
    'VITE_API_BASE_URL 이 설정되지 않았습니다. frontend/.env.example 을 복사해 .env 를 만드세요.',
  )
}

/** 백엔드 주소 (끝의 / 는 제거해서 저장) */
export const API_BASE_URL = (rawBaseUrl ?? '').replace(/\/+$/, '')
