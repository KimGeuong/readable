// D1 (시안 v12): 머리말 아래 메뉴 탭 4개 — 홈 · 나의 취향 · 추천도서 · 나만의 도서관
// - 머리말(.site-header) "밖"의 별도 <nav> 로 둔다 → 머리말 버튼 목록 점검과 탭 점검을 따로 볼 수 있음
// - 주소가 바뀌는 앱이 아니라서 <a> 대신 <button> (머리말과 같은 방식, 키보드 Enter · Space 로 누름)
// - 연결 (D1 1단계 계획 · 김경 승인 12/02)
//     홈           → 검색 홈
//     나의 취향    → 취향 모달 (예전 머리말 "취향으로 찾기"와 같은 동작. 화면이 아니라서 aria-current 대신 aria-haspopup="dialog")
//     추천도서     → 마지막 추천 결과 (아직 없으면 홈)
//     나만의 도서관 → 내 서재
// - 지금 화면의 탭: aria-current="page" + 파란 밑줄

/** 지금 화면에 해당하는 탭 (해당 없으면 null) */
export type TabPlace = 'home' | 'results' | 'library' | null

interface Props {
  current: TabPlace
  onGoHome: () => void
  /** 취향 모달 열기 (opener = 누른 탭, 모달이 닫히면 여기로 포커스) */
  onOpenPreferences: (opener: HTMLElement) => void
  /** 마지막 추천 결과로 (없으면 홈) */
  onGoResults: () => void
  onGoLibrary: () => void
}

export function SiteTabs({ current, onGoHome, onOpenPreferences, onGoResults, onGoLibrary }: Props) {
  const here = (place: TabPlace) => (current === place ? ('page' as const) : undefined)

  return (
    <nav className="site-tabs" aria-label="주요 메뉴">
      <div className="site-tabs-inner">
        <button type="button" className="site-tab" onClick={onGoHome} aria-current={here('home')}>
          홈
        </button>
        <button type="button" className="site-tab" onClick={(e) => onOpenPreferences(e.currentTarget)} aria-haspopup="dialog">
          나의 취향
        </button>
        <button type="button" className="site-tab" onClick={onGoResults} aria-current={here('results')}>
          추천도서
        </button>
        <button type="button" className="site-tab" onClick={onGoLibrary} aria-current={here('library')}>
          나만의 도서관
        </button>
      </div>
    </nav>
  )
}
