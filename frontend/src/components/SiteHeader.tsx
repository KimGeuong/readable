// 모든 화면 위에 보이는 머리말(헤더)
// D3 (PM 12/03 "변경되길 원하는 메인 화면"): 한 줄 3칸 = 왼쪽 로고 · 가운데 메뉴 탭 · 오른쪽 회원 메뉴
//   읽는 순서(Tab 키 순서)도 왼쪽 → 가운데 → 오른쪽
// - 왼쪽: 로고 → 누르면 검색 화면으로
//     D1 (시안 v12): "읽어볼래?" 로고 이미지. 마포 로고는 쓰지 않음(김경 결정 12/02)
//     D2 (PM 12/03): 로고를 PM 이 준 SVG(public/readable_logo.svg, 글자가 그림으로 바뀐 파일이라 폰트 없이 보임)로 교체
//     이미지는 꾸밈(alt="")이고, 화면 낭독기 · 점검용 글자 "읽어볼래"를 숨겨 둔다 (aria-label 은 그대로)
// - 가운데: 메뉴 탭 [책 찾기] [나만의 도서관 n] (components/SiteTabs.tsx)
//     D3: 예전 머리말 오른쪽 "책 찾기 · 내 서재" 버튼은 탭과 같아서 없앰. "내 서재" 권수 알약은 탭 배지로 옮김
// - 오른쪽 회원 메뉴 (로그인 L1)
//     로그인 전: 로그인 · 회원가입
//     로그인 후: ○○님 · 로그아웃  ("○○님"은 버튼 → 누르면 내 정보, L3 7단계)
//     지금 보고 있는 화면의 메뉴에는 aria-current="page" (화면 낭독기가 "현재 페이지"라고 읽음)
// - 550px 이하: 1줄 = 로고 + 회원 메뉴, 2줄 = 탭 2개 (김경 결정 12/03, index.css)
// - 로그인 후에는 아이디가 아니라 닉네임(○○님)을 보여 준다 → 아이디가 없는 구글 회원(L2)도 그대로
import type { User } from '../types/api.ts'
import { SiteTabs, type TabPlace } from './SiteTabs.tsx'

/** 회원 메뉴 중 지금 화면 (해당 없으면 'other') */
export type HeaderPlace = 'myinfo' | 'login' | 'signup' | 'other'

interface Props {
  user: User | null
  /** 내 서재에 담은 권수 (아직 모르면 null → 숫자를 안 보임) */
  shelfCount: number | null
  /** 지금 화면: 회원 메뉴 표시용 */
  current: HeaderPlace
  /** 지금 화면: 메뉴 탭 표시용 */
  tab: TabPlace
  /** 검색 화면으로 가기 (이전에 입력한 문장·취향은 그대로 남음) */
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
  tab,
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

        {/* D3: 가운데 메뉴 탭. 배지는 로그인했고 권수를 알 때만 */}
        <SiteTabs
          current={tab}
          shelfCount={user ? shelfCount : null}
          onGoHome={onGoSearch}
          onGoLibrary={onGoBookshelf}
        />

        <nav className="site-nav" aria-label="회원 메뉴">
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
