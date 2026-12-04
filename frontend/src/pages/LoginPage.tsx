// 화면: 로그인 (로그인 L1, 와이어프레임 07 · 넥슨 로그인 구조 참고)
// [제목] → 아이디 → 비밀번호 → 로그인 상태 유지 → [로그인] → 실패 문장 → "아직 계정이 없으신가요? 회원가입"
//
// - 아이디·비밀번호 규칙(글자 수 등)은 여기서 검사하지 않는다. 서버가 규칙에 안 맞는 값도
//   "아이디 또는 비밀번호가 틀렸어요"로 답하므로, 화면도 빈 칸만 막는다.
// - 아이디는 앞뒤 공백을 지우고 보낸다 (아이디에는 공백이 있을 수 없음). 비밀번호는 입력한 그대로.
// - 실패하면 비밀번호 칸을 비우고 그 칸으로 커서를 옮긴다.
// - 구글 로그인(L2): [로그인] 아래 "또는" 줄 → "구글로 계속하기". 서버의 구글 설정이 있을 때만 보인다
//   (googleEnabled). "로그인 상태 유지" 체크 값을 그대로 구글 로그인에도 쓴다.
import { useRef, useState, type FormEvent } from 'react'
import { login } from '../api/index.ts'
import { GoogleButton } from '../components/GoogleButton.tsx'
import type { User } from '../types/api.ts'
import { loginErrorMessage } from '../utils/authMessage.ts'

interface Props {
  /** 로그인 성공 (App 이 원래 화면으로 돌려보낸다) */
  onSuccess: (user: User) => void
  onGoSignup: () => void
  /** D4: 위 로고 버튼 → 처음 화면(검색). App 이 머리말 로고와 같은 함수를 넘겨줌 */
  onGoHome: () => void
  /** 구글 버튼을 보일지 (/api/auth/google/enabled) */
  googleEnabled: boolean
  /** 구글로 떠나기 직전 (돌아갈 화면·담을 책 저장) */
  onGoogleStart: () => void
}

export function LoginPage({ onSuccess, onGoSignup, onGoHome, googleEnabled, onGoogleStart }: Props) {
  const [loginId, setLoginId] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const passwordRef = useRef<HTMLInputElement>(null)

  const trimmedId = loginId.trim()
  const canSubmit = trimmedId !== '' && password !== '' && !submitting

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault() // 페이지 새로고침 막기
    if (!canSubmit) return
    setSubmitting(true)
    setError(null)
    try {
      const user = await login({ login_id: trimmedId, password, remember })
      onSuccess(user)
    } catch (err) {
      setError(loginErrorMessage(err))
      setPassword('') // 틀린 비밀번호를 화면에 남겨 두지 않음
      passwordRef.current?.focus()
      setSubmitting(false)
    }
  }

  return (
    <section className="auth-page">
      <div className="auth-card">
        {/* D1 (시안 v12): 카드 위 "읽어볼래?" 로고. D2: PM 새 로고 SVG
            D4 (PM 12/04): 이 화면엔 머리말이 없어서 로고를 "처음 화면으로" 버튼으로. 버튼 이름은 aria-label, 그림은 꾸밈(alt="") */}
        <button type="button" className="auth-home-link" aria-label="읽어볼래 처음 화면으로" onClick={onGoHome}>
          <img className="auth-logo" src="/readable_logo.svg" alt="" width={307} height={74} />
        </button>
        <p className="section-eyebrow">MEMBERSHIP · 로그인</p>
        <h1>로그인</h1>
        <p className="auth-desc">로그인하면 마음에 드는 책을 내 서재에 담아 둘 수 있어요.</p>

        <form onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label htmlFor="login-id">아이디</label>
            <input
              id="login-id"
              name="username"
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus
              value={loginId}
              onChange={(e) => setLoginId(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="login-password">비밀번호</label>
            <input
              id="login-password"
              ref={passwordRef}
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <label className="checkbox-line">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            <span>
              로그인 상태 유지 <span className="muted">(14일 동안. 공용 컴퓨터에서는 체크하지 마세요)</span>
            </span>
          </label>

          <button type="submit" className="primary auth-submit" disabled={!canSubmit}>
            {submitting ? '로그인 중…' : '로그인'}
          </button>

          {/* 실패 문장: 화면 낭독기가 바로 읽도록 role="alert". 실패 이유는 하나로 통일 */}
          {error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}
        </form>

        {googleEnabled && <GoogleButton remember={remember} onBeforeLeave={onGoogleStart} />}

        <p className="auth-switch">
          아직 계정이 없으신가요?{' '}
          <button type="button" className="link-button" onClick={onGoSignup}>
            회원가입
          </button>
        </p>
      </div>
    </section>
  )
}
