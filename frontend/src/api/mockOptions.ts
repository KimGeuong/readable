// [가짜 API 전용] 상태 화면을 직접 확인하기 위한 "일부러 느리게 / 일부러 실패" 설정
//
// 사용법: 개발 서버 주소 뒤에 붙인다 (지우면 꺼짐)
//   http://localhost:5173/?mock_delay=5000        → 모든 응답을 5초 늦게 (로딩 화면 확인)
//   http://localhost:5173/?mock_fail=network      → 서버 연결 실패 흉내 (추천·상세 모두)
//   http://localhost:5173/?mock_fail=server       → 서버 오류(500) 흉내 (추천·상세 모두)
//   http://localhost:5173/?mock_fail=validation   → 입력 형식 오류(422) 흉내 (추천만)
//   http://localhost:5173/?mock_fail=not_found    → 책 없음(404) 흉내 (상세만)
//   http://localhost:5173/?mock_fail=timeout      → 시간 초과 흉내 (추천만, 10초를 기다리지 않고 바로. L3)
//   같이 쓰기: ?mock_delay=3000&mock_fail=network
//   L10 대출 상태만 바꾸기 (추천 결과는 그대로):
//   http://localhost:5173/?mock_loan=unknown → 모든 책 "상태 확인 불가"
//   http://localhost:5173/?mock_loan=stale   → 모든 책 "이전 조회" 값
//   http://localhost:5173/?mock_loan=fail    → 대출 조회만 실패 (결과 카드는 그대로 보여야 함)
//   http://localhost:5173/?mock_loan=slow    → 대출 조회만 3초 더 늦게 ("대출 상태 확인 중…" 확인)
//   (?mock_fail=network·server 는 지금처럼 모든 요청을 실패시키므로 대출 조회도 실패)
//   L11.1 같은 취향으로 다른 책 보기 ([샘플] 3권만으로는 다시 볼 책이 없어서):
//   http://localhost:5173/?mock_more=few     → 후보 12권 ([샘플] 더 보기용 책 9권 추가) → 5 · 5 · 2 · 끝 (후보 부족)
//   http://localhost:5173/?mock_more=many    → 후보 25권 (22권 추가) → 5 · 5 · 5 · 5 · 끝 (3번 다 씀, 후보는 남음)
//   http://localhost:5173/?mock_more=expired → 후보 12권 + "다른 책 보기"는 늘 기억 없음(404) 흉내
//   L11.2 추천 반응만 바꾸기 (상세 화면 · ♡ 는 그대로):
//   http://localhost:5173/?mock_feedback=fail      → 반응 저장 · 취소만 실패 (서버 오류 흉내 → 눌린 모양 그대로 + 알림)
//   http://localhost:5173/?mock_feedback=load_fail → 상세가 뜰 때 내 반응 불러오기만 실패 (버튼은 "고른 것 없음")
//   http://localhost:5173/?mock_feedback=slow      → 반응 저장 · 취소만 2초 더 늦게 (보내는 동안 버튼 잠금 확인)
//   L11.4 저장한 취향만 바꾸기 (취향 모달의 "내 취향" 줄, 나머지는 그대로):
//   http://localhost:5173/?mock_taste=fail      → 저장 · 지우기만 실패 (상태 줄 그대로 + 실패 안내)
//   http://localhost:5173/?mock_taste=load_fail → 모달을 열 때 저장한 취향 확인만 실패 (불러오기 · 지우기 꺼짐, 저장은 됨)
//   http://localhost:5173/?mock_taste=slow      → 확인 · 저장 · 지우기 모두 2초 더 늦게 (보내는 동안 잠금 확인)
//   http://localhost:5173/?mock_taste=stale     → 저장값에 지금은 없는 버튼 2개가 섞인 것처럼 (빼고 불러오기 · 개수 안내 확인)
//   L3: 추가 질문 판단(clarify)은 network·server 에서만 실패하고, validation·timeout 은 추천에만 (결정기록 11/25 L3 Q1)
//       mock_delay 는 clarify 를 포함한 모든 요청에 (Q2)
//
// ⚠️ 개발 서버(npm run dev)에서만 동작한다. 빌드한 배포 파일(npm run build)에서는 항상 꺼져 있다.

import type { ApiErrorKind } from './errors.ts'

export const DEFAULT_DELAY_MS = 400
const MAX_DELAY_MS = 30_000

export type MockOperation =
  | 'recommend'
  | 'getBook'
  | 'getLibraries'
  // 로그인 L1에서 추가: ?mock_fail=network·server 는 이 요청들도 실패시킨다 (규칙은 그대로)
  | 'signup'
  | 'login'
  | 'logout'
  | 'getMe'
  | 'getBookshelf'
  | 'addToBookshelf'
  | 'removeFromBookshelf'
  // L3에서 추가: 추가 질문 판단
  | 'clarify'
  // L7에서 추가: 회원정보 수정 · 탈퇴 (?mock_fail=network·server 만 적용, 규칙은 그대로)
  | 'changeNickname'
  | 'changePassword'
  | 'withdraw'
  // L10에서 추가: 대출 상태 조회 (?mock_fail=network·server 만 적용, 규칙은 그대로)
  | 'getAvailability'
  // L11.1에서 추가: 같은 취향으로 다른 책 보기 (?mock_fail=network·server 만 적용, 규칙은 그대로)
  | 'recommendMore'
  // L11.2에서 추가: 추천 반응 (?mock_fail=network·server 만 적용, 규칙은 그대로. 반응만 바꾸려면 ?mock_feedback)
  | 'getFeedback'
  | 'putFeedback'
  | 'deleteFeedback'
  // L11.4에서 추가: 저장한 취향 (?mock_fail=network·server 만 적용, 규칙은 그대로. 이것만 바꾸려면 ?mock_taste)
  | 'getSavedPreferences'
  | 'putSavedPreferences'
  | 'deleteSavedPreferences'

