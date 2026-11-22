// 결과 화면의 책 카드 한 장 (누르면 상세 화면으로)
import type { RecommendedBook } from '../types/api.ts'

interface Props {
  book: RecommendedBook
  /** 몇 번째 추천인지 (1부터) */
  rank: number
  onSelect: (isbn13: string) => void
}

export function BookCard({ book, rank, onSelect }: Props) {
  return (
    <li>
      {/* 카드 전체를 버튼으로 → 마우스·키보드(Tab, Enter) 모두 누를 수 있음 */}
      <button type="button" className="card" onClick={() => onSelect(book.isbn13)}>
        <span className="card-rank">{rank}</span>
        <span className="card-body">
          <span className="card-title">{book.title}</span>
          <span className="card-reason">{book.reason}</span>
          <span className="card-meta">
            추천 점수 {book.score.toFixed(2)} · 소장 도서관 {book.holdings.length}곳
          </span>
        </span>
      </button>
    </li>
  )
}
