// 앱 전체: "지금 어떤 화면인지"와 "누가 로그인했는지"를 기억하고, 화면을 바꿔 끼운다
//
//   검색(search) ──추천 받기──▶ 결과(results) ──카드 클릭──▶ 상세(detail)
//        ▲                         │  ▲                          │
//        └────── 다시 검색 ─────────┘  └────── 결과로 돌아가기 ────┘
//
//   로그인 L1: 머리말에서 언제든
//     로그인(login) ⇄ 회원가입(signup)  → 성공하면 들어오기 전 화면(back)으로 돌아감
//     내 책장(bookshelf) ──상세 보기──▶ 상세(detail) ──내 책장으로 돌아가기──▶ 내 책장
//   ♡ 내 책장 버튼 (결과 카드 · 상세)
//     로그인 후: 누르면 담기 / 다시 누르면 빼기
//     로그인 전: "내 책장에 담으려면 로그인이 필요해요" → 로그인·가입에 성공하면 그 책을 이어서 담고 원래 화면으로
//
//   구글 로그인 L2: 로그인·회원가입 화면의 "구글로 계속하기" (서버 설정이 있을 때만)
//     떠나기 직전: sessionStorage 에 {돌아갈 화면 이름, 담으려던 책 번호, (L3) 결과 화면이면 검색 내용} 저장 (utils/googleReturn.ts)
//     돌아온 뒤 (/?google=ok|failed): 주소의 google= 은 바로 지우고
//       ok     → 로그인 상태 반영 + "구글로 로그인했어요".
//                L3 (7단계, 작업지시서 3-7): 결과·상세에서 갔으면 결과 화면으로 가서 다시 추천 요청 + 담으려던 책이 있으면 담고 안내
//                그 밖(검색·내 책장, 내 책장에서 연 상세)은 L2 그대로: 담으려던 책이 있으면 담고 내 책장으로
//       failed → 로그인 화면 + "구글 로그인에 실패했어요. 다시 시도해 주세요." (저장한 값은 지움)
//                로그인에 성공하면 돌아갈 곳은 위와 같은 규칙 (결과 화면이면 다시 요청, 책은 담지 않음)
//     저장 값이 규칙에 안 맞으면 통째로 버림 → 검색 화면
//
//   내 정보 L3 (7단계): 머리말 "○○님" → 내 정보(myinfo). 로그인 안 했으면 로그인 → 성공하면 내 정보
//
//   추가 질문 L3 (5단계): 검색 → 추가 질문(clarify) → 결과
//     검색 화면의 "책 추천받기" → 추가 질문 화면(서버가 질문할지 판단) → 질문이 없거나 끝나면 결과 화면
//     첫 질문에서 "이전" → 검색 화면 (문장 유지). 답은 결과 요청(answers)에만 쓰고 저장하지 않는다
//   취향 모달 L6-2 (작업지시서 0-1 · 0-2 · 0-3): L3 의 설문 화면(survey) 대신 홈 위 취향 모달 (components/PreferenceModal.tsx)
//     여는 곳: 검색 상자 안 "취향 선택" · 결과의 "취향 다시 고르기" (홈이 아니면 홈으로 온 뒤 열기)
//       (D1 의 메뉴 탭 "나의 취향"은 D3 에서 없앰 — 같은 모달을 검색 상자 버튼으로 연다)
//     "취향 적용하기"를 눌러야 appliedPrefs 가 바뀐다 (× · Esc · 바깥 클릭은 취소). 검색 상자 안 태그 × 로 하나씩 빼기
//     고른 것(appliedPrefs)은 앱이 켜져 있는 동안만 기억 (새로고침하면 사라짐, 저장하지 않음)
//     "책 추천받기" (3단계, 김경 결정 11/30: 요청 규칙까지 3단계에서)
//       문장만      → 추가 질문 화면 (지금과 같음)
//       취향만      → 질문 없이 바로 결과 (preferences 만, 분위기 · 주제는 ID)
//       문장 + 취향 → 질문 없이 바로 결과 (둘 다 보냄)
//     마지막으로 보낸 요청(lastRequest)으로 검색 상자 문장을 다시 채운다 → 문장 없이 보냈으면 빈 칸 (결정기록 L6-2 ⑧)
//
//   D1 (디자인 시안 v12): 메뉴 탭 (components/SiteTabs.tsx). 화면 글자 "내 책장" → "내 서재" (코드 이름 bookshelf 는 그대로)
//   D3 (PM 12/03): 탭 4개 → 2개, 머리말 가운데로 (로고 · 탭 · 회원 메뉴가 한 줄)
//     책 찾기 → 검색 홈 · 나만의 도서관 (+ 권수 배지) → 내 서재
//     "나의 취향" · "추천도서" 탭은 없앰 (김경 결정 12/03). 마지막 결과 다시 보기는 결과 → 상세 → "결과로 돌아가기"로만
//
//   L11.3 최근 본 책 (utils/recentBooks.ts, 브라우저 localStorage 에 최대 5권)
//     기록: 상세가 책 정보를 받았을 때 (결과 · 내 서재 어디서 열었든. 없는 책은 기록 안 됨)
//     지움: 로그아웃 성공 · 탈퇴 성공 · 세션 끝남(401) — 같은 PC 를 여러 사람이 쓰는 경우 (김경 결정 12/03)
//     3단계: 오른쪽 아래 둥근 버튼 + 목록 팝업 (components/RecentBooks.tsx). 저장소를 못 쓰면 버튼 없음
//       항목 → 상세(from='recent', 추천 이유 · 순위 없음) ──이전 화면으로 돌아가기──▶ 팝업을 연 화면
//       다른 탭에서 바뀌면(storage 이벤트) 권수도 맞춘다
//
// 결과·상세 화면 안에서는 로딩 / 결과 없음 / 실패 상태를 각자 보여준다 (components/status/)
// 화면 배치: [가짜 모드 안내 띠] → 머리말(SiteHeader: 로고 · 메뉴 탭 · 회원 메뉴) → [알림] → 본문(main) → 꼬리말(SiteFooter)
//   D4 (PM 12/04): 로그인 · 회원가입 화면만 머리말 없음 (화면 안 로고 버튼으로 처음 화면에 감). 내 정보는 머리말 그대로
// 로그인하지 않아도 검색 → 결과 → 상세는 전과 똑같이 동작한다.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { countSelected, emptyPreferences } from './constants/preferences.ts'
import {
  addToBookshelf,
  ApiError,
  getBookshelf,
  getGoogleEnabled,
  getMe,
  logout,
  removeFromBookshelf,
} from './api/index.ts'
import { LoginRequired } from './components/LoginRequired.tsx'
import { PreferenceModal } from './components/PreferenceModal.tsx'
import { SiteFooter } from './components/SiteFooter.tsx'
import { SiteHeader, type HeaderPlace } from './components/SiteHeader.tsx'
import type { TabPlace } from './components/SiteTabs.tsx'
import { API_MODE } from './config.ts'
import { BookDetailPage } from './pages/BookDetailPage.tsx'
import { BookshelfPage } from './pages/BookshelfPage.tsx'
import { ClarifyPage } from './pages/ClarifyPage.tsx'
import { LoginPage } from './pages/LoginPage.tsx'
import { MyInfoPage } from './pages/MyInfoPage.tsx'
import { ResultsPage, type ResultsRound } from './pages/ResultsPage.tsx'
import { SearchPage } from './pages/SearchPage.tsx'
import { SignupPage } from './pages/SignupPage.tsx'
import type { BookshelfBook, PreferenceKey, Preferences, RecommendRequest, User } from './types/api.ts'
import {
  clearGoogleReturn,
  readGoogleResult,
  readGoogleReturn,
  removeGoogleResultFromUrl,
  saveGoogleReturn,
  toGoogleReturnRequest,
  toRecommendRequest,
  type GoogleResult,
  type GoogleReturn,
} from './utils/googleReturn.ts'
import { togglePreference } from './utils/preferenceRules.ts'
import {
  addRecentBook,
  clearRecentBooks,
  isRecentStorageAvailable,
  readRecentBooks,
  RECENT_STORAGE_KEY,
  type RecentBook,
} from './utils/recentBooks.ts'
import { RecentBooks } from './components/RecentBooks.tsx'

