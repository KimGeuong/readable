// [가짜 API] R2~R3용. 백엔드와 같은 형식(types/api.ts)으로 가짜 데이터를 돌려준다.
//
// ※ 실제 책/도서관 정보가 아닙니다. backend/app/mock_data.py 의 [샘플] 데이터와 같게 맞췄고,
//   링크 안전 검사를 확인하려고 http 홈페이지를 가진 도서관(SAMPLE003)과
//   홈페이지가 빈 글자인 도서관(SAMPLE004, L6 — 실데이터 마포중앙도서관과 같은 모양)을 더 넣었습니다.
// ※ 추천 규칙도 백엔드 MockRecommender 를 흉내 냅니다:
//   소장 중인 책만 + 인기 목록 제외 + 장르(kdc 앞자리) 필터 + 가짜 점수 순 top_k
//
// ※ 상태 화면 확인용으로 일부러 느리게/실패하게 만들 수 있습니다 → mockOptions.ts 참고 (?mock_delay, ?mock_fail)
//
// ※ 로그인 L1: 가짜 회원가입·로그인·내 책장도 이 파일 아래쪽에 있습니다 (샘플 계정 sample01).
//
// ※ L3: 추가 질문 판단(clarify)과 추천의 answers·preferences 도 백엔드와 같은 규칙으로 흉내 냅니다
//   (규칙은 utils/preferenceRules.ts 한 곳: 422 검사, Mock 판단, 합친 문장, 언어권·형식 kdc)
import type {
  AvailabilityItem,
  BookDetail,
  BookshelfBook,
  BookshelfResponse,
  ClarifyRequest,
  ClarifyResponse,
  FeedbackPutRequest,
  FeedbackResponse,
  Holding,
  Library,
  LoginRequest,
  NicknameChangeRequest,
  PasswordChangeRequest,
  Preferences,
  RecommendRequest,
  RecommendResponse,
  RecommendedBook,
  SavedPreferencesResponse,
  SignupRequest,
  User,
  WithdrawRequest,
} from '../types/api.ts'
import {
  LOGIN_ID_MAX,
  PASSWORD_MAX,
  charCount,
  isValidLoginId,
  isValidNickname,
  isValidPassword,
} from '../utils/authRules.ts'
import {
  buildRecommenderQuery,
  hasQueryOrPreferences,
  isValidAnswers,
  isValidPreferences,
  nextQuestion,
} from '../utils/preferenceRules.ts'
import { countSelected, MAX_QUESTIONS } from '../constants/preferences.ts'
import { cleanSavedPreferences } from '../utils/savedPreferences.ts'
import { ApiError } from './errors.ts'
import { currentMockOptions, failureFor, type MockMoreKind, type MockOperation } from './mockOptions.ts'

/** 실제 네트워크처럼 기다렸다가, 설정에 따라 일부러 실패시킨다 */
async function simulate(operation: MockOperation): Promise<void> {
  const { delayMs, fail } = currentMockOptions()
  await new Promise((resolve) => setTimeout(resolve, delayMs))
  const kind = failureFor(operation, fail)
  if (kind) {
    const status = { network: null, server: 500, validation: 422, not_found: 404, timeout: null }[kind]
    throw new ApiError(kind, status, `[mock] ${operation} 일부러 실패: ${kind}`)
  }
}

// ---------------------------------------------------------------------------
// [샘플] 데이터
// ---------------------------------------------------------------------------

const LIBRARIES: Library[] = [
  { lib_code: 'SAMPLE001', name: '[샘플] 가나도서관', address: '샘플시 가나구 1', homepage: 'https://example.com/lib1' },
  { lib_code: 'SAMPLE002', name: '[샘플] 다라도서관', address: '샘플시 다라구 2', homepage: 'https://example.com/lib2' },
  // 프론트 전용: https가 아닌 주소는 링크로 만들지 않는지 확인용
  { lib_code: 'SAMPLE003', name: '[샘플] 마바도서관 (http 주소 예시)', address: '샘플시 마바구 3', homepage: 'http://example.com/lib3' },
  // 프론트 전용 (L6): 주소 · 홈페이지가 빈 글자인 도서관 (실데이터 MAPO_CENTRAL 과 같은 모양) → 링크 없이 이름만 보이는지 확인용
  { lib_code: 'SAMPLE004', name: '[샘플] 사아도서관 (홈페이지 없음 예시)', address: '', homepage: '' },
]

/** 책 정보 + 장르 필터용 kdc (kdc는 백엔드 응답에는 없고 내부 계산에만 사용) */
interface MockBook {
  isbn13: string
  title: string
  authors: string
  publisher: string
  kdc: string
  description: string
}

