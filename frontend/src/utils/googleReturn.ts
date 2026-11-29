// 구글 로그인(L2)에서 "구글에 다녀오는 동안" 필요한 기억 (작업지시서 3-6, L3 3-7)
//
// 구글 로그인은 페이지를 떠났다가(구글 화면) 다시 처음부터 열리므로, React 의 화면 상태가 모두 사라진다.
//   1) 떠나기 직전: sessionStorage 에 { 돌아갈 화면 이름, 담으려던 책 번호, (결과 화면이면) 검색 내용, 저장한 시각 } 저장
//   2) 돌아온 뒤: 서버가 붙여 준 주소의 ?google=ok|failed 를 읽고 바로 지운다 (새로고침해도 다시 처리하지 않게)
//
// sessionStorage: 브라우저 탭 하나에만 남는 저장소. 탭을 닫으면 사라진다 (localStorage 는 계속 남음).
// ⚠️ 저장하는 것: 화면 이름 · 책 번호 · 시각 + L3: 결과 화면을 다시 만들 검색 내용 { query, answers, preferences }.
//    쿠키·토큰·아이디는 절대 넣지 않는다. URL·서버·로그에도 넣지 않는다. 앱이 열리면 읽고 바로 지운다.
//
// L3 (작업지시서 3-7): 결과·상세에서 구글로 가면 돌아와서 결과 화면으로 다시 추천을 요청한다.
//   읽을 때 검색 내용이 3-3·3-4 규칙(문장 1~500자, 답 0~2개 규칙, 설문 규칙)에 안 맞으면 통째로 버린다 → 검색 화면
import { emptyPreferences } from '../constants/preferences.ts'
import type { ClarifyAnswer, Preferences, RecommendRequest } from '../types/api.ts'
import { charCount } from './authRules.ts'
import { hasQueryOrPreferences, isValidAnswers, isValidPreferences } from './preferenceRules.ts'

const STORAGE_KEY = 'readable_google_return'
const MAX_AGE_MS = 10 * 60 * 1000 // 10분 지나면 무시 (서버의 임시 쿠키 10분과 같게)
const QUERY_MAX = 500 // 검색 문장 최대 길이 (서버 QueryText 와 같음)

/** 저장해 둘 수 있는 화면 이름 */
export type GoogleReturnScreen = 'search' | 'results' | 'detail' | 'bookshelf'
const SCREENS: GoogleReturnScreen[] = ['search', 'results', 'detail', 'bookshelf']

/** L3: 결과 화면을 다시 만들 검색 내용 (서버에 다시 보낼 값만)
 *  L6: 취향 설문 결과는 문장이 없다 → query 는 null */
export interface GoogleReturnRequest {
  query: string | null
  answers: ClarifyAnswer[]
  preferences: Preferences | null
}

export interface GoogleReturn {
  screen: GoogleReturnScreen
  /** 로그인 전에 ♡를 눌러 담으려던 책 (없으면 null) */
  isbn13: string | null
  /** L3: 결과·상세에서 갔을 때만 (그 밖의 화면은 null) */
  request: GoogleReturnRequest | null
}

export type GoogleResult = 'ok' | 'failed'

/** 주소의 ?google= 값 (ok·failed 가 아니면 null). 읽기만 한다 */
export function readGoogleResult(search: string = window.location.search): GoogleResult | null {
  const value = new URLSearchParams(search).get('google')
  return value === 'ok' || value === 'failed' ? value : null
}

/** 주소에서 google= 만 지운다 (다른 값, 예: ?mock_delay 는 그대로). 페이지를 다시 불러오지 않음 */
export function removeGoogleResultFromUrl(): void {
  const url = new URL(window.location.href)
  if (!url.searchParams.has('google')) return
  url.searchParams.delete('google')
  // history.replaceState: 뒤로 가기 기록을 늘리지 않고 주소창의 주소만 바꾼다
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
}

/** RecommendRequest → 저장할 검색 내용 (서버에 다시 보낼 칸만 고른다) */
export function toGoogleReturnRequest(request: RecommendRequest): GoogleReturnRequest {
  return { query: request.query ?? null, answers: request.answers ?? [], preferences: request.preferences ?? null }
}

