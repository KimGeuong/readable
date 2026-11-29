// 모든 화면 위에 보이는 머리말(헤더)
// - 왼쪽: 로고(▤ 읽어볼래) → 누르면 검색 화면으로
// - 오른쪽 (로그인 L1)
//     로그인 전: 책 찾기 · 취향으로 찾기 · ♡ 내 책장 · 로그인 · 회원가입
//     로그인 후: 책 찾기 · 취향으로 찾기 · ♡ 내 책장 (권수) · ○○님 · 로그아웃
//     ("취향으로 찾기"는 L3 6단계에서 추가. L3 7단계: "○○님"은 글자가 아니라 버튼 → 누르면 내 정보)
//     L6-2 3단계: "취향으로 찾기"는 설문 화면이 아니라 홈 위 취향 모달을 연다 (다른 화면이면 홈으로 온 뒤).
//       화면(페이지)이 아니라서 aria-current 대신 aria-haspopup="dialog"
// - 지금 보고 있는 화면의 메뉴에는 aria-current="page" (화면 낭독기가 "현재 페이지"라고 읽음)
// - 550px 이하에서는 메뉴가 로고 아래 줄로 내려간다 (가로로 넘치지 않게)
// - 로그인 후에는 아이디가 아니라 닉네임(○○님)을 보여 준다 → 아이디가 없는 구글 회원(L2)도 그대로
import type { User } from '../types/api.ts'

export type HeaderPlace = 'search' | 'myinfo' | 'bookshelf' | 'login' | 'signup' | 'other'

interface Props {
  user: User | null
  /** 내 책장에 담은 권수 (아직 모르면 null → 숫자를 안 보임) */
  shelfCount: number | null
  /** 지금 화면 */
  current: HeaderPlace
  /** 검색 화면으로 가기 (이전에 입력한 문장·장르는 그대로 남음) */
  onGoSearch: () => void
  /** L6-2: 취향 모달 열기 (opener = 누른 버튼, 닫히면 여기로 포커스. 적용한 취향 · 문장은 그대로) */
  onOpenPreferences: (opener: HTMLElement) => void
  /** L3: "○○님" → 내 정보 */
  onGoMyInfo: () => void
  onGoBookshelf: () => void
  onGoLogin: () => void
  onGoSignup: () => void
  onLogout: () => void
}

export function SiteHeader({
  user,
  shelfCount,
  current,
  onGoSearch,
  onOpenPreferences,
  onGoMyInfo,
  onGoBookshelf,
  onGoLogin,
  onGoSignup,
  onLogout,
}: Props) {
  const here = (place: HeaderPlace) => (current === place ? ('page' as const) : undefined)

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

        <nav className="site-nav" aria-label="사이트 메뉴">
          <button type="button" className="site-nav-button" onClick={onGoSearch} aria-current={here('search')}>
            책 찾기
          </button>
          <button type="button" className="site-nav-button" onClick={(e) => onOpenPreferences(e.currentTarget)} aria-haspopup="dialog">
            취향으로 찾기
          </button>
          <button type="button" className="site-nav-button" onClick={onGoBookshelf} aria-current={here('bookshelf')}>
            <span aria-hidden="true">♡</span> 내 책장
            {user && shelfCount !== null && (
              <>
                {' '}
                ({shelfCount}
                <span className="visually-hidden">권</span>)
              </>
            )}
          </button>

          {user ? (
            <>
              {/* 닉네임이 길면 줄임표(…)로 자르고, 마우스를 올리면 전체가 보임
                  L3 7단계: 누르면 내 정보 (글자 → 버튼. 화면 낭독기에는 "○○님, 내 정보"로 읽힘) */}
              <button
                type="button"
                className="site-nav-button site-user"
                title={`${user.nickname}님`}
                onClick={onGoMyInfo}
                aria-current={here('myinfo')}
                aria-describedby="site-user-hint"
              >
                <span className="site-user-name">{user.nickname}</span>님
              </button>
              <span id="site-user-hint" className="visually-hidden">
                내 정보 보기
              </span>
              <button type="button" className="site-nav-button" onClick={onLogout}>
                로그아웃
              </button>
            </>
          ) : (
            <>
              <button type="button" className="site-nav-button" onClick={onGoLogin} aria-current={here('login')}>
                로그인
              </button>
              <button
                type="button"
                className="site-nav-button site-nav-strong"
                onClick={onGoSignup}
                aria-current={here('signup')}
              >
                회원가입
              </button>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
