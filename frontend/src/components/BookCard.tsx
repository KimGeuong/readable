// 결과 화면의 책 카드 한 장 (누르면 상세 화면으로)
// 디자인 v2: [순위 상자] [표지 자리] [제목 · 추천 이유 · 아래 줄(소장 수 | 자세히 보기)]
// L5 보완(PM 확정 11/26): 추천 점수 숫자는 화면에 보이지 않는다. 점수는 서버가 순서를 정할 때만 쓰고,
//   화면은 서버가 준 순서 그대로 그린다 (화면에서 다시 정렬하지 않음). API 의 score 칸은 그대로 있음.
//
// 카드 전체가 버튼 하나다 → 마우스·키보드(Tab, Enter) 모두 카드 어디를 눌러도 상세로 간다.
// 그래서 "자세히 보기"는 버튼이 아니라 글자 표시로만 둔다 (버튼 안에 버튼을 넣으면 HTML 규칙 위반).
//
// 로그인 L1: ♡ 내 책장 버튼은 카드 버튼 "안"이 아니라 같은 li 안에 "나란히"(형제) 둔다.
//   화면에서는 CSS(.card-save)로 카드 오른쪽 위에 겹쳐 보이게 위치만 맞춘다.
//   ♡를 눌러도 상세 화면으로 가지 않는다 (카드 버튼과 다른 버튼이라서).
import type { RecommendedBook } from '../types/api.ts'
import { SaveButton } from './SaveButton.tsx'

interface Props {
  book: RecommendedBook
  /** 몇 번째 추천인지 (1부터) */
  rank: number
  /** 카드를 눌렀을 때: 책 번호 + 추천 이유 (상세 화면의 "이 책을 추천한 이유" 상자에 쓰려고 같이 넘긴다) */
  onSelect: (isbn13: string, reason: string) => void
  /** 내 책장에 담겨 있는지 */
  saved: boolean
  /** 담기·빼기 요청 중인지 */
  saving: boolean
  onToggleSave: (isbn13: string) => void
}

export function BookCard({ book, rank, onSelect, saved, saving, onToggleSave }: Props) {
  // 추천 이유가 빈 글자이거나 공백뿐이면 이유 줄을 숨긴다 (앞뒤 공백을 지운 뒤 판단)
  const reason = book.reason.trim()

  return (
    <li className="card-item">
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
            <span className="card-meta">소장 도서관 {book.holdings.length}곳</span>
            <span className="card-more">
              자세히 보기 <span aria-hidden="true">→</span>
            </span>
          </span>
        </span>
      </button>

      <SaveButton
        saved={saved}
        busy={saving}
        onClick={() => onToggleSave(book.isbn13)}
        className="card-save"
      />
    </li>
  )
}
