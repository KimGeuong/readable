// 화면: 내 정보 (L3 7단계, L7 4단계에서 수정 · 탈퇴 추가)
//   머리말 "○○님" → 이 화면
//   - 닉네임 · 로그인 방식("아이디 로그인 · 아이디 abc" 또는 "구글 로그인") · 계정 안내 (L3 그대로)
//   - L7: ① 닉네임 변경 ② 비밀번호 변경(아이디 회원만) ③ 회원 탈퇴(경고 + 확인 칸, 확인 전에는 버튼 막힘) ④ 로그아웃
//   - 로그인 안 했으면 "로그인이 필요해요" 안내 → 로그인·가입에 성공하면 이 화면으로 돌아온다
//   ⚠️ 비밀번호·세션 값은 서버가 주지도 않고 화면에도 없다 (UserOut 은 login_id · nickname 뿐).
//      비밀번호 칸은 모두 type="password", 실패 · 성공하면 비밀번호 칸을 비운다.
//   ⚠️ 서버가 보낸 문장은 쓰지 않고, 오류 종류만 보고 utils/authMessage.ts 에서 문장을 고른다.
import { useEffect, useRef, useState, type FormEvent, type MouseEvent, type PointerEvent } from 'react'
import { ApiError, changeNickname, changePassword, withdraw } from '../api/index.ts'
import { LoginRequired } from '../components/LoginRequired.tsx'
import type { User } from '../types/api.ts'
import {
  NICKNAME_RULE_TEXT,
  nicknameErrorMessage,
  passwordChangeErrorMessage,
  withdrawErrorMessage,
} from '../utils/authMessage.ts'
import { isValidNickname, isValidPassword } from '../utils/authRules.ts'
import { Field } from './SignupPage.tsx'

const ACCOUNT_NOTICE = '아이디 계정과 구글 계정은 서로 다른 계정이에요. 내 서재도 따로예요.'
/** 구글 회원이 탈퇴할 때 입력할 글자 (서버 WITHDRAW_CONFIRM_TEXT 와 같음) */
const WITHDRAW_CONFIRM_TEXT = '탈퇴'

interface Props {
  user: User | null
  onLogout: () => void
  onLogin: () => void
  onSignup: () => void
  /** L7: 닉네임이 바뀜 → App 이 머리말 "○○님"도 바꾼다 */
  onUserChange: (user: User) => void
  /** L7: 서버가 "로그인이 필요해요"(401) → App 이 로그인 끝남으로 처리 */
  onSessionExpired: () => void
  /** L7: 탈퇴 성공 → App 이 로그인을 풀고 홈 + "탈퇴했어요" */
  onWithdrawn: () => void
}

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.kind === 'unauthorized'

/** 로그인 방식 문장: 아이디가 있으면 아이디 로그인, 없으면(구글 회원) 구글 로그인 */
function loginMethodText(user: User): string {
  return user.login_id ? `아이디 로그인 · 아이디 ${user.login_id}` : '구글 로그인'
}

export function MyInfoPage({ user, onLogout, onLogin, onSignup, onUserChange, onSessionExpired, onWithdrawn }: Props) {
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

  const isGoogleMember = user.login_id === null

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

      <NicknameForm user={user} onUserChange={onUserChange} onSessionExpired={onSessionExpired} />
      {/* 비밀번호 변경은 아이디 회원만 (구글 회원은 비밀번호가 없음. 서버도 400으로 거절) */}
      {!isGoogleMember && <PasswordForm onSessionExpired={onSessionExpired} />}
      <WithdrawForm isGoogleMember={isGoogleMember} onSessionExpired={onSessionExpired} onWithdrawn={onWithdrawn} />

      <button type="button" className="secondary myinfo-logout" onClick={onLogout}>
        로그아웃
      </button>
    </section>
  )
}

// ---------------------------------------------------------------------------
// ① 닉네임 변경
// ---------------------------------------------------------------------------

