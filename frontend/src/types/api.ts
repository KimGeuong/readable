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
  /** 읽고 싶은 책 설명 (L6: 선택. 보내면 앞뒤 공백을 뺀 1~500자. 취향 설문만 보낼 때는 칸을 빼고 보냄)
   *  문장도 취향(preferences 셋 합 1개 이상)도 없으면 서버가 422 */
  query?: string | null
  /** 장르 (선택). KDC 앞자리 숫자('8') 또는 이름('문학') */
  genre?: string | null
  /** 도서관 코드 목록 (선택) */
  lib_codes?: string[] | null
  /** 추천 받을 책 수 (선택, 기본 5, 1~50) */
  top_k?: number
  // ---- L3에서 추가한 선택 칸 (안 보내면 지금과 완전히 같다) ----
  /** 추가 질문의 답 (선택, 0~2개) */
  answers?: ClarifyAnswer[]
  /** 취향 설문에서 고른 값 (선택) */
  preferences?: Preferences | null
}

/** schemas.RecommendedBook: 추천 결과 한 권 */
export interface RecommendedBook {
  isbn13: string
  title: string
  score: number
  reason: string
  holdings: Holding[]
  /** L9: 카드에 보일 해시태그 (서버가 최대 3개 · confirmed 먼저로 골라 줌, 예 ["#본격 추리", "#성장"]). 태그 없는 책은 [] */
  hashtags: string[]
  /** L9.1: 표지 주소 (서버가 https · 허용 호스트 4곳으로 정리한 값). null 이면 기본 표지. 옛 서버 응답엔 칸이 없을 수 있어 ? */
  cover_url?: string | null
  /** L9.3: 상세 화면용 이유 1~2문장. 실데이터 책은 글자(근거가 없으면 reason 과 함께 ""), [샘플] 책은 null → 상세는 reason.
   *  옛 서버 응답엔 칸이 없을 수 있어 ? */
  reason_detail?: string | null
}

/** schemas.RecommendResponse: POST /api/recommend · POST /api/recommend/more 응답 */
export interface RecommendResponse {
  books: RecommendedBook[]
  /** L11.1: "같은 취향으로 다른 책 보기"에 보낼 값. 더 보여 줄 책이 없으면 null. 옛 서버 응답엔 칸이 없을 수 있어 ?
   *  ⚠️ 화면 메모리(state)에만 둔다 (localStorage · sessionStorage · 주소에 넣지 않음, 결정기록 L11.1 ③) */
  search_id?: string | null
  /** L11.1: 남은 횟수 (처음 3, 더 보여 줄 책이 없으면 0). 옛 서버 응답엔 칸이 없을 수 있어 ? (없으면 0) */
  rounds_left?: number
}

/** schemas.RecommendMoreRequest: POST /api/recommend/more 요청 본문 (L11.1) */
export interface RecommendMoreRequest {
  search_id: string
}

/** L10: 대출 상태 4가지 (정보나루 조회 기준 = 전날 상태)
 *  available 대출 가능 / unavailable 대출 불가 / check_holding 소장 확인 필요 / unknown 상태 확인 불가 */
export type AvailabilityStatus = 'available' | 'unavailable' | 'check_holding' | 'unknown'

/** schemas.AvailabilityItem: 책 한 권의 대출 상태 */
export interface AvailabilityItem {
  isbn13: string
  status: AvailabilityStatus
  /** 정보나루에서 받은 시각 (UTC, 예 "2026-12-02T01:05:00Z"). unknown 이면 null */
  checked_at: string | null
  /** 이번에 새로 못 받고 이전 성공 값을 보여 주는 중이면 true ("이전 조회") */
  stale: boolean
}

/** schemas.AvailabilityResponse: GET /api/availability 응답 */
export interface AvailabilityResponse {
  items: AvailabilityItem[]
}

