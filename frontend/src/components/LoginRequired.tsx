// "로그인이 필요해요" 안내 상자 (로그인 L1)
// 내 책장 화면(로그인 전), 그리고 10단계의 ♡ 버튼(로그인 전)에서 같이 쓴다.
// 버튼 두 개: 로그인(주 버튼) · 회원가입(보조 버튼). 성공하면 원래 하던 일로 돌아가는 것은 App 이 맡는다.

interface Props {
  title: string
  description: string
  onLogin: () => void
  onSignup: () => void
}

export function LoginRequired({ title, description, onLogin, onSignup }: Props) {
  return (
    <div className="login-required" role="status">
      <div className="state-icon" aria-hidden="true">
        ♡
      </div>
      <h2 className="status-title">{title}</h2>
      <p className="status-desc">{description}</p>
      <div className="status-actions">
        <button type="button" className="primary" onClick={onLogin}>
          로그인
        </button>
        <button type="button" className="secondary" onClick={onSignup}>
          회원가입
        </button>
      </div>
    </div>
  )
}
