// 앱 전체: "지금 어떤 화면인지"를 기억하고, 화면 3개를 바꿔 끼운다
//
//   검색(search) ──추천 받기──▶ 결과(results) ──카드 클릭──▶ 상세(detail)
//        ▲                         │  ▲                          │
//        └────── 다시 검색 ─────────┘  └────── 결과로 돌아가기 ────┘
//
// 결과·상세 화면 안에서는 로딩 / 결과 없음 / 실패 상태를 각자 보여준다 (components/status/)
// 화면 배치: [가짜 모드 안내 띠] → 머리말(SiteHeader) → 본문(main) → 꼬리말(SiteFooter)
import { useState } from 'react'
import { SiteFooter } from './components/SiteFooter.tsx'
import { SiteHeader } from './components/SiteHeader.tsx'
import { API_MODE } from './config.ts'
import { BookDetailPage } from './pages/BookDetailPage.tsx'
import { ResultsPage } from './pages/ResultsPage.tsx'
import { SearchPage } from './pages/SearchPage.tsx'
import type { RecommendRequest } from './types/api.ts'

/** 지금 보여줄 화면과, 그 화면에 필요한 정보 */
type Screen =
  | { name: 'search' }
  | { name: 'results'; request: RecommendRequest }
  // reason: 결과 카드에서 넘겨받은 추천 이유 (상세 API에는 없어서 결과 화면에서 같이 가져온다)
  | { name: 'detail'; request: RecommendRequest; isbn13: string; reason: string }

function App() {
  const [screen, setScreen] = useState<Screen>({ name: 'search' })
  // 마지막 검색 내용 (다시 검색할 때 입력칸에 채워 두기)
  const [lastRequest, setLastRequest] = useState<RecommendRequest | null>(null)
  // 새 검색마다 1씩 증가 → 결과 화면을 새로 만들어(key) 이전 결과가 잠깐이라도 보이지 않게
  const [searchId, setSearchId] = useState(0)

  function goResults(request: RecommendRequest) {
    setLastRequest(request)
    setSearchId((n) => n + 1)
    setScreen({ name: 'results', request })
  }

  /** 검색 화면으로 (머리말의 로고·"책 찾기"). 이전 입력(lastRequest)은 지우지 않으므로 그대로 남는다 */
  function goSearch() {
    setScreen({ name: 'search' })
  }

  return (
    <div className="app">
      {/* 가짜 데이터로 동작 중일 때만 보이는 안내 (시연 중 착각 방지). 화면 맨 위에 둔다 */}
      {API_MODE === 'mock' && (
        <p className="mode-banner" role="note">
          가짜 데이터 모드입니다 (VITE_API_MODE=mock). 실제 도서관 데이터가 아니에요.
        </p>
      )}

      <SiteHeader onGoSearch={goSearch} />

      <main className="container">
        {screen.name === 'search' && <SearchPage initial={lastRequest} onSearch={goResults} />}

        {screen.name === 'results' && (
          <ResultsPage
            key={searchId}
            request={screen.request}
            onSelect={(isbn13, reason) => setScreen({ name: 'detail', request: screen.request, isbn13, reason })}
            onBack={goSearch}
            onSearchAllGenres={() => goResults({ ...screen.request, genre: null })}
          />
        )}

        {screen.name === 'detail' && (
          <BookDetailPage
            key={screen.isbn13}
            isbn13={screen.isbn13}
            reason={screen.reason}
            onBack={() => setScreen({ name: 'results', request: screen.request })}
            onGoSearch={goSearch}
          />
        )}
      </main>

      <SiteFooter />
    </div>
  )
}

export default App