/** ?mock_fail 로 고를 수 있는 실패 종류 (기존 4종 + L3 timeout. 로그인 L1의 3종은 넣지 않음) */
export type MockFailKind = Extract<ApiErrorKind, 'network' | 'server' | 'validation' | 'not_found' | 'timeout'>

/** L10: ?mock_loan 으로 고를 수 있는 대출 조회 모양 */
export type MockLoanKind = 'unknown' | 'stale' | 'fail' | 'slow'

/** L11.1: ?mock_more 로 고를 수 있는 후보 수 · 기억 없음 */
export type MockMoreKind = 'few' | 'many' | 'expired'

/** L11.2: ?mock_feedback 으로 고를 수 있는 반응 요청 모양 */
export type MockFeedbackKind = 'fail' | 'load_fail' | 'slow'

/** L11.4: ?mock_taste 로 고를 수 있는 저장한 취향 요청 모양 */
export type MockTasteKind = 'fail' | 'load_fail' | 'slow' | 'stale'

export interface MockOptions {
  delayMs: number
  fail: MockFailKind | null
  /** L10: 대출 조회만 바꾸기 (없으면 null = 기본 가짜 상태) */
  loan: MockLoanKind | null
  /** L11.1: 더 보기용 [샘플] 책 추가 · 기억 없음 (없으면 null = [샘플] 3권 그대로) */
  more: MockMoreKind | null
  /** L11.2: 반응 요청만 바꾸기 (없으면 null = 정상) */
  feedback: MockFeedbackKind | null
  /** L11.4: 저장한 취향 요청만 바꾸기 (없으면 null = 정상) */
  taste: MockTasteKind | null
}

const FAIL_KINDS: MockFailKind[] = ['network', 'server', 'validation', 'not_found', 'timeout']
const LOAN_KINDS: MockLoanKind[] = ['unknown', 'stale', 'fail', 'slow']
const MORE_KINDS: MockMoreKind[] = ['few', 'many', 'expired']
const FEEDBACK_KINDS: MockFeedbackKind[] = ['fail', 'load_fail', 'slow']
const TASTE_KINDS: MockTasteKind[] = ['fail', 'load_fail', 'slow', 'stale']

/** 주소의 ?뒤 부분(예: '?mock_fail=network')을 읽어 설정으로 바꾼다 */
export function parseMockOptions(search: string): MockOptions {
  const params = new URLSearchParams(search)

  const rawDelay = params.get('mock_delay')
  const delay = rawDelay === null ? NaN : Number(rawDelay)
  const delayMs = Number.isFinite(delay) && delay >= 0 ? Math.min(delay, MAX_DELAY_MS) : DEFAULT_DELAY_MS

  const rawFail = params.get('mock_fail')
  const fail = FAIL_KINDS.find((k) => k === rawFail) ?? null

  const rawLoan = params.get('mock_loan')
  const loan = LOAN_KINDS.find((k) => k === rawLoan) ?? null

  const rawMore = params.get('mock_more')
  const more = MORE_KINDS.find((k) => k === rawMore) ?? null

  const rawFeedback = params.get('mock_feedback')
  const feedback = FEEDBACK_KINDS.find((k) => k === rawFeedback) ?? null

  const rawTaste = params.get('mock_taste')
  const taste = TASTE_KINDS.find((k) => k === rawTaste) ?? null

  return { delayMs, fail, loan, more, feedback, taste }
}

/** 이 요청(operation)을 일부러 실패시킬지. 실패시킬 종류를 돌려주고, 아니면 null */
export function failureFor(operation: MockOperation, fail: MockFailKind | null): MockFailKind | null {
  switch (fail) {
    case 'network':
    case 'server':
      return fail // 모든 요청 실패
    case 'validation':
    case 'timeout': // L3: 시간 초과도 추천 요청에서만 (질문 단계는 지나가야 "다시 시도해도 답 유지"를 확인할 수 있음)
      return operation === 'recommend' ? fail : null // 422·시간 초과는 추천 요청에서만
    case 'not_found':
      return operation === 'getBook' ? fail : null // 404는 책 상세에서만
    default:
      return null
  }
}

/** 지금 적용할 설정 (개발 서버가 아니면 항상 기본값) */
export function currentMockOptions(): MockOptions {
  const isDev = import.meta.env?.DEV ?? false
  if (!isDev || typeof window === 'undefined') {
    return { delayMs: DEFAULT_DELAY_MS, fail: null, loan: null, more: null, feedback: null, taste: null }
  }
  return parseMockOptions(window.location.search)
}
