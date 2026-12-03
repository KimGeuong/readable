// 메뉴 탭 — D3 (PM 12/03 "변경되길 원하는 메인 화면"): 탭 2개 · 머리말 "가운데"
//   책 찾기      → 검색 홈 (D1 의 "홈")
//   나만의 도서관 → 내 서재 (+ 담은 권수 배지, 예전 머리말 "내 서재 [n]" 알약을 옮김)
// - D1 의 4개 중 "나의 취향" · "추천도서"는 없앰 (김경 결정 12/03, 결정기록 D3)
//     나의 취향 → 검색 상자 "취향 선택/수정" 버튼으로 같은 모달을 연다
//     추천도서  → 결과 → 상세 "결과로 돌아가기", "다시 검색"(문장 · 취향 유지)으로 대신함
// - 머리말(SiteHeader) 안에서 그린다 (로고 · 탭 · 회원 메뉴가 한 줄)
// - 주소가 바뀌는 앱이 아니라서 <a> 대신 <button> (키보드 Enter · Space 로 누름)
// - 지금 화면의 탭: aria-current="page" + 파란 밑줄. 결과 · 상세 · 로그인 등 탭에 없는 화면은 표시 없음 (김경 결정 12/03)
// - 배지 숫자 옆 "권"은 화면에서 숨기고 낭독기만 읽는다 → "나만의 도서관 3권"

/** 지금 화면에 해당하는 탭 (해당 없으면 null) */
export type TabPlace = 'home' | 'library' | null

interface Props {
  current: TabPlace
  /** 내 서재에 담은 권수 (로그인 전 · 아직 모르면 null → 배지 없음) */
  shelfCount: number | null
  onGoHome: () => void
  onGoLibrary: () => void
}

export function SiteTabs({ current, shelfCount, onGoHome, onGoLibrary }: Props) {
  const here = (place: TabPlace) => (current === place ? ('page' as const) : undefined)

  return (
    <nav className="site-tabs" aria-label="주요 메뉴">
      <button type="button" className="site-tab" onClick={onGoHome} aria-current={here('home')}>
        책 찾기
      </button>
      <button type="button" className="site-tab" onClick={onGoLibrary} aria-current={here('library')}>
        나만의 도서관
        {shelfCount !== null && (
          <>
            {' '}
            <span className="site-count">
              {shelfCount}
              <span className="visually-hidden">권</span>
            </span>
          </>
        )}
      </button>
    </nav>
  )
}
