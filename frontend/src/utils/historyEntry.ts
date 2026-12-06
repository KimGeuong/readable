// L12: 브라우저 뒤로가기 · 앞으로가기용 "기록 칸 번호" (작업지시서 docs/뒤로가기_L12_작업지시.md)
//
// History API: 브라우저의 뒤로/앞으로 목록을 페이지가 다루는 기능
//   history.pushState(값, '')    → 목록에 한 칸 추가 (주소는 그대로)
//   history.replaceState(값, '') → 지금 칸을 바꿔 쓰기 (칸 수 그대로)
//   popstate 이벤트              → 사용자가 뒤로/앞으로를 눌러 다른 칸으로 옮겨 갔을 때 브라우저가 알려 줌
//
// ⚠️ 개인정보: 칸에 붙이는 값(history.state)에는 번호 하나만 넣는다 { readableKey: 번호 }.
//    검색 문장 · 답 · 취향 · ISBN · 닉네임은 넣지 않는다 (브라우저 기록은 디스크에 남을 수 있음).
//    번호 → 화면 정보는 App 메모리의 표(Map)에만 있다.

/** 메모리 표에 남겨 둘 최대 칸 수 (넘으면 오래된 칸부터 지움 → 그 칸으로 가면 검색 화면) */
export const HISTORY_LIMIT = 50

// 번호의 시작 = 이 페이지를 연 시각(밀리초) × 1000.
//   새로고침 · 구글에서 돌아오기로 페이지가 새로 열리면 시작 번호가 달라져서,
//   옛 페이지가 남긴 칸 번호와 새 번호가 겹치지 않는다 (겹치면 엉뚱한 화면이 뜰 수 있음)
let nextKey = Date.now() * 1000

/** 새 칸 번호 하나 */
export function newHistoryKey(): number {
  nextKey += 1
  return nextKey
}

/** 칸에 붙일 값 (번호 하나만) */
export function toHistoryState(key: number): { readableKey: number } {
  return { readableKey: key }
}

/** 칸에 붙은 값에서 번호 읽기. 우리 모양이 아니면(없음 · {} · 문자열 · 이상한 번호) null */
export function readHistoryKey(state: unknown): number | null {
  if (typeof state !== 'object' || state === null || Array.isArray(state)) return null
  const key = (state as Record<string, unknown>).readableKey
  return typeof key === 'number' && Number.isSafeInteger(key) ? key : null
}