const BOOKS: MockBook[] = [
  { isbn13: '9790000000001', title: '[샘플] 바다로 간 고양이', authors: '샘플 작가1', publisher: '샘플출판사', kdc: '813', description: '바다를 찾아 떠나는 고양이의 모험 이야기 (샘플)' },
  { isbn13: '9790000000002', title: '[샘플] 처음 만나는 우주', authors: '샘플 작가2', publisher: '샘플출판사', kdc: '440', description: '청소년을 위한 쉬운 천문학 입문서 (샘플)' },
  { isbn13: '9790000000003', title: '[샘플] 조선의 하루', authors: '샘플 작가3', publisher: '샘플출판사', kdc: '911', description: '조선 사람들의 하루 생활을 따라가는 역사책 (샘플)' },
  { isbn13: '9790000000004', title: '[샘플] 모두가 읽는 소설', authors: '샘플 작가4', publisher: '샘플출판사', kdc: '813', description: '요즘 가장 많이 빌려 가는 인기 소설 (샘플)' },
  { isbn13: '9790000000005', title: '[샘플] 숲의 과학', authors: '샘플 작가5', publisher: '샘플출판사', kdc: '480', description: '나무와 숲이 어떻게 살아가는지 알려주는 책 (샘플)' },
]

/** 어느 도서관이 어떤 책을 가지고 있는지 */
const HOLDINGS: { lib_code: string; isbn13: string }[] = [
  { lib_code: 'SAMPLE001', isbn13: '9790000000001' },
  { lib_code: 'SAMPLE002', isbn13: '9790000000001' },
  { lib_code: 'SAMPLE003', isbn13: '9790000000001' }, // 프론트 전용 (http 링크 예시)
  { lib_code: 'SAMPLE004', isbn13: '9790000000001' }, // 프론트 전용 (L6: 홈페이지 빈 글자 예시)
  { lib_code: 'SAMPLE001', isbn13: '9790000000002' },
  { lib_code: 'SAMPLE002', isbn13: '9790000000003' },
  { lib_code: 'SAMPLE001', isbn13: '9790000000004' },
  { lib_code: 'SAMPLE002', isbn13: '9790000000004' },
  // 9790000000005 는 소장 도서관 없음 → 추천에서 빠짐
]

/** 인기 목록에 있는 책 → 추천에서 빠짐 */
const POPULAR_ISBNS = new Set(['9790000000004', '9790000000099'])

/** L11.1: ?mock_more 를 붙였을 때만 더하는 [샘플] 책 수 ([샘플] 후보 3권 + 이만큼 = 12권 · 25권) */
const EXTRA_BOOK_COUNT: Record<MockMoreKind, number> = { few: 9, expired: 9, many: 22 }

/** L11.1: "같은 취향으로 다른 책 보기" 확인용 [샘플] 책 (SAMPLE001 소장 · 인기 목록 밖 → 모두 추천 후보). 옵션이 없으면 없음 */
function extraBooks(): MockBook[] {
  const { more } = currentMockOptions()
  if (!more) return []
  return Array.from({ length: EXTRA_BOOK_COUNT[more] }, (_, i) => ({
    isbn13: `97900000002${String(i + 1).padStart(2, '0')}`,
    title: `[샘플] 더 보기용 책 ${i + 1}`,
    authors: '샘플 작가',
    publisher: '샘플출판사',
    kdc: '813',
    description: '같은 취향으로 다른 책 보기를 확인하려고 만든 책 (샘플)',
  }))
}

/** 기본 [샘플] 책 + (옵션이 있으면) 더 보기용 책 */
const allBooks = (): MockBook[] => [...BOOKS, ...extraBooks()]

/** 기본 소장 + (옵션이 있으면) 더 보기용 책은 모두 SAMPLE001 소장 */
const allHoldings = () => [...HOLDINGS, ...extraBooks().map((b) => ({ lib_code: 'SAMPLE001', isbn13: b.isbn13 }))]

// ---------------------------------------------------------------------------
// 내부 계산
// ---------------------------------------------------------------------------

function holdingsOf(isbn13: string, libCodes?: string[] | null): Holding[] {
  return allHoldings().filter((h) => h.isbn13 === isbn13)
    .filter((h) => !libCodes || libCodes.length === 0 || libCodes.includes(h.lib_code))
    .map((h) => ({
      lib_code: h.lib_code,
      homepage: LIBRARIES.find((lib) => lib.lib_code === h.lib_code)?.homepage ?? '',
    }))
}

