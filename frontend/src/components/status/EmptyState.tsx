// 상태 화면 2: 결과 없음 (요청은 성공했지만 조건에 맞는 책이 0권)
// 디자인 v2: 가운데 [⌕ 아이콘 상자] → 제목 → 안내 → 버튼 (다시 검색 / 장르를 골랐을 때만 "장르 상관없이 다시 찾기")

interface Props {
  /** 장르를 골랐는지 (골랐다면 "장르 상관없이 다시 찾기" 버튼을 보여줌) */
  hasGenre: boolean
  onSearchAgain: () => void
  onSearchAllGenres: () => void
}

export function EmptyState({ hasGenre, onSearchAgain, onSearchAllGenres }: Props) {
  return (
    <div className="status status-empty" role="status">
      <div className="state-icon" aria-hidden="true">
        ⌕
      </div>
      <h2 className="status-title">조건에 맞는 숨은 책을 찾지 못했어요</h2>
      <ul className="status-tips">
        <li>다른 단어나 더 짧은 문장으로 적어 보세요.</li>
        {hasGenre && <li>장르를 &lsquo;전체&rsquo;로 바꾸면 더 많은 책을 찾을 수 있어요.</li>}
      </ul>
      <div className="status-actions">
        <button type="button" className="primary" onClick={onSearchAgain}>
          다시 검색
        </button>
        {hasGenre && (
          <button type="button" className="secondary" onClick={onSearchAllGenres}>
            장르 상관없이 다시 찾기
          </button>
        )}
      </div>
    </div>
  )
}
