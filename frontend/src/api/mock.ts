// [가짜 API] R2~R3용. 백엔드와 같은 형식(types/api.ts)으로 가짜 데이터를 돌려준다.
//
// ※ 실제 책/도서관 정보가 아닙니다. backend/app/mock_data.py 의 [샘플] 데이터와 같게 맞췄고,
//   링크 안전 검사를 확인하려고 http 홈페이지를 가진 도서관(SAMPLE003)을 하나 더 넣었습니다.
// ※ 추천 규칙도 백엔드 MockRecommender 를 흉내 냅니다:
//   소장 중인 책만 + 인기 목록 제외 + 장르(kdc 앞자리) 필터 + 가짜 점수 순 top_k
//
// ※ 상태 화면 확인용으로 일부러 느리게/실패하게 만들 수 있습니다 → mockOptions.ts 참고 (?mock_delay, ?mock_fail)
//
// R4에서 api/index.ts 가 이 파일 대신 실제 API 파일을 쓰도록 바꾸면 이 파일은 더 이상 쓰지 않는다.
import type {
  BookDetail,
  Holding,
  Library,
  RecommendRequest,
  RecommendResponse,
} from '../types/api.ts'
import { ApiError } from './errors.ts'
import { currentMockOptions, failureFor, type MockOperation } from './mockOptions.ts'

/** 실제 네트워크처럼 기다렸다가, 설정에 따라 일부러 실패시킨다 */
async function simulate(operation: MockOperation): Promise<void> {
  const { delayMs, fail } = currentMockOptions()
  await new Promise((resolve) => setTimeout(resolve, delayMs))
  const kind = failureFor(operation, fail)
  if (kind) {
    const status = { network: null, server: 500, validation: 422, not_found: 404 }[kind]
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
  { lib_code: 'SAMPLE001', isbn13: '9790000000002' },
  { lib_code: 'SAMPLE002', isbn13: '9790000000003' },
  { lib_code: 'SAMPLE001', isbn13: '9790000000004' },
  { lib_code: 'SAMPLE002', isbn13: '9790000000004' },
  // 9790000000005 는 소장 도서관 없음 → 추천에서 빠짐
]

/** 인기 목록에 있는 책 → 추천에서 빠짐 */
const POPULAR_ISBNS = new Set(['9790000000004', '9790000000099'])

// ---------------------------------------------------------------------------
// 내부 계산
// ---------------------------------------------------------------------------

function holdingsOf(isbn13: string, libCodes?: string[] | null): Holding[] {
  return HOLDINGS.filter((h) => h.isbn13 === isbn13)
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
  // 백엔드와 같은 입력 검사: 문장이 비어 있으면 422
  if (!req.query.trim()) throw new ApiError('validation', 422, '[mock] query 가 비어 있음')
  const topK = req.top_k ?? 5

  const books = BOOKS.filter((b) => holdingsOf(b.isbn13, req.lib_codes).length > 0) // 소장 중
    .filter((b) => !POPULAR_ISBNS.has(b.isbn13)) // 인기 목록 제외
    .filter((b) => !req.genre || b.kdc.startsWith(req.genre)) // 장르
    .map((b) => ({
      isbn13: b.isbn13,
      title: b.title,
      score: fakeScore(req.query, b.isbn13),
      reason: `[샘플] '${req.query}' 요청에 대한 임시 추천입니다 (인기 목록 밖의 소장 도서)`,
      holdings: holdingsOf(b.isbn13, req.lib_codes),
    }))
    .sort((a, b) => b.score - a.score || a.isbn13.localeCompare(b.isbn13))
    .slice(0, topK)

  return { books }
}

/** GET /api/books/{isbn13} 흉내. 없으면 ApiError('not_found') (백엔드 404) */
export async function getBook(isbn13: string): Promise<BookDetail> {
  await simulate('getBook')
  const book = BOOKS.find((b) => b.isbn13 === isbn13)
  if (!book) throw new ApiError('not_found', 404, '책을 찾을 수 없습니다')
  return {
    isbn13: book.isbn13,
    title: book.title,
    authors: book.authors,
    publisher: book.publisher,
    description: book.description,
    holdings: holdingsOf(book.isbn13),
  }
}

/** GET /api/libraries 흉내 */
export async function getLibraries(): Promise<Library[]> {
  await simulate('getLibraries')
  return LIBRARIES
}
