// 앱 전체: "지금 어떤 화면인지"와 "누가 로그인했는지"를 기억하고, 화면을 바꿔 끼운다
//
//   검색(search) ──추천 받기──▶ 결과(results) ──카드 클릭──▶ 상세(detail)
//        ▲                         │  ▲                          │
//        └────── 다시 검색 ─────────┘  └────── 결과로 돌아가기 ────┘
//
//   로그인 L1: 머리말에서 언제든
//     로그인(login) ⇄ 회원가입(signup)  → 성공하면 들어오기 전 화면(back)으로 돌아감
//     내 책장(bookshelf)                → 로그인 전이면 로그인 필요 안내
//
// 결과·상세 화면 안에서는 로딩 / 결과 없음 / 실패 상태를 각자 보여준다 (components/status/)
// 화면 배치: [가짜 모드 안내 띠] → 머리말(SiteHeader) → [알림] → 본문(main) → 꼬리말(SiteFooter)
// 로그인하지 않아도 검색 → 결과 → 상세는 전과 똑같이 동작한다.
import { useCallback, useEffect, useRef, useState } from 'react'
import { getBookshelf, getMe, logout } from './api/index.ts'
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
  | { name: 'detail'; request: RecommendRequest; isbn13: string; reason: string }
  | { name: 'bookshelf' }

/** 지금 보여줄 화면과, 그 화면에 필요한 정보 */
type Screen = MainScreen | { name: 'login'; back: MainScreen } | { name: 'signup'; back: MainScreen }

/** 로그인·회원가입 화면이면 그 전에 있던 화면, 아니면 지금 화면 */
function mainOf(screen: Screen): MainScreen {
  return screen.name === 'login' || screen.name === 'signup' ? screen.back : screen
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
  const [notice, setNotice] = useState<string | null>(null) // 화면 위 알림 (예: 로그아웃 실패)
  // 사용자가 직접 로그인·로그아웃했는지. 했다면, 늦게 도착한 처음의 "누가 로그인했나" 응답은 버린다
  const authChangedRef = useRef(false)

  /** 화면 바꾸기 (알림은 지움) */
  function go(next: Screen) {
    setNotice(null)
    setScreen(next)
  }

  /** 내 책장 권수를 서버에서 다시 받아 오기 (실패해도 화면은 그대로, 권수만 안 보임) */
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

  /** 로그인·회원가입 성공: 들어오기 전 화면으로 돌아간다 */
  function handleAuthSuccess(me: User) {
    authChangedRef.current = true
    setUser(me)
    refreshShelf()
    go(mainOf(screen))
  }

  async function handleLogout() {
    try {
      await logout()
      authChangedRef.current = true
      setUser(null)
      setShelfIsbns(null)
      setNotice(null)
    } catch {
      // 서버에 닿지 못하면 서버 쪽 로그인이 남아 있을 수 있으므로, 화면도 로그인 상태로 둔다
      setNotice('로그아웃하지 못했어요. 잠시 후 다시 시도해 주세요.')
    }
  }

  /** 서버가 "로그인이 필요해요"(401)라고 함: 로그인이 끝난 것으로 처리 */
  const handleSessionExpired = useCallback(() => {
    setUser(null)
    setShelfIsbns(null)
  }, [])

  const handleShelfLoaded = useCallback((books: BookshelfBook[]) => {
    setShelfIsbns(books.map((b) => b.isbn13))
  }, [])

  function goResults(request: RecommendRequest) {
    setLastRequest(request)
    setSearchId((n) => n + 1)
    go({ name: 'results', request })
  }

  /** 검색 화면으로 (머리말의 로고·"책 찾기"). 이전 입력(lastRequest)은 지우지 않으므로 그대로 남는다 */
  function goSearch() {
    go({ name: 'search' })
  }

  const goLogin = () => go({ name: 'login', back: mainOf(screen) })
  const goSignup = () => go({ name: 'signup', back: mainOf(screen) })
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
        shelfCount={shelfIsbns ? shelfIsbns.length : null}
        current={place}
        onGoSearch={goSearch}
        onGoBookshelf={goBookshelf}
        onGoLogin={goLogin}
        onGoSignup={goSignup}
        onLogout={handleLogout}
      />

      {notice && (
        <p className="app-notice" role="alert">
          {notice}
        </p>
      )}

      <main className="container">
        {screen.name === 'search' && <SearchPage initial={lastRequest} onSearch={goResults} />}

        {screen.name === 'results' && (
          <ResultsPage
            key={searchId}
            request={screen.request}
            onSelect={(isbn13, reason) => go({ name: 'detail', request: screen.request, isbn13, reason })}
            onBack={goSearch}
            onSearchAllGenres={() => goResults({ ...screen.request, genre: null })}
          />
        )}

        {screen.name === 'detail' && (
          <BookDetailPage
            key={screen.isbn13}
            isbn13={screen.isbn13}
            reason={screen.reason}
            onBack={() => go({ name: 'results', request: screen.request })}
            onGoSearch={goSearch}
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
            onLoaded={handleShelfLoaded}
            onSessionExpired={handleSessionExpired}
          />
        )}
      </main>

      <SiteFooter />
    </div>
  )
}

export default App
