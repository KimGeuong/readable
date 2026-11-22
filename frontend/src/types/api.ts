// 백엔드 응답·요청 형식을 TypeScript 타입으로 옮긴 파일
// ⚠️ backend/app/schemas.py 와 1:1로 맞춰야 한다. 백엔드가 바뀌면 여기도 같이 바꾼다.
//    (이름은 백엔드 JSON과 똑같이 snake_case 그대로 사용: lib_code, top_k ...)
//
// 파이썬 → TypeScript 대응
//   str          → string
//   float, int   → number
//   list[X]      → X[]
//   X | None     → X | null
//   기본값이 있는 칸(= 안 보내도 되는 칸) → 이름 뒤에 ?

/** schemas.Holding: 어떤 도서관이 이 책을 가지고 있는지 */
export interface Holding {
  lib_code: string
  homepage: string
}

/** schemas.RecommendRequest: POST /api/recommend 요청 본문 */
export interface RecommendRequest {
  /** 읽고 싶은 책 설명 (필수, 1글자 이상) */
  query: string
  /** 장르 (선택). KDC 앞자리 숫자('8') 또는 이름('문학') */
  genre?: string | null
  /** 도서관 코드 목록 (선택) */
  lib_codes?: string[] | null
  /** 추천 받을 책 수 (선택, 기본 5, 1~50) */
  top_k?: number
}

/** schemas.RecommendedBook: 추천 결과 한 권 */
export interface RecommendedBook {
  isbn13: string
  title: string
  score: number
  reason: string
  holdings: Holding[]
}

/** schemas.RecommendResponse: POST /api/recommend 응답 */
export interface RecommendResponse {
  books: RecommendedBook[]
}

/** schemas.BookDetail: GET /api/books/{isbn13} 응답 */
export interface BookDetail {
  isbn13: string
  title: string
  authors: string
  publisher: string
  description: string
  holdings: Holding[]
}

/** schemas.ErrorResponse: 404 등 에러 응답 ({"detail": "..."}) */
export interface ErrorResponse {
  detail: string
}

/** schemas.Library: GET /api/libraries 응답의 한 항목 */
export interface Library {
  lib_code: string
  name: string
  address: string
  homepage: string
}