function NicknameForm({
  user,
  onUserChange,
  onSessionExpired,
}: Pick<Props, 'onUserChange' | 'onSessionExpired'> & { user: User }) {
  const [nickname, setNickname] = useState(user.nickname)
  const [touched, setTouched] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const problem = isValidNickname(nickname) ? null : NICKNAME_RULE_TEXT
  const unchanged = nickname.trim() === user.nickname

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (submitting) return
    setTouched(true)
    setError(null)
    setDone(false)
    if (problem) {
      inputRef.current?.focus()
      return
    }
    setSubmitting(true)
    try {
      const updated = await changeNickname({ nickname: nickname.trim() })
      setNickname(updated.nickname)
      setTouched(false)
      setDone(true)
      onUserChange(updated)
    } catch (err) {
      if (isUnauthorized(err)) return onSessionExpired()
      setError(nicknameErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form className="myinfo-section myinfo-nickname-form" onSubmit={handleSubmit} noValidate aria-labelledby="myinfo-nickname-title">
      <h2 id="myinfo-nickname-title">닉네임 변경</h2>
      <Field
        id="myinfo-nickname-input"
        label="새 닉네임"
        type="text"
        autoComplete="nickname"
        value={nickname}
        onChange={(v) => {
          setNickname(v)
          setDone(false)
        }}
        onBlur={() => setTouched(true)}
        inputRef={inputRef}
        hint="화면에 보이는 이름이에요. 2~20자"
        error={touched ? problem : null}
      />
      <button type="submit" className="secondary myinfo-submit" disabled={submitting || unchanged}>
        {submitting ? '저장하는 중…' : '닉네임 저장'}
      </button>
      {done && (
        <p className="myinfo-done" role="status">
          닉네임을 바꿨어요
        </p>
      )}
      {error && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}
    </form>
  )
}

// ---------------------------------------------------------------------------
// ② 비밀번호 변경 (아이디 회원만)
// ---------------------------------------------------------------------------

type PasswordField = 'current' | 'next' | 'confirm'

function PasswordForm({ onSessionExpired }: Pick<Props, 'onSessionExpired'>) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [touched, setTouched] = useState<Partial<Record<PasswordField, boolean>>>({})
  const [submitted, setSubmitted] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const currentRef = useRef<HTMLInputElement>(null)
  const nextRef = useRef<HTMLInputElement>(null)
  const confirmRef = useRef<HTMLInputElement>(null)

  // 칸마다 지금 틀린 이유 (같은 비밀번호는 서버도 400으로 거절하지만, 화면에서 먼저 알려 줌)
  const problems: Record<PasswordField, string | null> = {
    current: current === '' ? '지금 비밀번호를 입력해 주세요' : null,
    next: !isValidPassword(next)
      ? '8~64자로 입력해 주세요'
      : next === current
        ? '지금 비밀번호와 다른 비밀번호를 입력해 주세요'
        : null,
    confirm: confirm === '' ? '새 비밀번호를 한 번 더 입력해 주세요' : confirm !== next ? '비밀번호가 서로 달라요' : null,
  }
  const shown = (f: PasswordField) => ((touched[f] || submitted) && problems[f]) || null
  const touch = (f: PasswordField) => () => setTouched((t) => ({ ...t, [f]: true }))

  function resetAll() {
    setCurrent('')
    setNext('')
    setConfirm('')
    setTouched({})
    setSubmitted(false)
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (submitting) return
    setSubmitted(true)
    setError(null)
    setDone(false)
    const firstBad = (['current', 'next', 'confirm'] as const).find((f) => problems[f])
    if (firstBad) {
      const refOf = { current: currentRef, next: nextRef, confirm: confirmRef }
      refOf[firstBad].current?.focus()
      return
    }
    setSubmitting(true)
    try {
      await changePassword({ current_password: current, new_password: next })
      resetAll() // 성공: 칸을 모두 비움 (지금 기기는 서버가 준 새 세션으로 로그인 유지)
      setDone(true)
    } catch (err) {
      if (isUnauthorized(err)) return onSessionExpired()
      setError(passwordChangeErrorMessage(err))
      // 틀린 비밀번호를 화면에 남겨 두지 않음 → 현재 비밀번호 칸을 비우고 그 칸으로
      setCurrent('')
      setTouched((t) => ({ ...t, current: false }))
      setSubmitted(false)
      currentRef.current?.focus()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form className="myinfo-section myinfo-password-form" onSubmit={handleSubmit} noValidate aria-labelledby="myinfo-password-title">
      <h2 id="myinfo-password-title">비밀번호 변경</h2>
      <p className="myinfo-section-desc">바꾸면 다른 기기에서는 모두 로그아웃돼요. 이 기기는 로그인이 유지돼요.</p>
      <Field
        id="myinfo-current-password"
        label="지금 비밀번호"
        type="password"
        autoComplete="current-password"
        value={current}
        onChange={setCurrent}
        onBlur={touch('current')}
        inputRef={currentRef}
        error={shown('current')}
      />
      <Field
        id="myinfo-new-password"
        label="새 비밀번호"
        type="password"
        autoComplete="new-password"
        value={next}
        onChange={setNext}
        onBlur={touch('next')}
        inputRef={nextRef}
        hint="8~64자"
        error={shown('next')}
      />
      <Field
        id="myinfo-new-password-confirm"
        label="새 비밀번호 확인"
        type="password"
        autoComplete="new-password"
        value={confirm}
        onChange={setConfirm}
        onBlur={touch('confirm')}
        inputRef={confirmRef}
        error={shown('confirm')}
      />
      <button type="submit" className="secondary myinfo-submit" disabled={submitting}>
        {submitting ? '바꾸는 중…' : '비밀번호 바꾸기'}
      </button>
      {done && (
        <p className="myinfo-done" role="status">
          비밀번호를 바꿨어요. 다른 기기에서는 모두 로그아웃됐어요.
        </p>
      )}
      {error && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}
    </form>
  )
}

// ---------------------------------------------------------------------------
// ③ 회원 탈퇴 (한 번 더 확인: 아이디 회원 = 비밀번호, 구글 회원 = "탈퇴" 입력)
// ---------------------------------------------------------------------------

// L7.1: [회원 탈퇴]를 누르면 바로 보내지 않고 "정말 탈퇴하시겠어요?" 창을 먼저 띄운다 (PM 요청 12/03)
//   창에서 [탈퇴하기]를 눌렀을 때만 POST /api/auth/withdraw. 그 뒤(성공 · 400 · 401 · 잠금)는 L7 그대로
//   [취소] · × · Esc · 바깥 클릭 → 창만 닫힘 (요청 0번, 입력값 그대로, 포커스는 [회원 탈퇴] 버튼)
const WITHDRAW_WARNING = '탈퇴하면 계정과 내 서재, 추천 반응, 저장한 취향이 모두 지워지고 되돌릴 수 없어요.'
const GOOGLE_WITHDRAW_WARNING = ' 구글 계정 연결도 함께 지워져요.'

function WithdrawForm({
  isGoogleMember,
  onSessionExpired,
  onWithdrawn,
}: Pick<Props, 'onSessionExpired' | 'onWithdrawn'> & { isGoogleMember: boolean }) {
  const [value, setValue] = useState('') // 아이디 회원: 비밀번호 / 구글 회원: 확인 글자
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmOpen, setConfirmOpen] = useState(false) // L7.1: 확인 창이 열려 있는지
  const inputRef = useRef<HTMLInputElement>(null)
  const withdrawButtonRef = useRef<HTMLButtonElement>(null)
  // L7.1: 보내는 중인지 바로 아는 표시. state 는 다음 그림에서야 바뀌어서, 같은 순간 두 번 누르면 둘 다 통과할 수 있음 → ref 로 막음
  const sendingRef = useRef(false)
  // L7.1: 창이 닫힐 때 포커스를 돌려줄 곳 (기본 = [회원 탈퇴] 버튼, 실패 = 입력 칸). 한 곳에서만 포커스를 옮겨 서로 덮어쓰지 않게
  const focusAfterCloseRef = useRef<'button' | 'input'>('button')

  // 확인 입력이 없으면 버튼을 막는다 (실수 · 공용 PC 탈퇴 방지. 서버도 다시 검사)
  const confirmed = isGoogleMember ? value.trim() === WITHDRAW_CONFIRM_TEXT : value !== ''

  // [회원 탈퇴] (폼 제출): 입력 검사는 그대로, 통과하면 요청 대신 확인 창만 연다
  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (submitting || !confirmed) return
    focusAfterCloseRef.current = 'button'
    setConfirmOpen(true)
  }

  // 확인 창의 [탈퇴하기]: 여기서만 탈퇴 요청을 보낸다 (L7 의 보내는 코드를 그대로 옮김)
  async function sendWithdraw() {
    if (sendingRef.current) return // 두 번 눌러도 요청 1번
    sendingRef.current = true
    setSubmitting(true)
    setError(null)
    try {
      await withdraw(isGoogleMember ? { confirm_text: value.trim() } : { password: value })
      onWithdrawn() // 이 화면은 사라지므로 상태를 더 바꾸지 않음
    } catch (err) {
      sendingRef.current = false
      setSubmitting(false)
      if (isUnauthorized(err)) return onSessionExpired()
      setError(withdrawErrorMessage(err, isGoogleMember))
      if (!isGoogleMember) setValue('') // 틀린 비밀번호를 남겨 두지 않음
      focusAfterCloseRef.current = 'input' // 창이 닫히면서 입력 칸으로 포커스
      setConfirmOpen(false)
    }
  }

  return (
    <>
    <form className="myinfo-section myinfo-withdraw-form" onSubmit={handleSubmit} noValidate aria-labelledby="myinfo-withdraw-title">
      <h2 id="myinfo-withdraw-title">회원 탈퇴</h2>
      {/* L11.4: 탈퇴하면 함께 지워지는 것을 사실대로 (L11.2 추천 반응 · L11.4 저장한 취향도 CASCADE 로 지워짐, 결정기록 L11.4 ⑥) */}
      <p className="myinfo-warning" id="myinfo-withdraw-warning">
        {WITHDRAW_WARNING}
        {isGoogleMember ? GOOGLE_WITHDRAW_WARNING : ''}
      </p>
      <div className="field">
        <label htmlFor="myinfo-withdraw-input">
          {isGoogleMember ? `확인을 위해 "${WITHDRAW_CONFIRM_TEXT}"를 입력해 주세요` : '확인을 위해 지금 비밀번호를 입력해 주세요'}
        </label>
        <input
          id="myinfo-withdraw-input"
          ref={inputRef}
          type={isGoogleMember ? 'text' : 'password'}
          autoComplete={isGoogleMember ? 'off' : 'current-password'}
          autoCapitalize="none"
          spellCheck={false}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          aria-describedby="myinfo-withdraw-warning"
        />
      </div>
      <button ref={withdrawButtonRef} type="submit" className="danger myinfo-withdraw" disabled={!confirmed || submitting}>
        {submitting ? '탈퇴하는 중…' : '회원 탈퇴'}
      </button>
      {error && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}
    </form>
    {/* L7.1: 확인 창은 열 때만 그린다 (닫혀 있을 때는 화면에 없음 → 기존 화면 · 점검에 영향 없음) */}
    {confirmOpen && (
      <WithdrawConfirmDialog
        isGoogleMember={isGoogleMember}
        submitting={submitting}
        onConfirm={sendWithdraw}
        onClose={() => setConfirmOpen(false)}
        returnFocus={() => (focusAfterCloseRef.current === 'input' ? inputRef.current : withdrawButtonRef.current)}
      />
    )}
    </>
  )
}

