// 최근 본 책 (L11.3, 작업지시서 0장 · 1장): 브라우저 localStorage 에 최대 5권
//
// localStorage: 브라우저 안의 작은 저장 공간. 창을 닫거나 껐다 켜도 남는다 (sessionStorage 는 탭을 닫으면 사라짐).
//   이 사이트 주소에서만 읽을 수 있고, 서버로는 보내지 않는다.
//
// ⚠️ 저장하는 것: 책 번호 · 제목 · 표지 주소 · 본 시각 — 이 4칸만.
//    검색 문장 · 취향 · 아이디 · 닉네임 등 회원 정보는 절대 넣지 않는다.
//
// 저장 값은 사용자가 개발자 도구로 바꿀 수 있는 값이다 → 읽을 때마다 검사한다 (utils/googleReturn.ts 와 같은 방식)
//   하나라도 규칙에 안 맞으면 통째로 버린다 (빈 목록 + 저장 값도 지움)
//
// localStorage 를 못 쓰는 브라우저(사생활 보호 모드 등): 모든 함수가 try/catch 로 조용히 넘어간다 → 기능만 꺼짐
//   L11.3 3단계: isRecentStorageAvailable() 이 false 면 둥근 버튼도 그리지 않음
import { charCount } from './authRules.ts'
import { isSafeHttpsUrl } from './url.ts'

export const RECENT_STORAGE_KEY = 'readable_recent_books'
const STORAGE_KEY = RECENT_STORAGE_KEY
const VERSION = 1 // 값 모양이 바뀌면 숫자를 올린다 (옛 모양은 버림)
export const RECENT_MAX = 5 // PM 확정 (12/02): 최대 5권
const TITLE_MAX = 200 // 제목 최대 길이 (글자 수)
const COVER_URL_MAX = 2048 // 표지 주소 최대 길이
const ITEM_KEYS = ['isbn13', 'title', 'cover_url', 'viewed_at'] // 한 권에 들어갈 칸 (이 4개만)

/** 최근 본 책 한 권 */
export interface RecentBook {
  isbn13: string
  title: string
  /** 표지 주소 (https 만). 없으면 null → 기본 표지 */
  cover_url: string | null
  /** 본 시각 (1970년부터 센 밀리초, Date.now()) */
  viewed_at: number
}

/** 한 권 검사: 규칙에 맞으면 정리한 값, 아니면 null */
function readItem(value: unknown): RecentBook | null {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return null
  const record = value as Record<string, unknown>
  const keys = Object.keys(record)
  // 칸이 정확히 4개여야 한다 (다른 칸이 끼어 있으면 버림)
  if (keys.length !== ITEM_KEYS.length || !ITEM_KEYS.every((k) => keys.includes(k))) return null
  const { isbn13, title, cover_url, viewed_at } = record
  if (typeof isbn13 !== 'string' || !/^[0-9]{13}$/.test(isbn13)) return null
  if (typeof title !== 'string') return null
  const t = title.trim()
  if (t.length === 0 || charCount(t) > TITLE_MAX) return null
  if (cover_url !== null) {
    if (typeof cover_url !== 'string' || cover_url.length > COVER_URL_MAX || !isSafeHttpsUrl(cover_url)) return null
  }
  if (typeof viewed_at !== 'number' || !Number.isFinite(viewed_at) || viewed_at <= 0) return null
  return { isbn13, title: t, cover_url, viewed_at }
}

/** 저장 값(글자) 검사: 맞으면 목록(최근순), 아니면 null */
function parse(raw: string): RecentBook[] | null {
  try {
    const data: unknown = JSON.parse(raw)
    if (typeof data !== 'object' || data === null || Array.isArray(data)) return null
    const { v, items } = data as Record<string, unknown>
    if (v !== VERSION || !Array.isArray(items) || items.length > RECENT_MAX) return null
    const books: RecentBook[] = []
    for (const item of items) {
      const book = readItem(item)
      if (!book) return null // 한 권이라도 이상하면 통째로 버림
      if (books.some((b) => b.isbn13 === book.isbn13)) return null // 같은 책이 두 번 있으면 이상한 값
      books.push(book)
    }
    return books
  } catch {
    return null // JSON 모양이 깨짐
  }
}

/** 최근 본 책 목록 읽기 (최근순). 없거나 · 이상하거나 · 저장소를 못 쓰면 빈 목록 */
export function readRecentBooks(): RecentBook[] {
  let raw: string | null
  try {
    raw = localStorage.getItem(STORAGE_KEY)
  } catch {
    return []
  }
  if (raw === null) return []
  const books = parse(raw)
  if (books === null) {
    clearRecentBooks() // 이상한 값은 남겨 두지 않는다
    return []
  }
  return books
}

/** 저장 (실패하면 조용히 넘어감) */
function write(books: RecentBook[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ v: VERSION, items: books }))
  } catch {
    // 저장소를 못 씀 (사생활 보호 모드 · 꽉 참 등): 기능만 꺼짐
  }
}

/**
 * 상세를 본 책을 목록 맨 앞에 넣는다 → 바뀐 목록을 돌려줌
 *   이미 있으면 중복 없이 맨 앞으로 옮기고, 6권째가 되면 가장 오래된 것(맨 뒤)을 버린다
 *   넣을 값도 같은 규칙으로 검사한다 (규칙에 안 맞는 책은 기록하지 않음. 표지만 이상하면 표지 없이)
 */
export function addRecentBook(
  book: { isbn13: string; title: string; cover_url?: string | null },
  now: number = Date.now(),
): RecentBook[] {
  const cover = book.cover_url && isSafeHttpsUrl(book.cover_url) && book.cover_url.length <= COVER_URL_MAX ? book.cover_url : null
  const item = readItem({ isbn13: book.isbn13, title: book.title, cover_url: cover, viewed_at: now })
  const before = readRecentBooks()
  if (!item) return before
  const next = [item, ...before.filter((b) => b.isbn13 !== item.isbn13)].slice(0, RECENT_MAX)
  write(next)
  return next
}

/** 이 브라우저에서 localStorage 를 쓸 수 있는지 (사생활 보호 모드 등에서는 false → 둥근 버튼을 그리지 않음)
 *  시험용 키를 한 번 쓰고 바로 지워 본다 */
export function isRecentStorageAvailable(): boolean {
  try {
    const probe = `${STORAGE_KEY}_probe`
    localStorage.setItem(probe, '1')
    localStorage.removeItem(probe)
    return true
  } catch {
    return false
  }
}

/** 목록 지우기 (로그아웃 · 탈퇴 · 세션 끝남 · 전체 삭제) */
export function clearRecentBooks(): void {
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    // 무시
  }
}
