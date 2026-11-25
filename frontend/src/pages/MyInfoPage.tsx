// 화면: 내 정보 (L3 7단계, 작업지시서 3-7). 새 API 없이 /api/auth/me 로 받은 로그인 정보만 보여 준다
//   머리말 "○○님" → 이 화면
//   - 닉네임 · 로그인 방식("아이디 로그인 · 아이디 abc" 또는 "구글 로그인") · 계정 안내 · 로그아웃
//   - 수정 · 탈퇴는 없음 (작업지시서 0장: 이번에 하지 않음)
//   - 로그인 안 했으면 "로그인이 필요해요" 안내 → 로그인·가입에 성공하면 이 화면으로 돌아온다
//   ⚠️ 비밀번호·세션 값은 서버가 주지도 않고 화면에도 없다 (UserOut 은 login_id · nickname 뿐)
import { LoginRequired } from '../components/LoginRequired.tsx'
import type { User } from '../types/api.ts'

const ACCOUNT_NOTICE = '아이디 계정과 구글 계정은 서로 다른 계정이에요. 내 책장도 따로예요.'

interface Props {
  user: User | null
  onLogout: () => void
  onLogin: () => void
  onSignup: () => void
}

/** 로그인 방식 문장: 아이디가 있으면 아이디 로그인, 없으면(구글 회원) 구글 로그인 */
function loginMethodText(user: User): string {
  return user.login_id ? `아이디 로그인 · 아이디 ${user.login_id}` : '구글 로그인'
}

export function MyInfoPage({ user, onLogout, onLogin, onSignup }: Props) {
  if (!user) {
    return (
      <section className="myinfo myinfo-logged-out">
        <h1>내 정보</h1>
        <LoginRequired
          title="내 정보를 보려면 로그인이 필요해요"
          description="로그인하면 닉네임과 로그인 방식을 볼 수 있어요."
          onLogin={onLogin}
          onSignup={onSignup}
        />
      </section>
    )
  }

  return (
    <section className="auth-card myinfo">
      <h1>내 정보</h1>
      <dl className="myinfo-list">
        <div>
          <dt>닉네임</dt>
          <dd className="myinfo-nickname">{user.nickname}</dd>
        </div>
        <div>
          <dt>로그인 방식</dt>
          <dd className="myinfo-method">{loginMethodText(user)}</dd>
        </div>
      </dl>
      <p className="auth-notice myinfo-notice">{ACCOUNT_NOTICE}</p>
      <button type="button" className="secondary myinfo-logout" onClick={onLogout}>
        로그아웃
      </button>
    </section>
  )
}