/** [가짜 점수] 질문+ISBN으로 0.50~0.99 (같은 질문이면 항상 같은 점수) */
function fakeScore(query: string, isbn13: string): number {
  let hash = 0
  for (const ch of `${query}|${isbn13}`) {
    hash = (hash * 31 + ch.charCodeAt(0)) % 1000
  }
  return Math.round((0.5 + (hash / 999) * 0.49) * 100) / 100
}

// ---------------------------------------------------------------------------
// 가짜 API 함수 (실제 API와 이름·모양이 같아야 함)
// ---------------------------------------------------------------------------

/** POST /api/recommend 흉내 */
export async function recommend(req: RecommendRequest): Promise<RecommendResponse> {
  await simulate('recommend')
  // L3: 선택 칸 검사 (백엔드와 같은 422 규칙). 안 보내면 [] · null 과 같음
  const answers = req.answers ?? []
  if (!isValidAnswers(answers)) throw new ApiError('validation', 422, '[mock] answers 규칙 위반')
  if (req.preferences != null && !isValidPreferences(req.preferences)) {
    throw new ApiError('validation', 422, '[mock] preferences 규칙 위반')
  }
  // L6: 백엔드와 같은 규칙 — 문장을 보냈으면 1~500자, 문장이 없으면 설문 1개 이상 (둘 다 없으면 422)
  if (!hasQueryOrPreferences(req.query, req.preferences)) {
    throw new ApiError('validation', 422, '[mock] 문장도 취향도 없음')
  }
  const query = req.query?.trim() ?? '' // 문장이 없으면 빈 글자 (백엔드와 같음)
  const topK = req.top_k ?? 5
  // L5: 설문(장르 · 분위기 · 주제)은 거르지 않는다 (백엔드 기본 mock 추천기와 같음. 장르 채우기는 ml_mock 만)
  // 추천기에 넘기는 문장 = 원문 + 답 (답이 없으면 원문 그대로 → 점수가 전과 같음)
  const scoreQuery = buildRecommenderQuery(query, answers)
  // 기본 이유는 원문으로, 문장 없이 취향만이면 "고른 취향" (백엔드 make_reason 과 같음)
  const reason = query
    ? `[샘플] '${query}' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)`
    : '[샘플] 고른 취향에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)'

  const candidates = allBooks().filter((b) => holdingsOf(b.isbn13, req.lib_codes).length > 0) // 소장 중
    .filter((b) => !POPULAR_ISBNS.has(b.isbn13)) // 인기 목록 제외
    .filter((b) => !req.genre || b.kdc.startsWith(req.genre)) // 장르
    .map((b) => ({
      isbn13: b.isbn13,
      title: b.title,
      score: fakeScore(scoreQuery, b.isbn13),
      reason,
      holdings: holdingsOf(b.isbn13, req.lib_codes),
      hashtags: [], // L9: [샘플] 책은 태그가 없음 (백엔드 기본 mock 추천기와 같음) → 카드에 해시태그 줄 없음
      cover_url: null, // L9.1: [샘플] 책은 표지 주소가 없음 (백엔드와 같음) → 기본 표지
      reason_detail: null, // L9.3: [샘플] 책은 상세 이유가 따로 없음 (백엔드와 같음) → 상세는 reason 그대로
    }))
    .sort((a, b) => b.score - a.score || a.isbn13.localeCompare(b.isbn13))

  // L11.1: 백엔드처럼 앞 top_k 권만 보여 주고, 더 보여 줄 책이 있으면 후보를 기억해 search_id 를 붙인다
  const books = candidates.slice(0, topK)
  if (candidates.length <= topK) return { books, search_id: null, rounds_left: 0 }
  const searchId = `mock-search-${++mockSearchCount}`
  mockSearches.set(searchId, { pool: candidates, shown: new Set(books.map((b) => b.isbn13)), roundsLeft: MOCK_MAX_ROUNDS, topK })
  return { books, search_id: searchId, rounds_left: MOCK_MAX_ROUNDS }
}

// ---------------------------------------------------------------------------
// L11.1: 같은 취향으로 다른 책 보기 (백엔드 app/search_store.py 와 같은 규칙, 페이지를 다시 열면 비어서 시작)
// ---------------------------------------------------------------------------

const MOCK_MAX_ROUNDS = 3

interface MockSearch {
  /** 점수 순 후보 전체 (첫 추천 때 만든 카드 그대로) */
  pool: RecommendedBook[]
  /** 지금까지 보여 준 책 (가짜 서버가 직접 쌓음) */
  shown: Set<string>
  roundsLeft: number
  topK: number
}

const mockSearches = new Map<string, MockSearch>()
let mockSearchCount = 0

