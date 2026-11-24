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
// 결과·상세 화면 안에서는 로딩 / 결과 없음 / 실패 상태를 각자 보여준다 (components/status/)
// 화면 배치: [가짜 모드 안내 띠] → 머리말(SiteHeader) → [알림] → 본문(main) → 꼬리말(SiteFooter)
// 로그인하지 않아도 검색 → 결과 → 상세는 전과 똑같이 동작한다.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { addToBookshelf, ApiError, getBookshelf, getMe, logout, removeFromBookshelf } from './api/index.ts'
import { LoginRequired } from './components/LoginRequired.tsx'
import { SiteFooter } from './components/SiteFooter.tsx'
import { SiteHeader, type HeaderPlace } from './components/SiteHeader.tsx'
import { API_MODE } from './config.ts'
import { BookDetailPage } from './pages/BookDetailPage.tsx'
import { BookshelfPage } from './pages/BookshelfPage.tsx'
import { LoginPage } from './pages/LoginPage.tsx'
import { ResultsPage } from './pages/ResultsPage.tsx'
import { SearchPage } from './pages/SearchPage.tsx'
import { SignupPage } from './pages/SignupPage.tsx'
import type { BookshelfBook, RecommendRequest, User } from './types/api.ts'

/** 로그인·회원가입이 아닌 화면 (로그인에 성공하면 돌아갈 곳) */
type MainScreen =
  | { name: 'search' }
  | { name: 'results'; request: RecommendRequest }
  // reason: 결과 카드에서 넘겨받은 추천 이유 (상세 API에는 없어서 결과 화면에서 같이 가져온다)
  // request: 결과 화면에서 왔으면 그 검색, 내 책장에서 왔으면 null (돌아갈 곳이 내 책장)
  | { name: 'detail'; request: RecommendRequest | null; isbn13: string; reason: string }
  | { name: 'bookshelf' }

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

/** 로그인·회원가입 화면이면 그 전에 있던 화면, 아니면 지금 화면 */
function mainOf(screen: Screen): MainScreen {
  return isAuthScreen(screen) ? screen.back : screen
}

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.kind === 'unauthorized'

/** 담기·빼기 실패 → 알림 문장 (서버 문장을 그대로 쓰지 않음) */
function saveErrorText(error: unknown, adding: boolean): string {
  const kind = error instanceof ApiError ? error.kind : 'server'
  if (kind === 'conflict') return '내 책장은 최대 200권까지 담을 수 있어요. 다른 책을 빼고 다시 담아 주세요.'
  if (kind === 'not_found') return '책 정보를 찾을 수 없어서 담지 못했어요.'
  if (kind === 'network') return '서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.'
  return adding ? '내 책장에 담지 못했어요. 잠시 후 다시 시도해 주세요.' : '내 책장에서 빼지 못했어요. 잠시 후 다시 시도해 주세요.'
}

