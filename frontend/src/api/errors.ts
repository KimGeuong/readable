// API 호출에서 생기는 에러를 4종류로 나눈다.
// 화면은 이 '종류'만 보고 사용자용 안내 문장을 고른다 (utils/errorMessage.ts).
// 서버가 보낸 자세한 오류 내용은 화면에 보여주지 않는다.

export type ApiErrorKind =
  /** 서버에 닿지 못함 (서버가 꺼짐, 인터넷 끊김, 시간 초과) */
  | 'network'
  /** 서버 내부 오류 (500번대) 또는 예상하지 못한 응답 */
  | 'server'
  /** 422: 입력 형식 오류 (예: 문장이 비어 있음) */
  | 'validation'
  /** 404: 요청한 것이 없음 (예: 없는 책) */
  | 'not_found'

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  /** HTTP 상태 코드 (서버에 닿지 못했으면 null) */
  readonly status: number | null

  constructor(kind: ApiErrorKind, status: number | null = null, message?: string) {
    // message는 개발자 확인용(콘솔). 화면에는 쓰지 않는다.
    super(message ?? kind)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
  }
}
