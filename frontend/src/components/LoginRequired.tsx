// "로그인이 필요해요" 안내 상자 (로그인 L1)
// - 내 책장 화면(로그인 전)
// - ♡ 버튼을 로그인 전에 눌렀을 때 (focusOnShow + onClose: 나타나면 상자로 커서를 옮기고, "닫기" 버튼을 둠)
// 버튼: 로그인(주 버튼) · 회원가입(보조 버튼) [· 닫기]. 성공하면 원래 하던 일로 돌아가는 것은 App 이 맡는다.
import { useEffect, useId, useRef } from 'react'

interface Props {
  title: string
  description: string
  onLogin: () => void
  onSignup: () => void
  /** 있으면 "닫기" 버튼을 보여 준다 */
  onClose?: () => void
  /** true 면 나타날 때 이 상자로 커서(초점)를 옮기고 화면을 이 상자까지 움직인다 */
  focusOnShow?: boolean
}

export function LoginRequired({ title, description, onLogin, onSignup, onClose, focusOnShow = false }: Props) {
  const boxRef = useRef<HTMLDivElement>(null)
  const titleId = useId() // 화면에 이 상자가 두 개 있어도 id 가 겹치지 않게

  useEffect(() => {
    if (!focusOnShow) return
    boxRef.current?.focus()
    boxRef.current?.scrollIntoView({ block: 'nearest' })
  }, [focusOnShow, title])

  return (
    <div
      ref={boxRef}
      className="login-required"
      role="status"
      tabIndex={focusOnShow ? -1 : undefined}
      aria-labelledby={titleId}
    >
      <div className="state-icon" aria-hidden="true">
        ♡
      </div>
      <h2 className="status-title" id={titleId}>
        {title}
      </h2>
      <p className="status-desc">{description}</p>
      <div className="status-actions">
        <button type="button" className="primary" onClick={onLogin}>
          로그인
        </button>
        <button type="button" className="secondary" onClick={onSignup}>
          회원가입
        </button>
        {onClose && (
          <button type="button" className="link-button" onClick={onClose}>
            닫기
          </button>
        )}
      </div>
    </div>
  )
}
