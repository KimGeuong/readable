// 화면 2: 추천 결과 Top 5 카드
import { useEffect, useState } from 'react'
import { recommend } from '../api/index.ts'
import { BookCard } from '../components/BookCard.tsx'
import { genreLabel } from '../constants/genres.ts'
import type { RecommendedBook, RecommendRequest } from '../types/api.ts'

interface Props {
  request: RecommendRequest
  onSelect: (isbn13: string) => void
  onBack: () => void
}

export function ResultsPage({ request, onSelect, onBack }: Props) {
  // null = 아직 응답 전
  const [books, setBooks] = useState<RecommendedBook[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  // 화면이 처음 나타날 때(또는 request가 바뀔 때) 추천을 요청
  useEffect(() => {
    let ignore = false // 응답이 오기 전에 화면을 떠나면 결과를 무시하기 위한 표시
    recommend(request)
      .then((res) => {
        if (!ignore) setBooks(res.books)
      })
      .catch(() => {
        if (!ignore) setError('추천을 불러오지 못했어요.')
      })
    return () => {
      ignore = true
    }
  }, [request])

  return (
    <section>
      <button type="button" className="link-button" onClick={onBack}>
        ← 다시 검색
      </button>
      <h1>추천 결과</h1>
      <p className="muted">
        “{request.query}” · {genreLabel(request.genre)}
      </p>

      {/* R3에서 로딩 / 결과 없음 / 실패 화면을 제대로 만들 예정. 지금은 최소한의 문구만 */}
      {error && <p>{error}</p>}
      {!error && books === null && <p className="muted">불러오는 중…</p>}
      {books !== null && books.length === 0 && <p>조건에 맞는 책이 없어요.</p>}

      {books !== null && books.length > 0 && (
        <ol className="card-list">
          {books.map((book, i) => (
            <BookCard key={book.isbn13} book={book} rank={i + 1} onSelect={onSelect} />
          ))}
        </ol>
      )}
    </section>
  )
}
