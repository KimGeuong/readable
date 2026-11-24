// 구글 로그인(L2)에서 "구글에 다녀오는 동안" 필요한 기억 (작업지시서 3-6)
//
// 구글 로그인은 페이지를 떠났다가(구글 화면) 다시 처음부터 열리므로, React 의 화면 상태가 모두 사라진다.
//   1) 떠나기 직전: sessionStorage 에 { 돌아갈 화면 이름, 담으려던 책 번호, 저장한 시각 } 만 저장
//   2) 돌아온 뒤: 서버가 붙여 준 주소의 ?google=ok|failed 를 읽고 바로 지운다 (새로고침해도 다시 처리하지 않게)
//
// sessionStorage: 브라우저 탭 하나에만 남는 저장소. 탭을 닫으면 사라진다 (localStorage 는 계속 남음).
// ⚠️ 책 번호와 화면 이름(+ 10분 확인용 시각) 말고는 아무것도 넣지 않는다. 쿠키·토큰·아이디는 절대 넣지 않음.

const STORAGE_KEY = 'readable_google_return'
const MAX_AGE_MS = 10 * 60 * 1000 // 10분 지나면 무시 (서버의 임시 쿠키 10분과 같게)

/** 저장해 둘 수 있는 화면 이름 */
export type GoogleReturnScreen = 'search' | 'results' | 'detail' | 'bookshelf'
const SCREENS: GoogleReturnScreen[] = ['search', 'results', 'detail', 'bookshelf']

export interface GoogleReturn {
  screen: GoogleReturnScreen
  /** 로그인 전에 ♡를 눌러 담으려던 책 (없으면 null) */
  isbn13: string | null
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

/** 구글로 가기 직전에 저장 */
export function saveGoogleReturn(value: GoogleReturn, now: number = Date.now()): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ screen: value.screen, isbn13: value.isbn13, savedAt: now }))
  } catch {
    // 저장소를 쓸 수 없는 브라우저(사생활 보호 모드 등): 이어서 담기만 안 되고 로그인은 그대로
  }
}

/** 저장한 값 읽기 (없거나, 모양이 이상하거나, 10분이 지났으면 null). 읽기만 한다 */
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
    if (typeof data !== 'object' || data === null) return null
    const { screen, isbn13, savedAt } = data as Record<string, unknown>
    if (typeof screen !== 'string' || !SCREENS.includes(screen as GoogleReturnScreen)) return null
    if (isbn13 !== null && (typeof isbn13 !== 'string' || !/^[0-9]{13}$/.test(isbn13))) return null
    if (typeof savedAt !== 'number' || savedAt > now || now - savedAt > MAX_AGE_MS) return null
    return { screen: screen as GoogleReturnScreen, isbn13 }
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
