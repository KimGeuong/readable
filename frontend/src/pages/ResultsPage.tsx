// 화면 2: 추천 결과 Top 5 카드
// 상태: 로딩 → (성공: 카드 / 결과 없음) 또는 (실패: 오류 안내)
import { useCallback } from 'react'
import { recommend } from '../api/index.ts'
import { BookCard } from '../components/BookCard.tsx'
import { EmptyState } from '../components/status/EmptyState.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { genreLabel } from '../constants/genres.ts'
import { useApi } from '../hooks/useApi.ts'
import type { RecommendRequest } from '../types/api.ts'
import { toUserMessage } from '../utils/errorMessage.ts'

interface Props {
  request: RecommendRequest
  onSelect: (isbn13: string) => void
  /** 검색 화면으로 (이전 입력 유지) */
  onBack: () => void
  /** 같은 문장으로 장르만 '전체'로 바꿔 다시 검색 */
  onSearchAllGenres: () => void
}

export function ResultsPage({ request, onSelect, onBack, onSearchAllGenres }: Props) {
  // request 가 바뀔 때만 새 요청 함수를 만든다 (useCallback)
  const load = useCallback(() => recommend(request), [request])
  const { state, retry } = useApi(load)

  return (
    <section>
      <button type="button" className="link-button" onClick={onBack}>
        ← 다시 검색
      </button>
      <h1>추천 결과</h1>
      <p className="muted">
        “{request.query}” · {genreLabel(request.genre)}
      </p>

      {state.status === 'loading' && (
        <LoadingState message="추천 책을 찾고 있어요…" skeletonCount={request.top_k ?? 5} />
      )}

      {state.status === 'error' && (
        <ErrorState
          message={toUserMessage(state.error, 'recommend')}
          onRetry={retry}
          backLabel="검색 화면으로"
          onBack={onBack}
        />
      )}

      {state.status === 'success' && state.data.books.length === 0 && (
        <EmptyState
          hasGenre={Boolean(request.genre)}
          onSearchAgain={onBack}
          onSearchAllGenres={onSearchAllGenres}
        />
      )}

      {state.status === 'success' && state.data.books.length > 0 && (
        <ol className="card-list">
          {state.data.books.map((book, i) => (
            <BookCard key={book.isbn13} book={book} rank={i + 1} onSelect={onSelect} />
          ))}
        </ol>
      )}
    </section>
  )
}