/** POST /api/recommend/more 흉내. 기억이 없으면(모르는 id · 다 씀 · ?mock_more=expired) ApiError('not_found') */
export async function recommendMore(searchId: string): Promise<RecommendResponse> {
  await simulate('recommendMore')
  const entry = mockSearches.get(searchId)
  if (!entry || currentMockOptions().more === 'expired') {
    throw new ApiError('not_found', 404, '[mock] 기억 없음 (처음부터 다시 검색)')
  }
  const books = entry.pool.filter((b) => !entry.shown.has(b.isbn13)).slice(0, entry.topK)
  books.forEach((b) => entry.shown.add(b.isbn13))
  entry.roundsLeft -= 1
  const hasMore = entry.pool.some((b) => !entry.shown.has(b.isbn13))
  if (entry.roundsLeft <= 0 || !hasMore) {
    mockSearches.delete(searchId) // 끝 → 바로 지움 (다시 부르면 기억 없음)
    return { books, search_id: null, rounds_left: 0 }
  }
  return { books, search_id: searchId, rounds_left: entry.roundsLeft }
}

/** POST /api/preferences/clarify 흉내 (backend clarifier.py 와 같은 규칙, utils/preferenceRules.ts) */
export async function clarify(req: ClarifyRequest): Promise<ClarifyResponse> {
  await simulate('clarify')
  if (!req.query.trim() || [...req.query.trim()].length > 500) {
    throw new ApiError('validation', 422, '[mock] query 규칙 위반')
  }
  if (!isValidAnswers(req.answers)) throw new ApiError('validation', 422, '[mock] answers 규칙 위반')
  const question = nextQuestion(req.query.trim(), req.answers)
  return {
    needs_clarification: question !== null,
    asked: req.answers.length,
    max_questions: MAX_QUESTIONS,
    question: question
      ? { id: question.id, text: question.text, options: [...question.options], multiple: true }
      : null,
  }
}

/** GET /api/books/{isbn13} 흉내. 없으면 ApiError('not_found') (백엔드 404) */
export async function getBook(isbn13: string): Promise<BookDetail> {
  await simulate('getBook')
  const book = allBooks().find((b) => b.isbn13 === isbn13) // L11.1: ?mock_more 책도 상세가 열리게
  if (!book) throw new ApiError('not_found', 404, '책을 찾을 수 없습니다')
  return {
    isbn13: book.isbn13,
    title: book.title,
    authors: book.authors,
    publisher: book.publisher,
    description: book.description,
    holdings: holdingsOf(book.isbn13),
    cover_url: null, // L9.1: [샘플] 책은 표지 주소가 없음 → 기본 표지
  }
}

// ---------------------------------------------------------------------------
// L10: 대출 상태 (가짜. 정보나루를 부르지 않음)
// ---------------------------------------------------------------------------

/** [샘플] 책마다 고정한 가짜 상태 (화면에 4가지가 다 보이게). 시각은 한국 시간 12월 2일 10:05 */
const MOCK_CHECKED_AT = '2026-12-02T01:05:00Z'
const MOCK_STALE_AT = '2026-12-01T00:30:00Z' // 한국 시간 12월 1일 9:30 (이전 조회 예시)
const MOCK_AVAILABILITY: Record<string, Pick<AvailabilityItem, 'status' | 'stale'>> = {
  '9790000000001': { status: 'available', stale: false },
  '9790000000002': { status: 'unavailable', stale: false },
  '9790000000003': { status: 'check_holding', stale: false },
  '9790000000004': { status: 'unknown', stale: false },
  '9790000000005': { status: 'available', stale: true },
}

/** GET /api/availability 흉내. 모르는 ISBN 은 "상태 확인 불가" (백엔드: DB 에 없는 책)
 *  ?mock_loan=unknown · stale · fail · slow 로 대출 조회만 바꿔 볼 수 있음 (mockOptions.ts) */
export async function getAvailability(isbns: string[]): Promise<AvailabilityItem[]> {
  const { loan } = currentMockOptions()
  if (loan === 'slow') await new Promise((resolve) => setTimeout(resolve, 3000))
  await simulate('getAvailability')
  if (loan === 'fail') throw new ApiError('server', 500, '[mock] getAvailability 일부러 실패: mock_loan=fail')
  return [...new Set(isbns)].map((isbn13) => {
    if (loan === 'unknown') return { isbn13, status: 'unknown', checked_at: null, stale: false }
    if (loan === 'stale') return { isbn13, status: 'available', checked_at: MOCK_STALE_AT, stale: true }
    const fixed = MOCK_AVAILABILITY[isbn13]
    if (!fixed || fixed.status === 'unknown') return { isbn13, status: 'unknown', checked_at: null, stale: false }
    return { isbn13, status: fixed.status, checked_at: fixed.stale ? MOCK_STALE_AT : MOCK_CHECKED_AT, stale: fixed.stale }
  })
}