// ---------------------------------------------------------------------------
// ③-1 L7.1 탈퇴 확인 창: "정말 탈퇴하시겠어요?" [취소] [탈퇴하기]
//   최근 본 책 · 취향 창과 같은 HTML 기본 <dialog> + showModal()
//   - 처음 포커스는 [취소] (Enter 를 습관처럼 눌러도 탈퇴되지 않게)
//   - Esc · × · [취소] · 바깥(어두운 배경) 클릭 → 닫힘. 보내는 동안에는 닫히지 않음 (이미 보낸 요청을 취소한 것처럼 보이지 않게)
//   - 낭독기: 창 이름 = 제목(aria-labelledby), 설명 = 본문(aria-describedby)
// ---------------------------------------------------------------------------

function WithdrawConfirmDialog({
  isGoogleMember,
  submitting,
  onConfirm,
  onClose,
  returnFocus,
}: {
  isGoogleMember: boolean
  submitting: boolean
  onConfirm: () => void
  onClose: () => void
  returnFocus: () => HTMLElement | null
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  // 가장 최근 returnFocus 를 들고 있는 손잡이 (닫힐 때 부름. 실패하면 입력 칸으로 바뀌어 있음)
  const returnFocusRef = useRef(returnFocus)
  useEffect(() => {
    returnFocusRef.current = returnFocus
  })
  // 바깥에서 누르기 시작했는지 (안에서 끌다가 밖에서 떼면 닫지 않으려고, 최근 본 책 창과 같음)
  const backdropDownRef = useRef(false)

  // 열기: 모달로 띄우고, 뒤 화면 스크롤을 막고, [취소]에 포커스
  //   닫힐 때(컴포넌트가 사라질 때): 스크롤을 풀고 돌려줄 곳(버튼 또는 입력 칸)으로 포커스
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (!dialog.open) dialog.showModal()
    document.body.classList.add('modal-open')
    cancelRef.current?.focus()
    return () => {
      document.body.classList.remove('modal-open')
      returnFocusRef.current()?.focus()
    }
  }, [])

  const close = () => {
    if (!submitting) dialogRef.current?.close()
  }

  function isBackdrop(e: MouseEvent<HTMLDialogElement> | PointerEvent<HTMLDialogElement>) {
    if (e.target !== e.currentTarget) return false
    const r = e.currentTarget.getBoundingClientRect()
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
  }

  return (
    <dialog
      ref={dialogRef}
      className="withdraw-confirm"
      aria-labelledby="withdraw-confirm-title"
      aria-describedby="withdraw-confirm-desc"
      onClose={() => {
        // 보내는 동안 브라우저가 억지로 닫은 경우(크롬은 Esc 를 연달아 누르면 막기를 무시하고 닫음) → 다시 띄워 결과를 기다림
        if (submitting) dialogRef.current?.showModal()
        else onClose()
      }}
      onCancel={(e) => {
        if (submitting) e.preventDefault() // 보내는 동안 Esc 로 닫히지 않게
      }}
      onPointerDown={(e) => {
        backdropDownRef.current = isBackdrop(e)
      }}
      onClick={(e) => {
        if (backdropDownRef.current && isBackdrop(e)) close()
        backdropDownRef.current = false
      }}
    >
      <div className="withdraw-confirm-head">
        <h2 id="withdraw-confirm-title">정말 탈퇴하시겠어요?</h2>
        <button type="button" className="withdraw-confirm-close" aria-label="탈퇴 확인 닫기" onClick={close} disabled={submitting}>
          <span aria-hidden="true">×</span>
        </button>
      </div>
      <p id="withdraw-confirm-desc" className="withdraw-confirm-desc">
        {WITHDRAW_WARNING}
        {isGoogleMember ? GOOGLE_WITHDRAW_WARNING : ''}
      </p>
      <div className="withdraw-confirm-buttons">
        <button ref={cancelRef} type="button" className="secondary withdraw-confirm-cancel" onClick={close} disabled={submitting}>
          취소
        </button>
        <button type="button" className="danger withdraw-confirm-ok" onClick={onConfirm} disabled={submitting}>
          {submitting ? '탈퇴하는 중…' : '탈퇴하기'}
        </button>
      </div>
    </dialog>
  )
}
