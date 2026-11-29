// API 호출에서 생기는 에러를 종류(kind)로 나눈다. (기존 4종 + 로그인 L1에서 3종 + L3에서 timeout 추가)
// 화면은 이 '종류'만 보고 사용자용 안내 문장을 고른다 (utils/errorMessage.ts).
// 서버가 보낸 자세한 오류 내용은 화면에 보여주지 않는다.

export type ApiErrorKind =
  /** 서버에 닿지 못함 (서버가 꺼짐, 인터넷 끊김). 시간 초과는 L3부터 아래 timeout 으로 따로 */
  | 'network'
  /** 서버 내부 오류 (500번대) 또는 예상하지 못한 응답 */
  | 'server'
  /** 422: 입력 형식 오류 (예: 문장이 비어 있음) */
  | 'validation'
  /** 404: 요청한 것이 없음 (예: 없는 책) */
  | 'not_found'
  // ---- 로그인 L1에서 추가 (기존 4종의 판정·문장은 그대로) ----
  /** 401: 로그인이 필요함, 또는 아이디·비밀번호가 틀림 */
  | 'unauthorized'
  /** 409: 이미 있음 (예: 사용 중인 아이디, 책장이 가득 참) */
  | 'conflict'
  /** 429: 시도가 너무 많음 (로그인 5번 실패 → 10분 잠금) */
  | 'too_many'
  // ---- L3에서 추가 ----
  /** 시간 초과: 10초 안에 응답이 없음 (axios ECONNABORTED / ETIMEDOUT) */
  | 'timeout'
  // ---- L7에서 추가 (위의 판정·문장은 그대로. 기존 API는 400을 쓰지 않음) ----
  /** 400: 요청은 맞는 모양이지만 받아들일 수 없음 (현재 비밀번호 틀림, 탈퇴 확인 글자 틀림 등) */
  | 'bad_request'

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
