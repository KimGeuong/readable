// 결과 화면의 책 카드 한 장 (누르면 상세 화면으로)
// 디자인 v2: [순위 상자] [표지 자리] [제목 · 추천 이유 · 아래 줄(점수 · 소장 수 | 자세히 보기)]
//
// 카드 전체가 버튼 하나다 → 마우스·키보드(Tab, Enter) 모두 카드 어디를 눌러도 상세로 간다.
// 그래서 "자세히 보기"는 버튼이 아니라 글자 표시로만 둔다 (버튼 안에 버튼을 넣으면 HTML 규칙 위반).
import type { RecommendedBook } from '../types/api.ts'

interface Props {
  book: RecommendedBook
  /** 몇 번째 추천인지 (1부터) */
  rank: number
  /** 카드를 눌렀을 때: 책 번호 + 추천 이유 (상세 화면의 "이 책을 추천한 이유" 상자에 쓰려고 같이 넘긴다) */
  onSelect: (isbn13: string, reason: string) => void
}

export function BookCard({ book, rank, onSelect }: Props) {
  // 추천 이유가 빈 글자이거나 공백뿐이면 이유 줄을 숨긴다 (앞뒤 공백을 지운 뒤 판단)
  const reason = book.reason.trim()

  return (
    <li>
      <button type="button" className="card" onClick={() => onSelect(book.isbn13, reason)}>
        {/* 화면에는 숫자만, 화면 낭독기는 "추천 1위"로 읽는다 */}
        <span className="card-rank">
          <span className="visually-hidden">추천 </span>
          {rank}
          <span className="visually-hidden">위</span>
        </span>

        {/* 표지 자리: 지금 API에 표지 이미지가 없어서 회색 상자만 둔다. 순위마다 바탕색을 조금씩 다르게 */}
        <span className={`card-cover cover-tone-${((rank - 1) % 5) + 1}`} aria-hidden="true">
          ▤
        </span>

        <span className="card-body">
          <span className="card-title">{book.title}</span>
          {/* reason 은 글자 그대로 표시 (React가 HTML로 해석하지 않으므로 안전). 비었으면 줄 자체를 그리지 않음 */}
          {reason && <span className="card-reason">{reason}</span>}
          <span className="card-bottom">
            <span className="card-meta">
              추천 점수 {book.score.toFixed(2)} · 소장 도서관 {book.holdings.length}곳
            </span>
            <span className="card-more">
              자세히 보기 <span aria-hidden="true">→</span>
            </span>
          </span>
        </span>
      </button>
    </li>
  )
}