/** 로그인·회원가입이 아닌 화면 (로그인에 성공하면 돌아갈 곳) */
type MainScreen =
  | { name: 'search' }
  // L3: 추가 질문. base = 검색 화면에서 만든 요청 (답은 화면 안에서 모아 결과로 넘김)
  | { name: 'clarify'; base: RecommendRequest }
  // (L3 의 취향 설문 화면 'survey' 는 L6-2 3단계에서 없앰 → 홈 위 취향 모달)
  // L11.1: round = "같은 취향으로 다른 책 보기"로 2번째 이상을 보던 중이면 그 회차 (상세에서 돌아와도 그대로, 다시 요청 안 함)
  | { name: 'results'; request: RecommendRequest; round?: ResultsRound | null }
  // reason: 결과 카드에서 넘겨받은 추천 이유 (상세 API에는 없어서 결과 화면에서 같이 가져온다)
  // request: 결과 화면에서 왔으면 그 검색, 내 책장에서 왔으면 null (돌아갈 곳이 내 책장)
  // round (L11.1): 결과 화면의 2번째 이상 회차에서 왔으면 그 회차 (돌아갈 때 넘겨줌)
  // rank (L11.2): 결과 화면에서 몇 번째 카드였는지 (1~5, 반응 버튼이 함께 저장). 내 서재에서 왔으면 없음
  // back (L11.3): 최근 본 책 팝업에서 열었으면 그 팝업을 연 화면 (돌아갈 곳). 있으면 from='recent'
  | {
      name: 'detail'
      request: RecommendRequest | null
      isbn13: string
      reason: string
      round?: ResultsRound | null
      rank?: number | null
      back?: MainScreen | null
    }
  | { name: 'bookshelf' }
  // L3: 내 정보
  | { name: 'myinfo' }

/** 로그인·회원가입 화면: back = 성공하면 돌아갈 화면, pendingSave = 성공하면 이어서 담을 책 */
type AuthScreen = { name: 'login' | 'signup'; back: MainScreen; pendingSave: string | null }

/** 지금 보여줄 화면과, 그 화면에 필요한 정보 */
type Screen = MainScreen | AuthScreen

/** 화면 위 알림: info = 알려 주기(role=status), error = 실패(role=alert) */
type Notice = { text: string; tone: 'info' | 'error' }

/** 로그인·회원가입 화면인지 (TypeScript 에게 "그렇다면 AuthScreen" 이라고 알려 주는 판별 함수) */
function isAuthScreen(screen: Screen): screen is AuthScreen {
  return screen.name === 'login' || screen.name === 'signup'
}

