// 모든 화면 위에 보이는 머리말(헤더)
// - 왼쪽: 로고 → 누르면 검색 화면으로
//     D1 (시안 v12): "읽어볼래?" 로고 이미지. 마포 로고는 쓰지 않음(김경 결정 12/02)
//     D2 (PM 12/03): 로고를 PM 이 준 SVG(public/readable_logo.svg, 글자가 그림으로 바뀐 파일이라 폰트 없이 보임)로 교체
//     이미지는 꾸밈(alt="")이고, 화면 낭독기 · 점검용 글자 "읽어볼래"를 숨겨 둔다 (aria-label 은 그대로)
// - 오른쪽 (로그인 L1)
//     로그인 전: 책 찾기 · 내 서재 · 로그인 · 회원가입
//     로그인 후: 책 찾기 · 내 서재 (권수) · ○○님 · 로그아웃
//     ("○○님"은 버튼 → 누르면 내 정보, L3 7단계)
//     D1: "취향으로 찾기"는 머리말 아래 메뉴 탭 "나의 취향"으로 옮김 (components/SiteTabs.tsx, 시안과 같음)
//     D1: "♡ 내 책장" → "내 서재" (김경 결정 12/02). 권수는 파란 알약 안 숫자, "권"은 화면 낭독기용 글자
// - 지금 보고 있는 화면의 메뉴에는 aria-current="page" (화면 낭독기가 "현재 페이지"라고 읽음)
// - 550px 이하에서는 메뉴가 로고 아래 줄로 내려간다 (가로로 넘치지 않게)
// - 로그인 후에는 아이디가 아니라 닉네임(○○님)을 보여 준다 → 아이디가 없는 구글 회원(L2)도 그대로
import type { User } from '../types/api.ts'

export type HeaderPlace = 'search' | 'myinfo' | 'bookshelf' | 'login' | 'signup' | 'other'

interface Props {
  user: User | null
  /** 내 서재에 담은 권수 (아직 모르면 null → 숫자를 안 보임) */
  shelfCount: number | null
  /** 지금 화면 */
  current: HeaderPlace
  /** 검색 화면으로 가기 (이전에 입력한 문장·장르는 그대로 남음) */
  onGoSearch: () => void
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
          <img className="brand-wordmark" src="/readable_logo.svg" alt="" width={307} height={74} />
          <span className="visually-hidden">읽어볼래</span>
        </button>

        <nav className="site-nav" aria-label="사이트 메뉴">
          <button type="button" className="site-nav-button" onClick={onGoSearch} aria-current={here('search')}>
            책 찾기
          </button>
          <button type="button" className="site-nav-button" onClick={onGoBookshelf} aria-current={here('bookshelf')}>
            내 서재
            {user && shelfCount !== null && (
              <>
                {' '}
                <span className="site-count">
                  {shelfCount}
                  <span className="visually-hidden">권</span>
                </span>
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