/** 저장해 둔 검색 내용 → 다시 보낼 RecommendRequest (결과는 지금처럼 최대 5권). L6: 문장이 없으면 query 칸을 빼고 보냄 */
export function toRecommendRequest(saved: GoogleReturnRequest): RecommendRequest {
  const base = { answers: saved.answers, preferences: saved.preferences, top_k: 5 }
  return saved.query === null ? base : { query: saved.query, ...base }
}

/** 구글로 가기 직전에 저장 (키 6개: screen · isbn13 · query · answers · preferences · savedAt) */
export function saveGoogleReturn(value: GoogleReturn, now: number = Date.now()): void {
  try {
    sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        screen: value.screen,
        isbn13: value.isbn13,
        query: value.request?.query ?? null,
        answers: value.request?.answers ?? null,
        preferences: value.request?.preferences ?? null,
        savedAt: now,
      }),
    )
  } catch {
    // 저장소를 쓸 수 없는 브라우저(사생활 보호 모드 등): 이어서 담기·결과 복귀만 안 되고 로그인은 그대로
  }
}

/** 저장해 둔 검색 내용 검사 (3-3 · 3-4 규칙 → L6 요청 규칙). 맞으면 정리한 값, 아니면 null
 *  L6: 문장(query)은 없어도 된다(null) — 그때는 설문을 1개 이상 골랐어야 한다. 문장이 있으면 지금처럼 1~500자 */
function readRequest(data: Record<string, unknown>): GoogleReturnRequest | null {
  const { query, answers, preferences } = data
  if (query !== null && query !== undefined && typeof query !== 'string') return null
  const q = typeof query === 'string' ? query.trim() : null
  if (q !== null && (q.length === 0 || charCount(q) > QUERY_MAX)) return null
  if (!isValidAnswers(answers)) return null
  if (preferences !== null && preferences !== undefined && !isValidPreferences(preferences)) return null
  if (!hasQueryOrPreferences(q, preferences as Partial<Preferences> | null | undefined)) return null
  return {
    query: q,
    answers,
    // 묶음 칸을 빼고 저장된 값도 세 묶음을 모두 채워서 쓴다 (서버도 빠진 묶음 = 빈 목록)
    // L5: 옛 모양(regions · forms · story_types)이 남아 있으면 isValidPreferences 가 거절 → 통째로 버리고 검색 화면
    preferences: preferences ? { ...emptyPreferences(), ...(preferences as Partial<Preferences>) } : null,
  }
}

/** 저장한 값 읽기 (없거나, 모양이 이상하거나, 10분이 지났거나, 검색 내용이 규칙에 안 맞으면 null). 읽기만 한다 */
export function readGoogleReturn(now: number = Date.now()): GoogleReturn | null {
  let raw: string | null
  try {
    raw = sessionStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
  if (!raw) return null
  try {
    const data: unknown = JSON.parse(raw)
    if (typeof data !== 'object' || data === null || Array.isArray(data)) return null
    const record = data as Record<string, unknown>
    const { screen, isbn13, savedAt } = record
    if (typeof screen !== 'string' || !SCREENS.includes(screen as GoogleReturnScreen)) return null
    if (isbn13 !== null && (typeof isbn13 !== 'string' || !/^[0-9]{13}$/.test(isbn13))) return null
    if (typeof savedAt !== 'number' || savedAt > now || now - savedAt > MAX_AGE_MS) return null
    // L3: 결과·상세는 검색 내용이 꼭 있어야 하고 규칙에 맞아야 한다 (안 맞으면 통째로 버림 → 검색 화면)
    if (screen === 'results' || screen === 'detail') {
      const request = readRequest(record)
      if (!request) return null
      return { screen: screen as GoogleReturnScreen, isbn13, request }
    }
    // 그 밖의 화면은 검색 내용을 쓰지 않는다 (L2 의 키 3개 형식도 그대로 받음)
    return { screen: screen as GoogleReturnScreen, isbn13, request: null }
  } catch {
    return null
  }
}

/** 저장한 값 지우기 (돌아온 뒤에는 성공·실패와 상관없이 항상 지움) */
export function clearGoogleReturn(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // 무시
  }
}