/** GET /api/libraries 흉내 */
export async function getLibraries(): Promise<Library[]> {
  await simulate('getLibraries')
  return LIBRARIES
}

// ---------------------------------------------------------------------------
// 로그인 L1: 가짜 회원가입 · 로그인 · 내 책장
//   - 브라우저 메모리에만 저장한다 → 새로고침하면 모두 사라지고 샘플 계정만 남는다
//   - 규칙은 백엔드와 같게 흉내 낸다: 같은 실패 문장(401), 5번 실패 10분 잠금(429), 200권(409)
//   - 가짜라도 비밀번호를 그대로 들고 있지 않는다: SHA-256 해시만 메모리에 둔다
//     (진짜 서버는 Argon2id. 여기는 브라우저 기본 기능 crypto.subtle 만 써서 새 패키지 없이)
// ---------------------------------------------------------------------------

interface MockAccount {
  nickname: string
  passwordHash: string
  failed: number
  lockedUntil: number // 이 시각(밀리초)까지 잠금, 0이면 잠기지 않음
}

/** [샘플] 계정: 아이디 sample01 / 비밀번호 sample1234 (frontend/README.md 에 적어 둠) */
const SAMPLE_ACCOUNT: { loginId: string; account: MockAccount } = {
  loginId: 'sample01',
  account: {
    nickname: '[샘플] 독자',
    // sha256('sample1234')
    passwordHash: '9ab807c9b3bbb40efa327e625d0f891876f12cc59f2e3466ed3a36318e68c7a9',
    failed: 0,
    lockedUntil: 0,
  },
}

const accounts = new Map<string, MockAccount>([[SAMPLE_ACCOUNT.loginId, { ...SAMPLE_ACCOUNT.account }]])
const bookshelves = new Map<string, { isbn13: string; added_at: string }[]>()
let currentLoginId: string | null = null // 가짜 "세션": 지금 로그인한 아이디

const MOCK_BOOKSHELF_MAX = 200
const MOCK_MAX_FAILED = 5
const MOCK_LOCK_MS = 10 * 60 * 1000

async function sha256(text: string): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)))
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

function toUser(loginId: string): User {
  return { login_id: loginId, nickname: accounts.get(loginId)?.nickname ?? '' }
}

function requireLogin(): string {
  if (!currentLoginId) throw new ApiError('unauthorized', 401, '[mock] 로그인이 필요해요')
  return currentLoginId
}

/** POST /api/auth/signup 흉내 */
export async function signup(req: SignupRequest): Promise<User> {
  await simulate('signup')
  if (!isValidLoginId(req.login_id) || !isValidPassword(req.password) || !isValidNickname(req.nickname)) {
    throw new ApiError('validation', 422, '[mock] 입력 규칙 위반')
  }
  if (accounts.has(req.login_id)) throw new ApiError('conflict', 409, '[mock] 이미 사용 중인 아이디')
  accounts.set(req.login_id, {
    nickname: req.nickname.trim(),
    passwordHash: await sha256(req.password), // 앞뒤 공백도 그대로
    failed: 0,
    lockedUntil: 0,
  })
  currentLoginId = req.login_id // 가입하면 바로 로그인
  return toUser(req.login_id)
}

/** POST /api/auth/login 흉내 (remember 는 메모리 저장이라 의미 없음) */
export async function login(req: LoginRequest): Promise<User> {
  await simulate('login')
  const failed = () => new ApiError('unauthorized', 401, '[mock] 아이디 또는 비밀번호가 틀렸어요')
  if (charCount(req.login_id) > LOGIN_ID_MAX || charCount(req.password) > PASSWORD_MAX) throw failed()

  const account = accounts.get(req.login_id)
  if (!account) throw failed()
  if (account.lockedUntil > Date.now()) throw new ApiError('too_many', 429, '[mock] 잠김')

  if ((await sha256(req.password)) !== account.passwordHash) {
    account.failed += 1
    if (account.failed >= MOCK_MAX_FAILED) {
      account.lockedUntil = Date.now() + MOCK_LOCK_MS
      account.failed = 0
    }
    throw failed()
  }
  account.failed = 0
  account.lockedUntil = 0
  currentLoginId = req.login_id
  return toUser(req.login_id)
}

/** POST /api/auth/logout 흉내 */
export async function logout(): Promise<void> {
  await simulate('logout')
  currentLoginId = null
}

