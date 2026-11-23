// 모든 화면 위에 보이는 머리말(헤더)
// - 왼쪽: 로고(▤ 읽어볼래) → 누르면 검색 화면으로
// - 오른쪽: "책 찾기" 버튼 하나만 → 누르면 검색 화면으로
// ※ 로그인 · 회원가입 · 내 책장 버튼은 이번(디자인 1단계)에는 만들지 않는다.
//   아직 동작하지 않는 버튼을 보여 주지 않기 위해서다 (작업지시서 0장).

interface Props {
  /** 검색 화면으로 가기 (이전에 입력한 문장·장르는 그대로 남음) */
  onGoSearch: () => void
}

export function SiteHeader({ onGoSearch }: Props) {
  return (
    <header className="site-header">
      <div className="site-header-inner">
        {/* 페이지 주소가 바뀌는 앱이 아니라서 <a> 대신 <button>을 쓴다 (키보드 Enter·Space로도 누를 수 있음) */}
        <button type="button" className="brand" onClick={onGoSearch} aria-label="읽어볼래 처음 화면으로">
          <span className="brand-icon" aria-hidden="true">
            ▤
          </span>
          읽어볼래
        </button>

        <nav aria-label="사이트 메뉴">
          <button type="button" className="site-nav-button" onClick={onGoSearch}>
            책 찾기
          </button>
        </nav>
      </div>
    </header>
  )
}
