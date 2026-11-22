// 앱 전체: "지금 어떤 화면인지"를 기억하고, 화면 3개를 바꿔 끼운다
//
//   검색(search) ──추천 받기──▶ 결과(results) ──카드 클릭──▶ 상세(detail)
//        ▲                         │  ▲                          │
//        └────── 다시 검색 ─────────┘  └────── 결과로 돌아가기 ────┘
import { useState } from 'react'
import { BookDetailPage } from './pages/BookDetailPage.tsx'
import { ResultsPage } from './pages/ResultsPage.tsx'
import { SearchPage } from './pages/SearchPage.tsx'
import type { RecommendRequest } from './types/api.ts'

/** 지금 보여줄 화면과, 그 화면에 필요한 정보 */
type Screen =
  | { name: 'search' }
  | { name: 'results'; request: RecommendRequest }
  | { name: 'detail'; request: RecommendRequest; isbn13: string }

function App() {
  const [screen, setScreen] = useState<Screen>({ name: 'search' })
  // 마지막 검색 내용 (다시 검색할 때 입력칸에 채워 두기)
  const [lastRequest, setLastRequest] = useState<RecommendRequest | null>(null)

  function goResults(request: RecommendRequest) {
    setLastRequest(request)
    setScreen({ name: 'results', request })
  }

  return (
    <main className="container">
      {screen.name === 'search' && <SearchPage initial={lastRequest} onSearch={goResults} />}

      {screen.name === 'results' && (
        <ResultsPage
          request={screen.request}
          onSelect={(isbn13) => setScreen({ name: 'detail', request: screen.request, isbn13 })}
          onBack={() => setScreen({ name: 'search' })}
        />
      )}

      {screen.name === 'detail' && (
        <BookDetailPage
          isbn13={screen.isbn13}
          onBack={() => setScreen({ name: 'results', request: screen.request })}
        />
      )}
    </main>
  )
}

export default App