/** GET /api/auth/me 흉내 */
export async function getMe(): Promise<User | null> {
  await simulate('getMe')
  return currentLoginId ? toUser(currentLoginId) : null
}

/** GET /api/bookshelf 흉내 (최근에 담은 순) */
export async function getBookshelf(): Promise<BookshelfResponse> {
  await simulate('getBookshelf')
  const loginId = requireLogin()
  const books: BookshelfBook[] = (bookshelves.get(loginId) ?? []).flatMap((item) => {
    const book = BOOKS.find((b) => b.isbn13 === item.isbn13)
    return book
      ? [{ isbn13: book.isbn13, title: book.title, authors: book.authors, publisher: book.publisher, added_at: item.added_at }]
      : []
  })
  return { books }
}

/** POST /api/bookshelf 흉내 (이미 있으면 그대로 성공) */
export async function addToBookshelf(isbn13: string): Promise<BookshelfBook> {
  await simulate('addToBookshelf')
  const loginId = requireLogin()
  const book = /^[0-9]{13}$/.test(isbn13) ? BOOKS.find((b) => b.isbn13 === isbn13) : undefined
  if (!book) throw new ApiError('not_found', 404, '책을 찾을 수 없습니다')

  const shelf = bookshelves.get(loginId) ?? []
  let item = shelf.find((i) => i.isbn13 === isbn13)
  if (!item) {
    if (shelf.length >= MOCK_BOOKSHELF_MAX) throw new ApiError('conflict', 409, '[mock] 책장이 가득 참')
    item = { isbn13, added_at: new Date().toISOString() }
    bookshelves.set(loginId, [item, ...shelf]) // 맨 앞 = 가장 최근
  }
  return { isbn13: book.isbn13, title: book.title, authors: book.authors, publisher: book.publisher, added_at: item.added_at }
}

/** DELETE /api/bookshelf/{isbn13} 흉내 (없어도 성공) */
export async function removeFromBookshelf(isbn13: string): Promise<void> {
  await simulate('removeFromBookshelf')
  const loginId = requireLogin()
  bookshelves.set(loginId, (bookshelves.get(loginId) ?? []).filter((i) => i.isbn13 !== isbn13))
}

// ---------------------------------------------------------------------------
// 회원정보 수정 · 탈퇴 L7: 진짜 서버(routers/auth.py)와 같은 순서 · 같은 종류의 오류
//   가짜 모드에는 구글 회원이 없어서 아이디 회원 흐름만 흉내 낸다 (구글 회원 화면은 real 점검에서 확인)
//   "다른 기기 로그아웃"은 가짜 세션이 하나뿐이라 흉내 낼 것이 없음
// ---------------------------------------------------------------------------

/** 현재 비밀번호 다시 확인 (진짜 check_current_password 와 같음: 잠김 429 → 틀림 400 + 횟수 → 맞음 초기화) */
async function checkMockPassword(account: MockAccount, password: string): Promise<void> {
  if (account.lockedUntil > Date.now()) throw new ApiError('too_many', 429, '[mock] 잠김')
  if (charCount(password) > PASSWORD_MAX || (await sha256(password)) !== account.passwordHash) {
    account.failed += 1
    if (account.failed >= MOCK_MAX_FAILED) {
      account.lockedUntil = Date.now() + MOCK_LOCK_MS
      account.failed = 0
    }
    throw new ApiError('bad_request', 400, '[mock] 현재 비밀번호가 틀렸어요')
  }
  account.failed = 0
  account.lockedUntil = 0
}

/** PATCH /api/auth/me 흉내 (가입과 같은 닉네임 규칙) */
export async function changeNickname(req: NicknameChangeRequest): Promise<User> {
  await simulate('changeNickname')
  const loginId = requireLogin()
  if (!isValidNickname(req.nickname)) throw new ApiError('validation', 422, '[mock] 닉네임 규칙 위반')
  const account = accounts.get(loginId)
  if (account) account.nickname = req.nickname.trim()
  return toUser(loginId)
}

/** POST /api/auth/password 흉내 (새 비밀번호 규칙 422 → 현재 비밀번호 확인 → 같은 비밀번호 400) */
export async function changePassword(req: PasswordChangeRequest): Promise<void> {
  await simulate('changePassword')
  const loginId = requireLogin()
  if (!isValidPassword(req.new_password)) throw new ApiError('validation', 422, '[mock] 새 비밀번호 규칙 위반')
  const account = accounts.get(loginId)
  if (!account) throw new ApiError('unauthorized', 401, '[mock] 로그인이 필요해요')
  await checkMockPassword(account, req.current_password)
  if (req.new_password === req.current_password) throw new ApiError('bad_request', 400, '[mock] 같은 비밀번호')
  account.passwordHash = await sha256(req.new_password)
}

