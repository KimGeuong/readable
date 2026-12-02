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
//
// L9: 추천 이유 아래에 해시태그 줄 (예: #본격 추리 #성장 #치유). 서버가 고른 순서 그대로, 최대 3개
//   - 카드 전체가 버튼이라 해시태그도 버튼 · 링크가 아닌 글자(span)로만 (눌러서 검색은 이번 범위 밖)
//   - 글자는 React 가 글자 그대로 넣는다 (HTML 로 해석하지 않음 → 이상한 글자가 와도 안전)
//   - 빈 목록이면 줄 자체를 그리지 않는다 ([샘플] 책)
//
// L9.1: 표지 자리에 실제 표지 (BookCover). 주소가 없거나 불러오기 실패면 지금 회색 상자 그대로
//
// L10: 아래 줄 위에 대출 상태 한 줄 (예: "대출 가능 (조회 기준) · 12월 2일 10:05")
//   - 카드 전체가 버튼이라 글자(span)로만. 도서관 링크 · 안내 문구는 카드 밖(결과 화면 아래)에 한 번만
//   - "소장 도서관 n곳"(.card-meta)과는 다른 줄 (기존 글자 그대로)
//   - availability 가 undefined 면 "대출 상태 확인 중…" (추천 결과 카드는 그대로 보임)
import type { AvailabilityItem, RecommendedBook } from '../types/api.ts'
import { loanText, safeStatus } from '../utils/availability.ts'
import { BookCover } from './BookCover.tsx'
import { SaveButton } from './SaveButton.tsx'

/** 카드 하나에 보일 해시태그 최대 개수 (서버 app/hashtags.py 의 MAX_HASHTAGS 와 같은 값, 화면에서도 한 번 더 자름) */
const MAX_HASHTAGS = 3

interface Props {
  book: RecommendedBook
  /** 몇 번째 추천인지 (1부터) */
  rank: number
  /** 카드를 눌렀을 때: 책 번호 + 상세 화면용 추천 이유 (상세 화면의 "이 책을 추천한 이유" 상자에 쓰려고 같이 넘긴다)
   *  L9.3: reason_detail 이 있으면 그것(1~2문장), 없으면(null · 옛 응답) 카드의 reason
   *  L11.2: 몇 번째 카드였는지(rank)도 같이 넘긴다 (상세의 반응 버튼이 순위를 함께 저장) */
  onSelect: (isbn13: string, reason: string, rank: number) => void
  /** 내 책장에 담겨 있는지 */
  saved: boolean
  /** 담기·빼기 요청 중인지 */
  saving: boolean
  onToggleSave: (isbn13: string) => void
  /** L10: 대출 상태. undefined = 조회 중, null = 결과 없음(상태 확인 불가) */
  availability?: AvailabilityItem | null
}

export function BookCard({ book, rank, onSelect, saved, saving, onToggleSave, availability }: Props) {
  // L10: 조회 중이면 "loading", 아니면 상태 4가지 중 하나 (CSS 색과 ui-check 가 이 값을 봄)
  const loanStatus = availability === undefined ? 'loading' : safeStatus(availability)
  // 추천 이유가 빈 글자이거나 공백뿐이면 이유 줄을 숨긴다 (앞뒤 공백을 지운 뒤 판단)
  const reason = book.reason.trim()
  // L9.3: 상세 화면에 넘길 이유. 빈 글자("")는 "숨김"이라 그대로 넘긴다 (?? 는 null · undefined 일 때만 reason 으로)
  const detailReason = (book.reason_detail ?? book.reason).trim()
  // 해시태그: 빈 글자는 빼고 최대 3개 (칸이 없는 옛 서버 응답이면 빈 목록으로)
  const hashtags = (book.hashtags ?? []).filter((tag) => tag.trim() !== '').slice(0, MAX_HASHTAGS)

  return (
    <li className="card-item">
      <button type="button" className="card" onClick={() => onSelect(book.isbn13, detailReason, rank)}>
        {/* 화면에는 숫자만, 화면 낭독기는 "추천 1위"로 읽는다 */}
        <span className="card-rank">
          <span className="visually-hidden">추천 </span>
          {rank}
          <span className="visually-hidden">위</span>
        </span>

        {/* 표지: L9.1 서버가 준 표지 주소가 있으면 이미지, 없거나 실패하면 지금의 회색 상자(순위마다 바탕색 조금씩 다르게) */}
        <BookCover url={book.cover_url} title={book.title} className={`card-cover cover-tone-${((rank - 1) % 5) + 1}`}>
          ▤
        </BookCover>

        <span className="card-body">
          <span className="card-title">{book.title}</span>
          {/* reason 은 글자 그대로 표시 (React가 HTML로 해석하지 않으므로 안전). 비었으면 줄 자체를 그리지 않음 */}
          {reason && <span className="card-reason">{reason}</span>}
          {hashtags.length > 0 && (
            <span className="card-tags">
              {hashtags.map((tag, i) => (
                <span className="card-tag" key={`${i}-${tag}`}>
                  {tag}
                </span>
              ))}
            </span>
          )}
          <span className="card-loan" data-status={loanStatus}>
            {loanText(availability)}
          </span>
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