function App() {
  const [screen, setScreen] = useState<Screen>({ name: 'search' })
  // 마지막 검색 내용 (다시 검색할 때 입력칸에 채워 두기)
  const [lastRequest, setLastRequest] = useState<RecommendRequest | null>(null)
  // 새 검색마다 1씩 증가 → 결과 화면을 새로 만들어(key) 이전 결과가 잠깐이라도 보이지 않게
  const [searchId, setSearchId] = useState(0)

  // ---------- 로그인 L1 ----------
  const [user, setUser] = useState<User | null>(null) // 로그인한 사람 (모르거나 안 했으면 null)
  const [shelfIsbns, setShelfIsbns] = useState<string[] | null>(null) // 내 책장에 담은 책 번호들 (모르면 null)
  const [savingIsbns, setSavingIsbns] = useState<ReadonlySet<string>>(new Set()) // 담기·빼기 요청 중인 책
  const [savePrompt, setSavePrompt] = useState<string | null>(null) // 로그인 전에 ♡를 누른 책 (안내 상자 표시 중)
  const [notice, setNotice] = useState<Notice | null>(null) // 화면 위 알림
  // 사용자가 직접 로그인·로그아웃했는지. 했다면, 늦게 도착한 처음의 "누가 로그인했나" 응답은 버린다
  const authChangedRef = useRef(false)

  const savedIsbns = useMemo<ReadonlySet<string>>(() => new Set(shelfIsbns ?? []), [shelfIsbns])

  /** 화면 바꾸기 (알림·로그인 필요 안내는 지움) */
  function go(next: Screen) {
    setNotice(null)
    setSavePrompt(null)
    setScreen(next)
  }

  /** 내 책장 번호 목록을 서버에서 다시 받아 오기 (실패해도 화면은 그대로, 권수만 안 보임) */
  const refreshShelf = useCallback(() => {
    getBookshelf().then(
      (res) => setShelfIsbns(res.books.map((b) => b.isbn13)),
      () => setShelfIsbns(null),
    )
  }, [])

  // 처음 열 때 한 번: 이미 로그인한 상태인지 서버에 물어본다 (쿠키는 브라우저가 알아서 보냄)
  // 실패하면(서버 꺼짐 등) 로그인 안 한 것으로 보고 넘어간다 → 검색은 그대로 쓸 수 있음
  useEffect(() => {
    getMe().then(
      (me) => {
        if (authChangedRef.current) return
        setUser(me)
        if (me) refreshShelf()
      },
      () => {
        if (!authChangedRef.current) setUser(null)
      },
    )
  }, [refreshShelf])

  /** 서버가 "로그인이 필요해요"(401)라고 함: 로그인이 끝난 것으로 처리 */
  const handleSessionExpired = useCallback(() => {
    setUser(null)
    setShelfIsbns(null)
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
      if (await save(pending)) setNotice({ text: '로그인했어요. 그 책을 내 책장에 담았어요.', tone: 'info' })
    }
    refreshShelf() // 담기가 끝난 뒤에 받아 와야 방금 담은 책까지 권수에 들어감
  }

  async function handleLogout() {
    try {
      await logout()
      authChangedRef.current = true
      setUser(null)
      setShelfIsbns(null)
      setNotice(null)
      setSavePrompt(null)
    } catch {
      // 서버에 닿지 못하면 서버 쪽 로그인이 남아 있을 수 있으므로, 화면도 로그인 상태로 둔다
      setNotice({ text: '로그아웃하지 못했어요. 잠시 후 다시 시도해 주세요.', tone: 'error' })
    }
  }

  function goResults(request: RecommendRequest) {
    setLastRequest(request)
    setSearchId((n) => n + 1)
    go({ name: 'results', request })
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

  const place: HeaderPlace =
    screen.name === 'search' || screen.name === 'bookshelf' || screen.name === 'login' || screen.name === 'signup'
      ? screen.name
      : 'other'

  return (
    <div className="app">
      {/* 가짜 데이터로 동작 중일 때만 보이는 안내 (시연 중 착각 방지). 화면 맨 위에 둔다 */}
      {API_MODE === 'mock' && (
        <p className="mode-banner" role="note">
          가짜 데이터 모드입니다 (VITE_API_MODE=mock). 실제 도서관 데이터가 아니에요.
        </p>
      )}

      <SiteHeader
        user={user}
        shelfCount={user && shelfIsbns ? shelfIsbns.length : null}
        current={place}
        onGoSearch={goSearch}
        onGoBookshelf={goBookshelf}
        onGoLogin={goLogin}
        onGoSignup={goSignup}
        onLogout={handleLogout}
      />

      {notice && (
        <p className={`app-notice ${notice.tone}`} role={notice.tone === 'error' ? 'alert' : 'status'}>
          {notice.text}
        </p>
      )}

      <main className="container">
        {/* 로그인 전에 ♡를 눌렀을 때: 화면 맨 위에 안내 (닫기 가능, 다른 화면으로 가면 사라짐) */}
        {savePrompt && (
          <LoginRequired
            title="내 책장에 담으려면 로그인이 필요해요"
            description="로그인하거나 가입하면 방금 고른 책을 바로 담아 드릴게요."
            onLogin={() => goAuth('login', savePrompt)}
            onSignup={() => goAuth('signup', savePrompt)}
            onClose={() => setSavePrompt(null)}
            focusOnShow
          />
        )}

        {screen.name === 'search' && <SearchPage initial={lastRequest} onSearch={goResults} />}

        {screen.name === 'results' && (
          <ResultsPage
            key={searchId}
            request={screen.request}
            onSelect={(isbn13, reason) => go({ name: 'detail', request: screen.request, isbn13, reason })}
            onBack={goSearch}
            onSearchAllGenres={() => goResults({ ...screen.request, genre: null })}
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
            from={screen.request ? 'results' : 'bookshelf'}
            onBack={() => {
              const request = screen.request
              go(request ? { name: 'results', request } : { name: 'bookshelf' })
            }}
            onGoSearch={goSearch}
            saved={savedIsbns.has(screen.isbn13)}
            saving={savingIsbns.has(screen.isbn13)}
            onToggleSave={toggleSave}
          />
        )}

        {screen.name === 'login' && <LoginPage onSuccess={handleAuthSuccess} onGoSignup={goSignup} />}

        {screen.name === 'signup' && <SignupPage onSuccess={handleAuthSuccess} onGoLogin={goLogin} />}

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

      <SiteFooter />
    </div>
  )
}

export default App