/**
 * D4 (PM 12/04): 화면마다 본문(main)에 붙일 클래스 → CSS 가 이 이름을 보고 화면별 배경을 칠한다
 *   홈 = 본문 전체 하늘색 · 연보라 그라데이션 / 결과 · 나만의 도서관 = 위쪽만 연하늘 → 흰색
 *   PM 코드의 :has()(안에 이런 요소가 있는 상자 고르기) 대신 클래스: 화면 안 구조가 바뀌어도 배경이 조용히 깨지지 않게 (김경 결정 12/04)
 *   결과의 container-wide 는 D1 부터 있던 이름 그대로 (폭 1120)
 */
function mainClassOf(screen: Screen): string {
  switch (screen.name) {
    case 'search':
      return 'container container-home'
    case 'results':
      return 'container container-wide'
    case 'bookshelf':
      return 'container container-shelf'
    // D4 3단계: 로그인 · 회원가입 = 헤더 없는 흰 화면. 회원가입은 위 여백만 달라서 container-signup 을 하나 더
    //   (PM 코드는 입력칸 id #signup-login-id 로 구분 → 입력칸 이름이 바뀌어도 깨지지 않게 클래스로)
    case 'login':
      return 'container container-auth'
    case 'signup':
      return 'container container-auth container-signup'
    default:
      return 'container' // 추가 질문 · 상세 · 내 정보 등은 이번 범위 밖 → 지금 그대로
  }
}

/** 로그인·회원가입 화면이면 그 전에 있던 화면, 아니면 지금 화면 */
function mainOf(screen: Screen): MainScreen {
  return isAuthScreen(screen) ? screen.back : screen
}

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.kind === 'unauthorized'

// ---------- 구글 로그인 L2 ----------
const GOOGLE_FAILED_NOTICE: Notice = { text: '구글 로그인에 실패했어요. 다시 시도해 주세요.', tone: 'error' }

/**
 * 구글에서 돌아왔을 때 갈 화면
 *   L3 (7단계): 결과·상세에서 갔으면(검색 내용이 있음) 결과 화면 → 다시 추천 요청 (상세였어도 결과로: 상세의 추천 이유를 다시 만들 수 없어서)
 *   내 책장은 그대로, 그 밖은 검색 (L2 결정기록 11/25 Q3)
 */
function returnScreenOf(saved: GoogleReturn | null): MainScreen {
  if (saved?.request) return { name: 'results', request: toRecommendRequest(saved.request) }
  return saved?.screen === 'bookshelf' ? { name: 'bookshelf' } : { name: 'search' }
}

/** 처음 열 때의 구글 결과 (주소의 google= 과 저장해 둔 값). 읽기만 하고, 지우는 것은 useEffect 에서 */
interface GoogleArrival {
  result: GoogleResult | null
  saved: GoogleReturn | null
}

/** 담기·빼기 실패 → 알림 문장 (서버 문장을 그대로 쓰지 않음) */
function saveErrorText(error: unknown, adding: boolean): string {
  const kind = error instanceof ApiError ? error.kind : 'server'
  if (kind === 'conflict') return '내 서재는 최대 200권까지 담을 수 있어요. 다른 책을 빼고 다시 담아 주세요.'
  if (kind === 'not_found') return '책 정보를 찾을 수 없어서 담지 못했어요.'
  // L3: 시간 초과(timeout)가 따로 나뉘어도 담기·빼기 문장은 L2까지와 같게
  if (kind === 'network' || kind === 'timeout') return '서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.'
  return adding ? '내 서재에 담지 못했어요. 잠시 후 다시 시도해 주세요.' : '내 서재에서 빼지 못했어요. 잠시 후 다시 시도해 주세요.'
}

