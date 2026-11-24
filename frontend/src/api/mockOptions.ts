// [가짜 API 전용] 상태 화면을 직접 확인하기 위한 "일부러 느리게 / 일부러 실패" 설정
//
// 사용법: 개발 서버 주소 뒤에 붙인다 (지우면 꺼짐)
//   http://localhost:5173/?mock_delay=5000        → 모든 응답을 5초 늦게 (로딩 화면 확인)
//   http://localhost:5173/?mock_fail=network      → 서버 연결 실패 흉내 (추천·상세 모두)
//   http://localhost:5173/?mock_fail=server       → 서버 오류(500) 흉내 (추천·상세 모두)
//   http://localhost:5173/?mock_fail=validation   → 입력 형식 오류(422) 흉내 (추천만)
//   http://localhost:5173/?mock_fail=not_found    → 책 없음(404) 흉내 (상세만)
//   같이 쓰기: ?mock_delay=3000&mock_fail=network
//
// ⚠️ 개발 서버(npm run dev)에서만 동작한다. 빌드한 배포 파일(npm run build)에서는 항상 꺼져 있다.

import type { ApiErrorKind } from './errors.ts'

export const DEFAULT_DELAY_MS = 400
const MAX_DELAY_MS = 30_000

export type MockOperation =
  | 'recommend'
  | 'getBook'
  | 'getLibraries'
  // 로그인 L1에서 추가: ?mock_fail=network·server 는 이 요청들도 실패시킨다 (규칙은 그대로)
  | 'signup'
  | 'login'
  | 'logout'
  | 'getMe'
  | 'getBookshelf'
  | 'addToBookshelf'
  | 'removeFromBookshelf'

/** ?mock_fail 로 고를 수 있는 실패 종류 (기존 4종 그대로. 로그인 L1의 3종은 넣지 않음) */
export type MockFailKind = Extract<ApiErrorKind, 'network' | 'server' | 'validation' | 'not_found'>

export interface MockOptions {
  delayMs: number
  fail: MockFailKind | null
}

const FAIL_KINDS: MockFailKind[] = ['network', 'server', 'validation', 'not_found']

/** 주소의 ?뒤 부분(예: '?mock_fail=network')을 읽어 설정으로 바꾼다 */
export function parseMockOptions(search: string): MockOptions {
  const params = new URLSearchParams(search)

  const rawDelay = params.get('mock_delay')
  const delay = rawDelay === null ? NaN : Number(rawDelay)
  const delayMs = Number.isFinite(delay) && delay >= 0 ? Math.min(delay, MAX_DELAY_MS) : DEFAULT_DELAY_MS

  const rawFail = params.get('mock_fail')
  const fail = FAIL_KINDS.find((k) => k === rawFail) ?? null

  return { delayMs, fail }
}

/** 이 요청(operation)을 일부러 실패시킬지. 실패시킬 종류를 돌려주고, 아니면 null */
export function failureFor(operation: MockOperation, fail: MockFailKind | null): MockFailKind | null {
  switch (fail) {
    case 'network':
    case 'server':
      return fail // 모든 요청 실패
    case 'validation':
      return operation === 'recommend' ? fail : null // 422는 추천 요청에서만
    case 'not_found':
      return operation === 'getBook' ? fail : null // 404는 책 상세에서만
    default:
      return null
  }
}

/** 지금 적용할 설정 (개발 서버가 아니면 항상 기본값) */
export function currentMockOptions(): MockOptions {
  const isDev = import.meta.env?.DEV ?? false
  if (!isDev || typeof window === 'undefined') {
    return { delayMs: DEFAULT_DELAY_MS, fail: null }
  }
  return parseMockOptions(window.location.search)
}