/** schemas.BookDetail: GET /api/books/{isbn13} 응답 */
export interface BookDetail {
  isbn13: string
  title: string
  authors: string
  publisher: string
  description: string
  holdings: Holding[]
  /** L9.1: 표지 주소 (추천 응답의 cover_url 과 같은 규칙). null 이면 기본 표지 */
  cover_url?: string | null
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

// ---------------------------------------------------------------------------
// 로그인 L1: 회원가입 · 로그인 · 내 책장 (backend/app/schemas.py 아래쪽과 1:1)
// ---------------------------------------------------------------------------

/** schemas.UserOut: 로그인한 사람 (비밀번호·세션 값은 절대 오지 않음) */
export interface User {
  /** 아이디. 구글 회원(L2)은 아이디가 없어서 null → 화면에는 아이디 대신 닉네임을 보여 준다 */
  login_id: string | null
  nickname: string
}

/** schemas.SignupRequest: POST /api/auth/signup 요청 본문 (비밀번호 확인 칸은 보내지 않음) */
export interface SignupRequest {
  /** 영어 소문자·숫자 4~20자 */
  login_id: string
  /** 8~64자, 앞뒤 공백도 그대로 */
  password: string
  /** 앞뒤 공백을 뺀 2~20자 */
  nickname: string
}

/** schemas.LoginRequest: POST /api/auth/login 요청 본문 */
export interface LoginRequest {
  login_id: string
  password: string
  /** 로그인 상태 유지 (선택, 기본 false. true면 14일) */
  remember?: boolean
}

/** schemas.MeResponse: GET /api/auth/me 응답 (로그인 안 했으면 user 가 null) */
export interface MeResponse {
  user: User | null
}

/** schemas.BookshelfBook: 내 책장의 책 한 권 (목록 한 줄 = 담기 성공 응답) */
export interface BookshelfBook {
  isbn13: string
  title: string
  authors: string
  publisher: string
  /** 담은 시각 (UTC, 예: '2026-11-24T03:00:00Z') */
  added_at: string
}

/** schemas.BookshelfResponse: GET /api/bookshelf 응답 (최근에 담은 순) */
export interface BookshelfResponse {
  books: BookshelfBook[]
}

// ---------------------------------------------------------------------------
// 회원정보 수정 · 탈퇴 L7 (backend/app/schemas.py 의 L7 구역과 1:1). 회원 번호 칸은 없음 (쿠키의 회원만)
// ---------------------------------------------------------------------------

/** schemas.NicknameChangeRequest: PATCH /api/auth/me 요청 본문 (응답은 User) */
export interface NicknameChangeRequest {
  /** 앞뒤 공백을 뺀 2~20자 (가입과 같은 규칙) */
  nickname: string
}

/** schemas.PasswordChangeRequest: POST /api/auth/password 요청 본문 (아이디 회원만, 새 비밀번호 확인 칸은 보내지 않음) */
export interface PasswordChangeRequest {
  current_password: string
  /** 8~64자, 앞뒤 공백도 그대로 */
  new_password: string
}

/** schemas.WithdrawRequest: POST /api/auth/withdraw 요청 본문 (아이디 회원은 password, 구글 회원은 confirm_text) */
export interface WithdrawRequest {
  password?: string
  /** 구글 회원: "탈퇴" */
  confirm_text?: string
}

// ---------------------------------------------------------------------------
// 추천 반응 L11.2 (backend/app/schemas.py 의 L11.2 구역과 1:1). 회원 번호 칸은 없음 (쿠키의 회원만)
// ---------------------------------------------------------------------------

/** 반응 3가지: 별로예요 / 보통이에요 / 좋아요 */
export type Reaction = 'negative' | 'neutral' | 'positive'

/** schemas.FeedbackPutRequest: PUT /api/feedback/{isbn13} 요청 본문 */
export interface FeedbackPutRequest {
  reaction: Reaction
  /** 결과 화면에서 몇 번째로 보였는지 (1~5). 결과에서 연 상세가 아니면 null */
  displayed_rank: number | null
}

/** schemas.FeedbackResponse: GET · PUT /api/feedback/{isbn13} 응답 (반응이 없으면 reaction 이 null) */
export interface FeedbackResponse {
  isbn13: string
  reaction: Reaction | null
  displayed_rank: number | null
}

// ---------------------------------------------------------------------------
// 저장한 취향 L11.4 (backend/app/schemas.py 의 L11.4 구역과 1:1). 회원 번호 칸은 없음 (쿠키의 회원만)
//   PUT 본문은 아래 Preferences 모양 그대로 (묶음마다 0~3개 · 합계 1개 이상)
// ---------------------------------------------------------------------------

/** schemas.SavedPreferencesResponse: GET · PUT /api/saved-preferences 응답 */
export interface SavedPreferencesResponse {
  /** 저장한 취향 (지금 없는 버튼은 서버가 이미 뺌). 저장한 것이 없으면 null */
  preferences: Preferences | null
  /** 마지막으로 저장한 시각 (UTC, …Z). 없으면 null */
  updated_at: string | null
  /** 지금은 없는 버튼이라 빼고 돌려준 개수 (보통 0) */
  removed_count: number
}

// ---------------------------------------------------------------------------
// 구글 로그인 L2 (backend/app/schemas.py 맨 아래와 1:1)
// ---------------------------------------------------------------------------

/** schemas.GoogleEnabledResponse: GET /api/auth/google/enabled 응답 */
export interface GoogleEnabledResponse {
  /** backend/.env 에 구글 설정 3개가 모두 있으면 true */
  enabled: boolean
}

// ---------------------------------------------------------------------------
// 추가 질문 · 취향 설문 L3 (backend/app/schemas.py 의 L3 구역과 1:1)
// ---------------------------------------------------------------------------

/** 추가 질문 id (schemas.ClarifyAnswer.question_id) */
export type ClarifyQuestionId = 'mood' | 'theme'

/** schemas.ClarifyAnswer: 추가 질문에 대한 답 하나 */
export interface ClarifyAnswer {
  question_id: ClarifyQuestionId
  /** 고른 선택지 ID (그 질문의 선택지 안의 값만, 중복 금지. L8: mood = 스토리 버튼 예 SB07, theme = 소재 버튼 예 MB02) */
  choices: string[]
  /** 직접 입력 (앞뒤 공백을 뺀 1~100자, 없으면 null) */
  text: string | null
  /** "잘 모르겠어요 / 상관없어요" → true (choices 비고 text null) */
  skipped: boolean
}

/** 설문 묶음 이름 (schemas.Preferences 의 칸 이름, L5: 언어권 · 형식 삭제, story_types → genres) */
export type PreferenceKey = 'genres' | 'moods' | 'topics'

/** schemas.Preferences: 취향 설문에서 고른 값 (묶음마다 0~3개, 순서 = 순위인 것은 genres 만)
 *  L8: 모두 버튼 ID — genres = 장르 GB01~07, moods = 스토리 SB01~11, topics = 소재 MB01~12 (칸 이름은 그대로) */
export type Preferences = Record<PreferenceKey, string[]>

/** schemas.ClarifyRequest: POST /api/preferences/clarify 요청 본문 */
export interface ClarifyRequest {
  query: string
  answers: ClarifyAnswer[]
}

/** schemas.ClarifyQuestion: 다음에 물을 질문 */
export interface ClarifyQuestion {
  id: ClarifyQuestionId
  text: string
  /** 선택지 ID (L6). 화면에는 constants/preferences.ts 의 labelOf 로 글자를 보여 준다 */
  options: string[]
  multiple: boolean
}

/** schemas.ClarifyResponse: POST /api/preferences/clarify 응답 */
export interface ClarifyResponse {
  needs_clarification: boolean
  /** 지금까지 받은 답 수 */
  asked: number
  /** 최대 질문 수 (2) */
  max_questions: number
  /** 다음 질문 (needs_clarification=false 면 null) */
  question: ClarifyQuestion | null
}
