// [실제 API] axios로 백엔드(FastAPI)를 부른다.
// 가짜 API(mock.ts)와 함수 이름·모양이 같고, 실패하면 똑같이 ApiError 를 던진다.
//   → 화면(R3의 오류 화면 포함)은 어느 쪽이 연결돼 있는지 몰라도 된다.
//
// axios: 브라우저에서 서버로 HTTP 요청을 보내는 라이브러리 (JSON 변환, 시간 제한, 에러 구분이 편함)
import axios, { type AxiosInstance } from 'axios'
import type {
  AvailabilityItem,
  AvailabilityResponse,
  BookDetail,
  BookshelfBook,
  BookshelfResponse,
  ClarifyRequest,
  ClarifyResponse,
  FeedbackPutRequest,
  FeedbackResponse,
  GoogleEnabledResponse,
  Library,
  LoginRequest,
  MeResponse,
  NicknameChangeRequest,
  PasswordChangeRequest,
  Preferences,
  RecommendMoreRequest,
  RecommendRequest,
  RecommendResponse,
  SavedPreferencesResponse,
  SignupRequest,
  User,
  WithdrawRequest,
} from '../types/api.ts'
import { ApiError } from './errors.ts'

/** L11.4: 저장한 취향 응답 모양 검사 (preferences 는 객체나 null, removed_count 는 숫자) */
function isSavedPreferencesResponse(data: unknown): data is SavedPreferencesResponse {
  if (typeof data !== 'object' || data === null) return false
  const { preferences, removed_count } = data as Record<string, unknown>
  return (preferences === null || (typeof preferences === 'object' && !Array.isArray(preferences))) && typeof removed_count === 'number'
}

/** 요청 시간 제한: 10초 안에 응답이 없으면 포기하고 '시간 초과'(timeout)로 처리 (L2까지는 '연결 실패') */
export const REQUEST_TIMEOUT_MS = 10_000

/** axios 가 시간 초과 때 붙이는 코드 (ECONNABORTED: 기본, ETIMEDOUT: transitional.clarifyTimeoutError 설정 때) */
const TIMEOUT_CODES = new Set(['ECONNABORTED', 'ETIMEDOUT'])

/** axios 에러 → 우리 ApiError 종류로 바꾸기 */
export function toApiError(error: unknown): ApiError {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status
    if (status === undefined) {
      // L3: 시간 초과만 따로 (화면에 "시간이 너무 오래 걸렸어요")
      if (error.code && TIMEOUT_CODES.has(error.code)) return new ApiError('timeout', null, error.message)
      // 응답 자체를 못 받음: 서버 꺼짐, 인터넷 끊김, CORS 거절 등
      return new ApiError('network', null, error.message)
    }
    if (status === 404) return new ApiError('not_found', status, error.message)
    if (status === 422) return new ApiError('validation', status, error.message)
    // 로그인 L1에서 추가
    if (status === 401) return new ApiError('unauthorized', status, error.message)
    if (status === 409) return new ApiError('conflict', status, error.message)
    if (status === 429) return new ApiError('too_many', status, error.message)
    // L7에서 추가: 현재 비밀번호 틀림 · 탈퇴 확인 틀림 (401이 아니라서 로그아웃으로 처리하지 않음)
    if (status === 400) return new ApiError('bad_request', status, error.message)
    return new ApiError('server', status, error.message) // 500번대, 그 밖의 상태 코드
  }
  if (error instanceof ApiError) return error
  return new ApiError('server', null, String(error))
}

/** 응답 모양이 예상과 다르면 (예: HTML 오류 페이지) 서버 오류로 처리 */
function expect(ok: boolean, what: string): void {
  if (!ok) throw new ApiError('server', null, `예상과 다른 응답 형식: ${what}`)
}