/** POST /api/auth/withdraw 흉내 (아이디 회원: 비밀번호 확인 → 계정 · 책장 삭제 → 로그아웃) */
export async function withdraw(req: WithdrawRequest): Promise<void> {
  await simulate('withdraw')
  const loginId = requireLogin()
  const account = accounts.get(loginId)
  if (!account) throw new ApiError('unauthorized', 401, '[mock] 로그인이 필요해요')
  await checkMockPassword(account, req.password ?? '')
  accounts.delete(loginId)
  bookshelves.delete(loginId)
  feedbacks.delete(loginId) // L11.2: 탈퇴하면 반응도 함께 지움 (진짜 서버의 CASCADE 흉내)
  savedTastes.delete(loginId) // L11.4: 저장한 취향도 함께 지움 (같은 CASCADE 흉내)
  currentLoginId = null
}

// ---------------------------------------------------------------------------
// 추천 반응 L11.2: 진짜 서버(routers/feedback.py)와 같은 규칙 · 같은 종류의 오류
//   - 회원 전용(401) · 없는 책 404 · 회원별로 따로 · 페이지를 다시 열면 모두 사라짐 (메모리)
//   - ?mock_feedback=fail · load_fail · slow 로 반응 요청만 바꿔 볼 수 있음 (mockOptions.ts)
// ---------------------------------------------------------------------------

/** 회원(아이디) → (책 번호 → 반응) */
const feedbacks = new Map<string, Map<string, { reaction: FeedbackPutRequest['reaction']; displayed_rank: number | null }>>()

const REACTIONS = ['negative', 'neutral', 'positive']

/** 진짜 서버처럼: 형식이 틀리거나 없는 책이면 404 */
function requireBook(isbn13: string): void {
  const book = /^[0-9]{13}$/.test(isbn13) ? allBooks().find((b) => b.isbn13 === isbn13) : undefined
  if (!book) throw new ApiError('not_found', 404, '책을 찾을 수 없습니다')
}

/** 저장 · 취소만 일부러 늦게 / 실패 (?mock_feedback=slow · fail) */
async function simulateFeedbackChange(operation: 'putFeedback' | 'deleteFeedback'): Promise<void> {
  const { feedback } = currentMockOptions()
  if (feedback === 'slow') await new Promise((resolve) => setTimeout(resolve, 2000))
  await simulate(operation)
  if (feedback === 'fail') throw new ApiError('server', 500, `[mock] ${operation} 일부러 실패: mock_feedback=fail`)
}

/** GET /api/feedback/{isbn13} 흉내 */
export async function getFeedback(isbn13: string): Promise<FeedbackResponse> {
  await simulate('getFeedback')
  if (currentMockOptions().feedback === 'load_fail') {
    throw new ApiError('server', 500, '[mock] getFeedback 일부러 실패: mock_feedback=load_fail')
  }
  const loginId = requireLogin()
  requireBook(isbn13)
  const saved = feedbacks.get(loginId)?.get(isbn13)
  return { isbn13, reaction: saved?.reaction ?? null, displayed_rank: saved?.displayed_rank ?? null }
}

/** PUT /api/feedback/{isbn13} 흉내 (값 검사도 진짜와 같게: 반응 3가지 · 순위는 1~5 정수나 null) */
export async function putFeedback(isbn13: string, req: FeedbackPutRequest): Promise<FeedbackResponse> {
  await simulateFeedbackChange('putFeedback')
  const loginId = requireLogin()
  requireBook(isbn13)
  const rank = req.displayed_rank
  if (!REACTIONS.includes(req.reaction) || (rank !== null && !(Number.isInteger(rank) && rank >= 1 && rank <= 5))) {
    throw new ApiError('validation', 422, '[mock] 반응 값 규칙 위반')
  }
  const mine = feedbacks.get(loginId) ?? new Map()
  mine.set(isbn13, { reaction: req.reaction, displayed_rank: rank })
  feedbacks.set(loginId, mine)
  return { isbn13, reaction: req.reaction, displayed_rank: rank }
}

/** DELETE /api/feedback/{isbn13} 흉내 (없어도 성공) */
export async function deleteFeedback(isbn13: string): Promise<void> {
  await simulateFeedbackChange('deleteFeedback')
  const loginId = requireLogin()
  feedbacks.get(loginId)?.delete(isbn13)
}