function App() {
  // 구글에서 돌아온 경우 (한 번만 읽음). failed 면 처음부터 로그인 화면 + 실패 안내
  const [googleArrival] = useState<GoogleArrival>(() => ({ result: readGoogleResult(), saved: readGoogleReturn() }))
  const [screen, setScreen] = useState<Screen>(() =>
    googleArrival.result === 'failed'
      ? { name: 'login', back: returnScreenOf(googleArrival.saved), pendingSave: null }
      : { name: 'search' },
  )
  // 마지막으로 보낸 요청 (다시 검색할 때 입력칸에 문장을 채워 두기)
  //   L3: 구글에서 돌아와 결과 화면을 다시 만들면, 그 검색 문장도 채워 둔다
  //   L6-2: 취향만 보낸 요청도 그대로 기억한다 (문장이 없으면 빈 칸, 결정기록 L6-2 ⑧)
  const [lastRequest, setLastRequest] = useState<RecommendRequest | null>(() => {
    const saved = googleArrival.saved?.request
    return saved ? toRecommendRequest(saved) : null
  })
  // 새 검색마다 1씩 증가 → 결과 화면을 새로 만들어(key) 이전 결과가 잠깐이라도 보이지 않게
  const [searchId, setSearchId] = useState(0)
  // L6-2: 적용한 취향 (L3 의 surveyPrefs. 취향 모달에서 "적용"한 값, 앱이 켜져 있는 동안만)
  //   구글에서 돌아와 결과 화면을 다시 만들면, 저장해 둔 취향을 검색 상자 태그에도 채운다 (결정기록 L6-2 ④)
  const [appliedPrefs, setAppliedPrefs] = useState<Preferences>(() => googleArrival.saved?.request?.preferences ?? emptyPreferences())
  // L6-2: 취향 모달이 열려 있는지 (열려 있을 때만 모달을 그림 → 열 때마다 적용된 값에서 새로 시작)
  const [prefsOpen, setPrefsOpen] = useState(false)
  // L6-2: 모달을 연 버튼 (닫히면 여기로 포커스를 돌려줌). 사라진 버튼이면 검색 상자 "취향 선택"으로
  const [prefsOpener, setPrefsOpener] = useState<HTMLElement | null>(null)
  const prefsButtonRef = useRef<HTMLButtonElement>(null)

  // ---------- 로그인 L1 ----------
  const [user, setUser] = useState<User | null>(null) // 로그인한 사람 (모르거나 안 했으면 null)
  const [shelfIsbns, setShelfIsbns] = useState<string[] | null>(null) // 내 책장에 담은 책 번호들 (모르면 null)
  const [savingIsbns, setSavingIsbns] = useState<ReadonlySet<string>>(new Set()) // 담기·빼기 요청 중인 책
  const [savePrompt, setSavePrompt] = useState<string | null>(null) // 로그인 전에 ♡를 누른 책 (안내 상자 표시 중)
  // L11.2: 로그인 전에 반응 버튼을 누름 (안내 상자 표시 중). ♡ 와 달리 로그인 뒤 이어서 저장하지 않으므로 책 번호는 필요 없음
  const [reactionPrompt, setReactionPrompt] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(() =>
    googleArrival.result === 'failed' ? GOOGLE_FAILED_NOTICE : null,
  ) // 화면 위 알림
  // 사용자가 직접 로그인·로그아웃했는지. 했다면, 늦게 도착한 처음의 "누가 로그인했나" 응답은 버린다
  const authChangedRef = useRef(false)
  // 구글 로그인 L2
  const [googleEnabled, setGoogleEnabled] = useState(false) // 구글 버튼을 보일지 (모르면 false = 안 보임)
  const googleHandledRef = useRef(false) // 구글 결과(ok)를 이미 처리했는지 (개발 모드에서 처음 요청이 두 번 가도 한 번만)
  // 아래 finishGoogleLogin 의 "가장 최근 것"을 들고 있는 손잡이.
  //   처음 한 번만 도는 useEffect 안에서 부르기 위해 사용 (함수를 의존 목록에 넣으면 그릴 때마다 effect 가 다시 돎)
  const finishGoogleLoginRef = useRef<(me: User | null) => Promise<void>>(async () => {})

  // ---------- 최근 본 책 L11.3 ----------
  const [recentEnabled] = useState(isRecentStorageAvailable) // 저장소를 쓸 수 있는지 (처음 한 번만 확인)
  const [recentBooks, setRecentBooks] = useState<RecentBook[]>(readRecentBooks) // 둥근 버튼 권수 · 팝업 목록

  // 다른 탭에서 목록이 바뀌면(storage 이벤트: 같은 사이트의 "다른" 탭이 저장소를 바꿨을 때 브라우저가 알려 줌) 다시 읽기
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === RECENT_STORAGE_KEY || e.key === null) setRecentBooks(readRecentBooks())
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  /** 최근 본 책 지우기: 저장소 + 화면 목록 (로그아웃 · 탈퇴 · 세션 끝남 · 팝업의 "모두 지우기") */
  const clearRecent = useCallback(() => {
    clearRecentBooks()
    setRecentBooks([])
  }, [])

  const savedIsbns = useMemo<ReadonlySet<string>>(() => new Set(shelfIsbns ?? []), [shelfIsbns])

  /** 화면 바꾸기 (알림·로그인 필요 안내는 지움) */
  function go(next: Screen) {
    setNotice(null)
    setSavePrompt(null)
    setReactionPrompt(false)
    setScreen(next)
  }

  /** L11.2: 로그인 전에 반응 버튼을 누름 → 반응 안내 상자 (♡ 안내 상자는 닫아서 하나만 보이게) */
  const showReactionPrompt = useCallback(() => {
    setSavePrompt(null)
    setReactionPrompt(true)
  }, [])

  /** L11.2: 반응 저장 · 취소 실패 알림 (null = 지우기) */
  const handleReactionNotice = useCallback((text: string | null) => {
    setNotice(text ? { text, tone: 'error' } : null)
  }, [])

  /** 내 책장 번호 목록을 서버에서 다시 받아 오기 (실패해도 화면은 그대로, 권수만 안 보임) */
  const refreshShelf = useCallback(() => {
    getBookshelf().then(
      (res) => setShelfIsbns(res.books.map((b) => b.isbn13)),
      () => setShelfIsbns(null),
    )
  }, [])

  // 처음 열 때 한 번: 이미 로그인한 상태인지 서버에 물어본다 (쿠키는 브라우저가 알아서 보냄)
  // 실패하면(서버 꺼짐 등) 로그인 안 한 것으로 보고 넘어간다 → 검색은 그대로 쓸 수 있음
  // 구글에서 성공하고 돌아왔으면(?google=ok) 이 응답으로 로그인을 마무리한다
  useEffect(() => {
    finishGoogleLoginRef.current = finishGoogleLogin // 그릴 때마다 최신 함수로 바꿔 둔다
  })

  useEffect(() => {
    const googleOk = () => googleArrival.result === 'ok' && !googleHandledRef.current
    getMe().then(
      (me) => {
        if (authChangedRef.current) return
        if (googleOk()) {
          googleHandledRef.current = true
          void finishGoogleLoginRef.current(me)
          return
        }
        setUser(me)
        if (me) refreshShelf()
      },
      () => {
        if (authChangedRef.current) return
        setUser(null)
        if (googleOk()) {
          googleHandledRef.current = true
          void finishGoogleLoginRef.current(null)
        }
      },
    )
  }, [refreshShelf, googleArrival])

  // 구글 결과는 읽었으니 주소와 저장소에서 지운다 (새로고침해도 다시 처리하지 않게. 여러 번 불려도 안전)
  useEffect(() => {
    removeGoogleResultFromUrl()
    clearGoogleReturn()
  }, [])

  // 구글 버튼을 보일지 서버에 물어본다 (실패하면 안 보임. 아이디 로그인은 그대로)
  useEffect(() => {
    getGoogleEnabled().then(setGoogleEnabled, () => setGoogleEnabled(false))
  }, [])

  /** 서버가 "로그인이 필요해요"(401)라고 함: 로그인이 끝난 것으로 처리
   *  L11.3: 최근 본 책도 지운다 (로그아웃과 같은 목적, 김경 결정 12/03).
   *    401 은 회원 전용 요청(내 서재 · ♡ · 반응 · 내 정보)에서만 오므로 비회원 목록은 지워지지 않음 */
  const handleSessionExpired = useCallback(() => {
    setUser(null)
    setShelfIsbns(null)
    clearRecent()
  }, [clearRecent])

  /** L11.3: 상세가 책 정보를 받음 → 최근 본 책 맨 앞에 (권수도 바로) */
  const handleViewed = useCallback((book: { isbn13: string; title: string; cover_url?: string | null }) => {
    setRecentBooks(addRecentBook(book))
  }, [])

  const handleShelfLoaded = useCallback((books: BookshelfBook[]) => {
    setShelfIsbns(books.map((b) => b.isbn13))
  }, [])

  const handleShelfRemoved = useCallback((isbn13: string) => {
    setShelfIsbns((prev) => (prev ? prev.filter((i) => i !== isbn13) : prev))
  }, [])

  /** 한 권 담기 (로그인한 상태에서). 성공하면 권수·♡ 상태를 바로 맞춘다 */
  async function save(isbn13: string): Promise<boolean> {
    setSavingIsbns((prev) => new Set(prev).add(isbn13))
    try {
      await addToBookshelf(isbn13) // 이미 담겨 있어도 성공 (서버가 200)
      setShelfIsbns((prev) => (prev ? (prev.includes(isbn13) ? prev : [isbn13, ...prev]) : [isbn13]))
      return true
    } catch (err) {
      if (isUnauthorized(err)) {
        // 그사이 로그인이 끝남 → 로그인 필요 안내를 다시 보여 준다
        handleSessionExpired()
        setSavePrompt(isbn13)
      } else {
        setNotice({ text: saveErrorText(err, true), tone: 'error' })
      }
      return false
    } finally {
      setSavingIsbns((prev) => {
        const next = new Set(prev)
        next.delete(isbn13)
        return next
      })
    }
  }

  /** ♡ 버튼: 로그인 전이면 안내, 담겨 있으면 빼기, 아니면 담기 */
  async function toggleSave(isbn13: string) {
    if (savingIsbns.has(isbn13)) return
    setNotice(null)
    if (!user) {
      setReactionPrompt(false) // L11.2: 안내 상자는 하나만
      setSavePrompt(isbn13)
      return
    }
    if (!savedIsbns.has(isbn13)) {
      await save(isbn13)
      return
    }
    setSavingIsbns((prev) => new Set(prev).add(isbn13))
    try {
      await removeFromBookshelf(isbn13)
      handleShelfRemoved(isbn13)
    } catch (err) {
      if (isUnauthorized(err)) {
        handleSessionExpired()
        setSavePrompt(isbn13)
      } else {
        setNotice({ text: saveErrorText(err, false), tone: 'error' })
      }
    } finally {
      setSavingIsbns((prev) => {
        const next = new Set(prev)
        next.delete(isbn13)
        return next
      })
    }
  }

  /** 로그인·회원가입 성공: 들어오기 전 화면으로 돌아가고, 담으려던 책이 있으면 이어서 담는다 */
  async function handleAuthSuccess(me: User) {
    authChangedRef.current = true
    setUser(me)
    const pending = isAuthScreen(screen) ? screen.pendingSave : null
    go(mainOf(screen))
    if (pending) {
      if (await save(pending)) setNotice({ text: '로그인했어요. 그 책을 내 서재에 담았어요.', tone: 'info' })
    }
    refreshShelf() // 담기가 끝난 뒤에 받아 와야 방금 담은 책까지 권수에 들어감
  }

  /** 구글에서 성공하고 돌아온 뒤 (?google=ok). me 가 없으면(세션 쿠키가 안 붙음 등) 실패로 본다 */
  async function finishGoogleLogin(me: User | null) {
    authChangedRef.current = true
    const saved = googleArrival.saved
    if (!me) {
      setUser(null)
      setSavePrompt(null)
      setScreen({ name: 'login', back: returnScreenOf(saved), pendingSave: null })
      setNotice(GOOGLE_FAILED_NOTICE)
      return
    }
    setUser(me)
    if (saved?.request) {
      // L3 (작업지시서 3-7): 결과·상세에서 갔으면 결과 화면으로 가서 다시 추천 요청 (아이디 로그인과 같은 흐름)
      goResults(toRecommendRequest(saved.request))
      if (saved.isbn13) {
        if (await save(saved.isbn13)) setNotice({ text: '구글로 로그인했어요. 그 책을 내 서재에 담았어요.', tone: 'info' })
        // 담기에 실패하면 save 가 실패 알림을 이미 보여 줌
      } else {
        setNotice({ text: '구글로 로그인했어요.', tone: 'info' })
      }
    } else if (saved?.isbn13) {
      // 이어서 담기: 담은 뒤 내 책장으로 (L2 그대로: 검색·내 책장, 내 책장에서 연 상세에서 간 경우)
      if (await save(saved.isbn13)) {
        go({ name: 'bookshelf' })
        setNotice({ text: '구글로 로그인했어요. 그 책을 내 서재에 담았어요.', tone: 'info' })
      }
      // 담기에 실패하면 save 가 실패 알림을 이미 보여 줌
    } else {
      go(returnScreenOf(saved))
      setNotice({ text: '구글로 로그인했어요.', tone: 'info' })
    }
    refreshShelf()
  }

  /** "구글로 계속하기"를 눌러 페이지를 떠나기 직전: 돌아갈 화면 이름 · 담으려던 책 번호 · (결과 화면이면) 검색 내용 저장 */
  function handleGoogleStart() {
    const main = mainOf(screen)
    const isbn13 = isAuthScreen(screen) ? screen.pendingSave : null
    // 결과 화면이면 그 검색, 결과에서 연 상세면 그 검색 (내 책장에서 연 상세는 null)
    const resultsRequest = main.name === 'results' || main.name === 'detail' ? main.request : null
    if (resultsRequest) {
      // L3: 결과·상세(결과에서 연 것) → 돌아와서 결과 화면을 다시 만들 검색 내용도 저장
      saveGoogleReturn({ screen: 'results', isbn13, request: toGoogleReturnRequest(resultsRequest) })
    } else if (main.name === 'detail' && main.back) {
      // L11.3: 최근 본 책에서 연 상세는 돌아와서 그대로 만들 수 없음 → 검색 화면 (돌아갈 화면을 저장하지 않음)
      saveGoogleReturn({ screen: 'search', isbn13, request: null })
    } else if (main.name === 'detail' || main.name === 'bookshelf') {
      // 내 책장에서 연 상세는 내 책장으로 (결정기록 11/25 L3 Q7)
      saveGoogleReturn({ screen: 'bookshelf', isbn13, request: null })
    } else {
      // 검색 · 추가 질문 · 내 정보 → 검색 화면 (추가 질문은 돌아와서 그대로 만들 수 없음)
      //   L6-2: 홈에서 적용한 취향 태그는 저장하지 않는다 (취향 저장 안 함, 결정기록 L6-2 ④)
      saveGoogleReturn({ screen: 'search', isbn13, request: null })
    }
  }

  async function handleLogout() {
    try {
      await logout()
      authChangedRef.current = true
      setUser(null)
      setShelfIsbns(null)
      clearRecent() // L11.3: 로그아웃에 성공했을 때만 (실패하면 로그인 상태 그대로라 남겨 둠)
      setNotice(null)
      setSavePrompt(null)
      setReactionPrompt(false)
    } catch {
      // 서버에 닿지 못하면 서버 쪽 로그인이 남아 있을 수 있으므로, 화면도 로그인 상태로 둔다
      setNotice({ text: '로그아웃하지 못했어요. 잠시 후 다시 시도해 주세요.', tone: 'error' })
    }
  }

  /** L7: 내 정보에서 닉네임을 바꿈 → 머리말 "○○님"도 바로 바뀌게 */
  function handleUserChange(me: User) {
    authChangedRef.current = true
    setUser(me)
  }

  /** L7: 탈퇴 성공 → 서버가 쿠키를 지웠으므로 화면도 로그인을 풀고 홈 + 안내 */
  function handleWithdrawn() {
    authChangedRef.current = true
    setUser(null)
    setShelfIsbns(null)
    setSavePrompt(null)
    clearRecent() // L11.3: 탈퇴하면 최근 본 책도 지움
    go({ name: 'search' })
    setNotice({ text: '탈퇴했어요. 그동안 읽어볼래를 이용해 주셔서 고마워요.', tone: 'info' })
  }

  function goResults(request: RecommendRequest) {
    // L6-2: 어떤 요청이든 마지막 요청으로 기억 (L3 에서는 설문 결과만 덮어쓰지 않았음 → 이제 문장 없이 보냈으면 빈 칸)
    setLastRequest(request)
    setSearchId((n) => n + 1)
    go({ name: 'results', request })
  }
  // (D1 의 탭 "추천도서" = 마지막 추천 결과로 가기 goLastResults 는 D3 에서 탭과 함께 없앰, 김경 결정 12/03)

  /** L3: 머리말 "○○님" → 내 정보 */
  const goMyInfo = () => go({ name: 'myinfo' })

  /**
   * 검색 화면에서 "책 추천받기"
   *   L3: 문장만 → 추가 질문 화면 (질문이 없으면 그 화면이 바로 결과로 보냄)
   *   L6-2 (작업지시서 0-3): 취향을 하나라도 골랐으면 추가 질문 없이 바로 결과 (취향만 · 문장 + 취향 모두)
   */
  function startSearch(request: RecommendRequest) {
    if (request.preferences && countSelected(request.preferences) > 0) {
      goResults(request)
      return
    }
    setLastRequest(request)
    setSearchId((n) => n + 1)
    go({ name: 'clarify', base: request })
  }

  /** L6-2: 취향 모달 열기. 홈이 아니면 홈으로 온 뒤 (적용한 취향 · 마지막 문장은 그대로) */
  function openPreferences(opener: HTMLElement | null) {
    if (screen.name !== 'search') go({ name: 'search' })
    setPrefsOpener(opener)
    setPrefsOpen(true)
  }

  /** L6-2: 모달이 닫힌 뒤 포커스를 돌려줄 곳 — 연 버튼이 아직 화면에 있으면 그 버튼, 사라졌으면(결과 화면 버튼) 검색 상자 "취향 선택" */
  const prefsReturnFocus = () => (prefsOpener?.isConnected ? prefsOpener : prefsButtonRef.current)

  /** L6-2: 검색 상자 태그 × → 그 취향 하나 빼기 (장르는 뒤 순위가 당겨짐) */
  function removePreference(key: PreferenceKey, value: string) {
    setAppliedPrefs((prev) => (prev[key].includes(value) ? togglePreference(prev, key, value).next : prev))
  }

  /** 검색 화면으로 (머리말의 로고·"책 찾기"). 이전 입력(lastRequest)은 지우지 않으므로 그대로 남는다 */
  function goSearch() {
    go({ name: 'search' })
  }

  /** 로그인·회원가입으로. 로그인 ⇄ 회원가입을 오가도 돌아갈 화면·담을 책은 그대로 */
  function goAuth(name: 'login' | 'signup', pendingSave: string | null = null) {
    const keep = isAuthScreen(screen) ? screen.pendingSave : null
    go({ name, back: mainOf(screen), pendingSave: pendingSave ?? keep })
  }
  const goLogin = () => goAuth('login')
  const goSignup = () => goAuth('signup')
  const goBookshelf = () => go({ name: 'bookshelf' })

  /**
   * L11.3: 최근 본 책 팝업의 항목 → 그 책 상세 (추천 이유 · 순위 없음, 내 서재에서 연 상세와 같음)
   *   돌아갈 곳(back) = 팝업을 연 화면. 로그인·가입 화면이면 그 전 화면
   *   이미 최근 본 책에서 연 상세에서 또 열면 처음의 돌아갈 곳을 물려받음 (상세 → 상세 → … 로 끝없이 쌓이지 않게)
   */
  function openRecentBook(isbn13: string) {
    const main = mainOf(screen)
    const back = main.name === 'detail' && main.back ? main.back : main
    go({ name: 'detail', request: null, isbn13, reason: '', back })
  }

  // 회원 메뉴 중 지금 화면 (D3: 검색 · 내 서재는 탭이 표시하므로 여기서 뺌)
  const place: HeaderPlace =
    screen.name === 'myinfo' || screen.name === 'login' || screen.name === 'signup' ? screen.name : 'other'

  // 메뉴 탭 중 지금 화면 (D3: 결과 · 상세 · 추가 질문 · 로그인 등은 해당 탭 없음, 김경 결정 12/03)
  const tab: TabPlace = screen.name === 'search' ? 'home' : screen.name === 'bookshelf' ? 'library' : null

  // D4 3단계 (PM 12/04): 로그인 · 회원가입 화면인지 → 헤더를 그리지 않고, 화면 · 꼬리말을 흰색으로 (app-auth)
  const authScreen = isAuthScreen(screen)

  return (
    <div className={authScreen ? 'app app-auth' : 'app'}>
      {/* 가짜 데이터로 동작 중일 때만 보이는 안내 (시연 중 착각 방지). 화면 맨 위에 둔다 */}
      {API_MODE === 'mock' && (
        <p className="mode-banner" role="note">
          가짜 데이터 모드입니다 (VITE_API_MODE=mock). 실제 도서관 데이터가 아니에요.
        </p>
      )}

      {/* D4 3단계: 로그인 · 회원가입에서는 머리말을 아예 그리지 않음 (CSS 로 숨기면 낭독기 · 점검이 안 보이는 버튼을 찾을 수 있어서, 김경 결정 12/04)
          대신 화면 안 로고 버튼이 처음 화면으로 보내 줌. 위 안내 띠 · 아래 알림 · 최근 본 책 버튼은 그대로 */}
      {!authScreen && (
        <SiteHeader
          user={user}
          shelfCount={user && shelfIsbns ? shelfIsbns.length : null}
          current={place}
          tab={tab}
          onGoSearch={goSearch}
          onGoMyInfo={goMyInfo}
          onGoBookshelf={goBookshelf}
          onGoLogin={goLogin}
          onGoSignup={goSignup}
          onLogout={handleLogout}
        />
      )}

      {notice && (
        <p className={`app-notice ${notice.tone}`} role={notice.tone === 'error' ? 'alert' : 'status'}>
          {notice.text}
        </p>
      )}

      {/* D1: 결과 화면은 오른쪽 "현재 검색 조건" 칸 때문에 본문 폭을 넓힘 (container-wide)
          D4: 화면별 배경 클래스도 여기서 (mainClassOf) */}
      <main className={mainClassOf(screen)}>
        {/* 로그인 전에 ♡를 눌렀을 때: 화면 맨 위에 안내 (닫기 가능, 다른 화면으로 가면 사라짐) */}
        {savePrompt && (
          <LoginRequired
            title="내 서재에 담으려면 로그인이 필요해요"
            description="로그인하거나 가입하면 방금 고른 책을 바로 담아 드릴게요."
            onLogin={() => goAuth('login', savePrompt)}
            onSignup={() => goAuth('signup', savePrompt)}
            onClose={() => setSavePrompt(null)}
            focusOnShow
          />
        )}
        {/* L11.2: 로그인 전에 반응 버튼을 눌렀을 때 (저장하지 않음. 로그인하면 상세로 돌아와 다시 누르면 됨) */}
        {reactionPrompt && (
          <LoginRequired
            title="반응을 남기려면 로그인이 필요해요"
            description="로그인하거나 가입한 뒤 다시 눌러 주세요."
            onLogin={() => goAuth('login')}
            onSignup={() => goAuth('signup')}
            onClose={() => setReactionPrompt(false)}
            focusOnShow
          />
        )}

        {screen.name === 'search' && (
          <SearchPage
            initial={lastRequest}
            onSearch={startSearch}
            preferences={appliedPrefs}
            onRemovePreference={removePreference}
            onOpenPreferences={openPreferences}
            prefsButtonRef={prefsButtonRef}
          />
        )}

        {screen.name === 'clarify' && (
          <ClarifyPage
            key={searchId}
            query={screen.base.query ?? ''} // 문장만 보낸 요청만 여기로 옴 (취향이 있으면 바로 결과) → 문장이 늘 있음
            onDone={(answers) => goResults({ ...screen.base, answers })}
            onBackToSearch={goSearch}
          />
        )}

        {screen.name === 'results' && (
          <ResultsPage
            key={searchId}
            request={screen.request}
            initialRound={screen.round}
            onSelect={(isbn13, reason, round, rank) => go({ name: 'detail', request: screen.request, isbn13, reason, round, rank })}
            onBack={goSearch}
            onSearchAllGenres={() => goResults({ ...screen.request, genre: null })}
            onReselectPreferences={() => openPreferences(null)}
            savedIsbns={savedIsbns}
            savingIsbns={savingIsbns}
            onToggleSave={toggleSave}
          />
        )}

        {screen.name === 'detail' && (
          <BookDetailPage
            key={screen.isbn13}
            isbn13={screen.isbn13}
            reason={screen.reason}
            from={screen.back ? 'recent' : screen.request ? 'results' : 'bookshelf'}
            onBack={() => {
              // L11.3: 최근 본 책에서 열었으면 팝업을 연 화면으로
              if (screen.back) {
                go(screen.back)
                return
              }
              const request = screen.request
              // L11.1: 2번째 이상 회차에서 왔으면 그 회차 그대로 (1번째는 지금처럼 다시 요청)
              go(request ? { name: 'results', request, round: screen.round } : { name: 'bookshelf' })
            }}
            onGoSearch={goSearch}
            saved={savedIsbns.has(screen.isbn13)}
            saving={savingIsbns.has(screen.isbn13)}
            onToggleSave={toggleSave}
            rank={screen.rank ?? null}
            loggedIn={user !== null}
            onReactionLoginRequired={showReactionPrompt}
            onSessionExpired={handleSessionExpired}
            onReactionNotice={handleReactionNotice}
            onViewed={handleViewed}
          />
        )}

        {screen.name === 'login' && (
          <LoginPage
            onSuccess={handleAuthSuccess}
            onGoSignup={goSignup}
            onGoHome={goSearch} // D4: 화면 안 로고 버튼 = 머리말 로고와 같은 함수
            googleEnabled={googleEnabled}
            onGoogleStart={handleGoogleStart}
          />
        )}

        {screen.name === 'signup' && (
          <SignupPage
            onSuccess={handleAuthSuccess}
            onGoLogin={goLogin}
            onGoHome={goSearch} // D4: 화면 안 로고 버튼 = 머리말 로고와 같은 함수
            googleEnabled={googleEnabled}
            onGoogleStart={handleGoogleStart}
          />
        )}

        {screen.name === 'myinfo' && (
          <MyInfoPage
            user={user}
            onLogout={handleLogout}
            onLogin={goLogin}
            onSignup={goSignup}
            onUserChange={handleUserChange}
            onSessionExpired={handleSessionExpired}
            onWithdrawn={handleWithdrawn}
          />
        )}

        {screen.name === 'bookshelf' && (
          <BookshelfPage
            user={user}
            onLogin={goLogin}
            onSignup={goSignup}
            onGoSearch={goSearch}
            onOpenDetail={(isbn13) => go({ name: 'detail', request: null, isbn13, reason: '' })}
            onLoaded={handleShelfLoaded}
            onRemoved={handleShelfRemoved}
            onSessionExpired={handleSessionExpired}
          />
        )}
      </main>

      {/* L11.3: 최근 본 책 둥근 버튼 + 팝업 (화면 오른쪽 아래에 고정. 저장소를 못 쓰면 그리지 않음)
          꼬리말 "앞"에 두는 이유: Tab 순서가 본문 → 최근 본 책 → 꼬리말이 되고, CSS 로 꼬리말 아래 여백을 줄 수 있음 */}
      {recentEnabled && (
        <RecentBooks
          books={recentBooks}
          onRefresh={() => setRecentBooks(readRecentBooks())}
          onOpenBook={openRecentBook}
          onClearAll={clearRecent}
        />
      )}

      <SiteFooter />

      {/* L6-2: 취향 모달 (화면 맨 위 층에 뜸. 적용해야만 appliedPrefs 가 바뀜) */}
      {prefsOpen && (
        <PreferenceModal
          value={appliedPrefs}
          onApply={setAppliedPrefs}
          onClose={() => setPrefsOpen(false)}
          getReturnFocus={prefsReturnFocus}
          loggedIn={user !== null}
          onSessionExpired={handleSessionExpired}
        />
      )}
    </div>
  )
}

export default App