/** 백엔드 주소를 받아 API 함수 묶음을 만든다 (테스트에서 다른 주소로도 만들 수 있게) */
export function createHttpApi(baseURL: string, timeout: number = REQUEST_TIMEOUT_MS) {
  const client: AxiosInstance = axios.create({
    baseURL,
    timeout,
    headers: { 'Content-Type': 'application/json' },
  })

  /** 요청을 보내고, 실패하면 ApiError 로 바꿔서 던진다 */
  async function call<T>(send: () => Promise<{ data: T }>): Promise<T> {
    try {
      const res = await send()
      return res.data
    } catch (error) {
      throw toApiError(error)
    }
  }

  return {
    /** POST /api/recommend */
    async recommend(req: RecommendRequest): Promise<RecommendResponse> {
      const data = await call(() => client.post<RecommendResponse>('/api/recommend', req))
      expect(Array.isArray(data?.books), 'recommend.books')
      return data
    },

    /** L11.1: POST /api/recommend/more → 같은 취향으로 다음 책들
     *  기억이 없으면(시간 지남 · 서버 재시작 · 다 씀) 404 → ApiError('not_found') → 화면은 "처음부터 다시 검색" 안내 */
    async recommendMore(searchId: string): Promise<RecommendResponse> {
      const body: RecommendMoreRequest = { search_id: searchId }
      const data = await call(() => client.post<RecommendResponse>('/api/recommend/more', body))
      expect(Array.isArray(data?.books), 'recommendMore.books')
      return data
    },

    /** GET /api/books/{isbn13} (없으면 ApiError('not_found')) */
    async getBook(isbn13: string): Promise<BookDetail> {
      // encodeURIComponent: 주소에 특수문자가 들어가도 안전하게
      const data = await call(() => client.get<BookDetail>(`/api/books/${encodeURIComponent(isbn13)}`))
      expect(typeof data?.isbn13 === 'string' && Array.isArray(data?.holdings), 'book')
      return data
    },

    /** GET /api/libraries */
    async getLibraries(): Promise<Library[]> {
      const data = await call(() => client.get<Library[]>('/api/libraries'))
      expect(Array.isArray(data), 'libraries')
      return data
    },

    /** L10: GET /api/availability?isbn13=a,b,… (1~5개) → 책마다 대출 상태
     *  결과 화면이 추천을 받은 "뒤에" 따로 부른다. 실패하면 ApiError (화면은 모두 "상태 확인 불가"로 처리) */
    async getAvailability(isbns: string[]): Promise<AvailabilityItem[]> {
      const data = await call(() =>
        client.get<AvailabilityResponse>('/api/availability', { params: { isbn13: isbns.join(',') } }),
      )
      expect(Array.isArray(data?.items), 'availability.items')
      return data.items
    },

    // ---------- 로그인 L1 ----------
    // 쿠키는 브라우저가 알아서 붙인다 (같은 주소라서 따로 설정할 것이 없음).
    // ⚠️ 비밀번호를 콘솔에 남기지 않는다: 실패해도 ApiError 에는 상태 코드와 axios 문장만 들어간다.

    /** POST /api/auth/signup (성공하면 바로 로그인. 409 → conflict, 422 → validation) */
    async signup(req: SignupRequest): Promise<User> {
      const data = await call(() => client.post<User>('/api/auth/signup', req))
      expect(typeof data?.login_id === 'string', 'signup')
      return data
    },

    /** POST /api/auth/login (401 → unauthorized, 429 → too_many) */
    async login(req: LoginRequest): Promise<User> {
      const data = await call(() => client.post<User>('/api/auth/login', req))
      expect(typeof data?.login_id === 'string', 'login')
      return data
    },

    /** POST /api/auth/logout (로그인 안 했어도 성공) */
    async logout(): Promise<void> {
      await call(() => client.post('/api/auth/logout'))
    },

    /** GET /api/auth/me → 로그인했으면 User, 아니면 null */
    async getMe(): Promise<User | null> {
      const data = await call(() => client.get<MeResponse>('/api/auth/me'))
      expect(data !== null && typeof data === 'object' && 'user' in data, 'me')
      return data.user
    },

    /** GET /api/bookshelf (401 → unauthorized) */
    async getBookshelf(): Promise<BookshelfResponse> {
      const data = await call(() => client.get<BookshelfResponse>('/api/bookshelf'))
      expect(Array.isArray(data?.books), 'bookshelf.books')
      return data
    },

    /** POST /api/bookshelf → 담은 책 한 권 (새로 담음·이미 있음 모두 성공. 404 → not_found, 409 → conflict) */
    async addToBookshelf(isbn13: string): Promise<BookshelfBook> {
      const data = await call(() => client.post<BookshelfBook>('/api/bookshelf', { isbn13 }))
      expect(typeof data?.isbn13 === 'string', 'bookshelf.add')
      return data
    },

    /** DELETE /api/bookshelf/{isbn13} (담겨 있지 않아도 성공) */
    async removeFromBookshelf(isbn13: string): Promise<void> {
      await call(() => client.delete(`/api/bookshelf/${encodeURIComponent(isbn13)}`))
    },

    // ---------- 구글 로그인 L2 ----------

    /** GET /api/auth/google/enabled → 구글 버튼을 보일지
     *
     * 화면과 API가 "같은 주소"(VITE_API_BASE_URL=/)일 때만 true 를 믿는다.
     * 다른 주소(http://127.0.0.1:8000 등)로 직접 부르면, 서버가 주는 임시 쿠키가 그 주소에 붙고
     * 구글은 화면 주소(localhost:5173)로 돌려보내서 반드시 실패한다 → 동작하지 않는 버튼을 보이지 않게 false.
     */
    async getGoogleEnabled(): Promise<boolean> {
      if (baseURL !== '') return false
      const data = await call(() => client.get<GoogleEnabledResponse>('/api/auth/google/enabled'))
      expect(typeof data?.enabled === 'boolean', 'google.enabled')
      return data.enabled
    },

    /** 구글 로그인 시작 주소 (axios 로 부르지 않고, 브라우저가 이 주소로 "이동"한다) */
    googleStartUrl(remember: boolean): string {
      return `${baseURL}/api/auth/google/start?remember=${remember ? '1' : '0'}`
    },

    // ---------- 추가 질문 L3 ----------

    /** POST /api/preferences/clarify → 추가 질문을 할지 (로그인·쿠키 필요 없음) */
    async clarify(req: ClarifyRequest): Promise<ClarifyResponse> {
      const data = await call(() => client.post<ClarifyResponse>('/api/preferences/clarify', req))
      expect(
        typeof data?.needs_clarification === 'boolean' &&
          typeof data.asked === 'number' &&
          (data.question === null || (typeof data.question?.id === 'string' && Array.isArray(data.question.options))),
        'clarify',
      )
      return data
    },

    // ---------- 회원정보 수정 · 탈퇴 L7 ----------
    // ⚠️ 비밀번호를 콘솔에 남기지 않는다 (실패해도 ApiError 에는 상태 코드와 axios 문장만)

    /** PATCH /api/auth/me → 바뀐 내 정보 (422 → validation, 401 → unauthorized) */
    async changeNickname(req: NicknameChangeRequest): Promise<User> {
      const data = await call(() => client.patch<User>('/api/auth/me', req))
      // 구글 회원은 login_id 가 null
      expect(typeof data?.nickname === 'string' && (typeof data.login_id === 'string' || data.login_id === null), 'me.patch')
      return data
    },

    /** POST /api/auth/password (400 → bad_request, 429 → too_many, 422 → validation). 성공하면 서버가 새 세션 쿠키를 줌 */
    async changePassword(req: PasswordChangeRequest): Promise<void> {
      await call(() => client.post('/api/auth/password', req))
    },

    /** POST /api/auth/withdraw (400 → bad_request, 429 → too_many). 성공하면 서버가 쿠키를 지움 */
    async withdraw(req: WithdrawRequest): Promise<void> {
      await call(() => client.post('/api/auth/withdraw', req))
    },

    // ---------- 추천 반응 L11.2 (회원 전용: 로그인 안 했으면 401 → unauthorized) ----------

    /** GET /api/feedback/{isbn13} → 이 책의 내 반응 (없으면 reaction 이 null. 없는 책 404 → not_found) */
    async getFeedback(isbn13: string): Promise<FeedbackResponse> {
      const data = await call(() => client.get<FeedbackResponse>(`/api/feedback/${encodeURIComponent(isbn13)}`))
      expect(typeof data?.isbn13 === 'string' && 'reaction' in data, 'feedback.get')
      return data
    },

    /** PUT /api/feedback/{isbn13} → 저장 · 바꿈 (같은 요청을 두 번 보내도 결과가 같음) */
    async putFeedback(isbn13: string, req: FeedbackPutRequest): Promise<FeedbackResponse> {
      const data = await call(() => client.put<FeedbackResponse>(`/api/feedback/${encodeURIComponent(isbn13)}`, req))
      expect(typeof data?.isbn13 === 'string' && typeof data.reaction === 'string', 'feedback.put')
      return data
    },

    /** DELETE /api/feedback/{isbn13} → 취소 (반응이 없어도 성공) */
    async deleteFeedback(isbn13: string): Promise<void> {
      await call(() => client.delete(`/api/feedback/${encodeURIComponent(isbn13)}`))
    },

    // ---------- 저장한 취향 L11.4 (회원 전용: 로그인 안 했으면 401 → unauthorized) ----------

    /** GET /api/saved-preferences → 내가 저장한 취향 (없으면 preferences 가 null) */
    async getSavedPreferences(): Promise<SavedPreferencesResponse> {
      const data = await call(() => client.get<SavedPreferencesResponse>('/api/saved-preferences'))
      expect(isSavedPreferencesResponse(data), 'savedPreferences.get')
      return data
    },

    /** PUT /api/saved-preferences → 저장 · 덮어쓰기 (0개 · 없는 버튼 · 4개 · 중복은 422 → validation) */
    async putSavedPreferences(preferences: Preferences): Promise<SavedPreferencesResponse> {
      const data = await call(() => client.put<SavedPreferencesResponse>('/api/saved-preferences', preferences))
      expect(isSavedPreferencesResponse(data) && data.preferences !== null, 'savedPreferences.put')
      return data
    },

    /** DELETE /api/saved-preferences → 지우기 (저장한 것이 없어도 성공) */
    async deleteSavedPreferences(): Promise<void> {
      await call(() => client.delete('/api/saved-preferences'))
    },
  }
}