// ---------------------------------------------------------------------------
// 저장한 취향 L11.4: 진짜 서버(routers/saved_preferences.py)와 같은 규칙 · 같은 종류의 오류
//   - 회원 전용(401) · 회원별로 1세트 · 저장하면 통째로 덮어씀 · 페이지를 다시 열면 모두 사라짐 (메모리)
//   - ?mock_taste=fail · load_fail · slow · stale 로 이 요청들만 바꿔 볼 수 있음 (mockOptions.ts)
// ---------------------------------------------------------------------------

/** 회원(아이디) → 저장한 취향 · 저장 시각 */
const savedTastes = new Map<string, { preferences: Preferences; updatedAt: string }>()

/** 저장 · 지우기만 일부러 늦게 / 실패 (?mock_taste=slow · fail) */
async function simulateTasteChange(operation: 'putSavedPreferences' | 'deleteSavedPreferences'): Promise<void> {
  const { taste } = currentMockOptions()
  if (taste === 'slow') await new Promise((resolve) => setTimeout(resolve, 2000))
  await simulate(operation)
  if (taste === 'fail') throw new ApiError('server', 500, `[mock] ${operation} 일부러 실패: mock_taste=fail`)
}

/** 진짜 서버의 GET 처럼: 저장값을 지금 버튼 목록에 맞게 걸러 돌려준다
 *  ?mock_taste=stale → "예전에 저장한 값에 지금은 없는 버튼이 섞인" 경우를 흉내 (저장한 게 없으면 없는 버튼만 2개) */
function toSavedResponse(saved: { preferences: Preferences; updatedAt: string } | undefined): SavedPreferencesResponse {
  const stale = currentMockOptions().taste === 'stale'
  if (!saved && !stale) return { preferences: null, updated_at: null, removed_count: 0 }
  const base = saved?.preferences ?? { genres: [], moods: [], topics: [] }
  const raw = stale ? { genres: ['GB99', ...base.genres], moods: [...base.moods, 'SB99'], topics: base.topics } : base
  const { preferences, removed } = cleanSavedPreferences(raw)
  return { preferences, updated_at: saved?.updatedAt ?? '2026-11-30T03:00:00Z', removed_count: removed }
}

/** GET /api/saved-preferences 흉내 */
export async function getSavedPreferences(): Promise<SavedPreferencesResponse> {
  const { taste } = currentMockOptions()
  if (taste === 'slow') await new Promise((resolve) => setTimeout(resolve, 2000))
  await simulate('getSavedPreferences')
  if (taste === 'load_fail') {
    throw new ApiError('server', 500, '[mock] getSavedPreferences 일부러 실패: mock_taste=load_fail')
  }
  const loginId = requireLogin()
  return toSavedResponse(savedTastes.get(loginId))
}

/** PUT /api/saved-preferences 흉내 (값 검사도 진짜와 같게: 추천 요청의 취향 규칙 + 합계 1개 이상) */
export async function putSavedPreferences(preferences: Preferences): Promise<SavedPreferencesResponse> {
  await simulateTasteChange('putSavedPreferences')
  const loginId = requireLogin()
  if (!isValidPreferences(preferences)) throw new ApiError('validation', 422, '[mock] 취향 값 규칙 위반')
  const value: Preferences = { genres: [...(preferences.genres ?? [])], moods: [...(preferences.moods ?? [])], topics: [...(preferences.topics ?? [])] }
  if (countSelected(value) === 0) throw new ApiError('validation', 422, '[mock] 0개는 저장할 수 없음')
  const saved = { preferences: value, updatedAt: new Date().toISOString() }
  savedTastes.set(loginId, saved)
  return { preferences: value, updated_at: saved.updatedAt, removed_count: 0 }
}

/** DELETE /api/saved-preferences 흉내 (없어도 성공) */
export async function deleteSavedPreferences(): Promise<void> {
  await simulateTasteChange('deleteSavedPreferences')
  const loginId = requireLogin()
  savedTastes.delete(loginId)
}

// ---------------------------------------------------------------------------
// 구글 로그인 L2: 가짜 모드에서는 구글 로그인을 쓰지 않는다 (작업지시서 3-6 "mock 모드에서는 false")
//   → 구글 버튼이 보이지 않는다. 구글에 다녀오는 흐름은 실제 백엔드로만 확인한다.
// ---------------------------------------------------------------------------

/** GET /api/auth/google/enabled 흉내: 항상 false */
export async function getGoogleEnabled(): Promise<boolean> {
  return false
}

/** 구글 로그인 시작 주소 (가짜 모드에서는 버튼이 없어서 쓰이지 않음. 실제 API와 모양만 맞춤) */
export function googleStartUrl(remember: boolean): string {
  return `/api/auth/google/start?remember=${remember ? '1' : '0'}`
}
