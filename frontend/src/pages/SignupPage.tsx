// 화면: 회원가입 (로그인 L1, 와이어프레임 08 — 이메일 칸 대신 아이디 칸)
// 아이디(규칙 안내) → 닉네임 → 비밀번호 → 비밀번호 확인 → 안내 확인 체크(필수) → [가입하기]
//
// - 규칙은 utils/authRules.ts (백엔드와 같음). 화면은 "미리 안내"만 하고, 최종 검사는 서버가 한다.
// - 칸을 벗어나거나(blur) 가입하기를 눌렀을 때부터 그 칸의 오류를 보여 준다 (치는 중에는 재촉하지 않음).
// - 가입하기를 눌렀는데 틀린 칸이 있으면 첫 번째 틀린 칸으로 커서를 옮긴다.
// - 비밀번호 확인은 화면에서만 비교하고 서버로 보내지 않는다.
// - 가입에 성공하면 바로 로그인된 상태가 된다 (서버가 세션 쿠키를 줌).
// - 구글 로그인(L2): 구글은 가입이 따로 없어서 여기에도 같은 버튼을 둔다 (서버 설정이 있을 때만).
//   이 화면에는 "로그인 상태 유지" 체크가 없으므로 유지 안 함(remember=0)으로 보낸다 (결정기록 11/25 Q4).
import { useRef, useState, type FormEvent, type RefObject } from 'react'
import { signup } from '../api/index.ts'
import { GoogleButton } from '../components/GoogleButton.tsx'
import type { User } from '../types/api.ts'
import { signupErrorMessage } from '../utils/authMessage.ts'
import { isValidLoginId, isValidNickname, isValidPassword } from '../utils/authRules.ts'

interface Props {
  onSuccess: (user: User) => void
  onGoLogin: () => void
  /** D4: 위 로고 버튼 → 처음 화면(검색). App 이 머리말 로고와 같은 함수를 넘겨줌 */
  onGoHome: () => void
  /** 구글 버튼을 보일지 (/api/auth/google/enabled) */
  googleEnabled: boolean
  /** 구글로 떠나기 직전 (돌아갈 화면·담을 책 저장) */
  onGoogleStart: () => void
}

type FieldName = 'loginId' | 'nickname' | 'password' | 'confirm' | 'agreed'
const FIELD_ORDER: FieldName[] = ['loginId', 'nickname', 'password', 'confirm', 'agreed']

export function SignupPage({ onSuccess, onGoLogin, onGoHome, googleEnabled, onGoogleStart }: Props) {
  const [loginId, setLoginId] = useState('')
  const [nickname, setNickname] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [touched, setTouched] = useState<Partial<Record<FieldName, boolean>>>({})
  const [submitted, setSubmitted] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [duplicateId, setDuplicateId] = useState<string | null>(null) // 서버가 "이미 사용 중"이라고 한 아이디
  const [formError, setFormError] = useState<string | null>(null)

  // 칸마다 손잡이 (틀린 칸으로 커서를 옮길 때 사용)
  const loginIdRef = useRef<HTMLInputElement>(null)
  const nicknameRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)
  const confirmRef = useRef<HTMLInputElement>(null)
  const agreedRef = useRef<HTMLInputElement>(null)

  const trimmedId = loginId.trim()

  // 칸마다 지금 틀린 이유 (없으면 null)
  const problems: Record<FieldName, string | null> = {
    loginId: !isValidLoginId(trimmedId)
      ? '영어 소문자와 숫자로 4~20자를 입력해 주세요'
      : duplicateId === trimmedId
        ? '이미 사용 중인 아이디예요'
        : null,
    nickname: !isValidNickname(nickname) ? '2~20자로 입력해 주세요 (줄바꿈·보이지 않는 문자는 쓸 수 없어요)' : null,
    password: !isValidPassword(password) ? '8~64자로 입력해 주세요' : null,
    confirm: confirm === '' ? '비밀번호를 한 번 더 입력해 주세요' : confirm !== password ? '비밀번호가 서로 달라요' : null,
    agreed: !agreed ? '안내를 확인하고 체크해 주세요' : null,
  }

  /** 이 칸의 오류를 지금 보여 줄지 */
  const shown = (field: FieldName) => ((touched[field] || submitted) && problems[field]) || null
  const touch = (field: FieldName) => () => setTouched((t) => ({ ...t, [field]: true }))

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (submitting) return
    setSubmitted(true)
    setFormError(null)
    const firstBad = FIELD_ORDER.find((f) => problems[f])
    if (firstBad) {
      const refOf = { loginId: loginIdRef, nickname: nicknameRef, password: passwordRef, confirm: confirmRef, agreed: agreedRef }
      refOf[firstBad].current?.focus()
      return
    }
    setSubmitting(true)
    try {
      const user = await signup({ login_id: trimmedId, password, nickname: nickname.trim() })
      onSuccess(user)
    } catch (err) {
      const failure = signupErrorMessage(err)
      if (failure.field === 'login_id') {
        setDuplicateId(trimmedId)
        loginIdRef.current?.focus()
      } else {
        setFormError(failure.text)
      }
      setSubmitting(false)
    }
  }

  const agreedError = shown('agreed')

  return (
    <section className="auth-page">
      <div className="auth-card">
        {/* D1 (시안 v12): 카드 위 "읽어볼래?" 로고. D2: PM 새 로고 SVG
            D4 (PM 12/04): 이 화면엔 머리말이 없어서 로고를 "처음 화면으로" 버튼으로. 버튼 이름은 aria-label, 그림은 꾸밈(alt="") */}
        <button type="button" className="auth-home-link" aria-label="읽어볼래 처음 화면으로" onClick={onGoHome}>
          <img className="auth-logo" src="/readable_logo.svg" alt="" width={307} height={74} />
        </button>
        <p className="section-eyebrow">MEMBERSHIP · 회원가입</p>
        <h1>회원가입</h1>
        <p className="auth-desc">아이디와 닉네임만 있으면 가입할 수 있어요.</p>

        <form onSubmit={handleSubmit} noValidate>
          <Field
            id="signup-login-id"
            label="아이디"
            type="text"
            autoComplete="username"
            value={loginId}
            onChange={setLoginId}
            onBlur={touch('loginId')}
            inputRef={loginIdRef}
            hint="영어 소문자와 숫자 4~20자 (예: reader01)"
            error={shown('loginId')}
          />
          <Field
            id="signup-nickname"
            label="닉네임"
            type="text"
            autoComplete="nickname"
            value={nickname}
            onChange={setNickname}
            onBlur={touch('nickname')}
            inputRef={nicknameRef}
            hint="화면에 보이는 이름이에요. 2~20자"
            error={shown('nickname')}
          />
          <Field
            id="signup-password"
            label="비밀번호"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={setPassword}
            onBlur={touch('password')}
            inputRef={passwordRef}
            hint="8~64자"
            error={shown('password')}
          />
          <Field
            id="signup-confirm"
            label="비밀번호 확인"
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={setConfirm}
            onBlur={touch('confirm')}
            inputRef={confirmRef}
            error={shown('confirm')}
          />

          {/* 개인정보 안내 (작업지시서 3-7. ※ 최종 문구는 팀 회의에서 확정)
              L11.2: 회원이 남긴 추천 반응도 저장하므로 "추천 반응"을 더함 (안 바꾸면 사실과 다른 안내, 결정기록 L11.2 ⑦)
              L11.4: 회원이 버튼으로 저장한 취향도 저장하므로 "저장한 취향"을 더함 (결정기록 L11.4 ⑥) */}
          <div className="auth-notice" id="signup-notice">
            읽어볼래는 아이디, 닉네임, 암호화된 비밀번호, 내 서재 목록, 추천 반응, 저장한 취향만 저장해요. 이메일과 전화번호는
            받지 않아요.
          </div>
          <label className="checkbox-line">
            <input
              ref={agreedRef}
              type="checkbox"
              checked={agreed}
              onChange={(e) => {
                setAgreed(e.target.checked)
                setTouched((t) => ({ ...t, agreed: true }))
              }}
              aria-invalid={agreedError ? true : undefined}
              aria-describedby={agreedError ? 'signup-notice signup-agreed-error' : 'signup-notice'}
            />
            <span>위 안내를 확인했어요 (필수)</span>
          </label>
          {agreedError && (
            <small id="signup-agreed-error" className="field-error">
              {agreedError}
            </small>
          )}

          <button type="submit" className="primary auth-submit" disabled={submitting}>
            {submitting ? '가입하는 중…' : '가입하기'}
          </button>

          {formError && (
            <p className="auth-error" role="alert">
              {formError}
            </p>
          )}
        </form>

        {googleEnabled && <GoogleButton remember={false} onBeforeLeave={onGoogleStart} />}

        <p className="auth-switch">
          이미 계정이 있으신가요?{' '}
          <button type="button" className="link-button" onClick={onGoLogin}>
            로그인
          </button>
        </p>
      </div>
    </section>
  )
}

interface FieldProps {
  id: string
  label: string
  type: 'text' | 'password'
  autoComplete: string
  value: string
  onChange: (value: string) => void
  onBlur: () => void
  inputRef: RefObject<HTMLInputElement | null>
  /** 칸 아래 안내 (규칙) */
  hint?: string
  /** 지금 보여 줄 오류 (없으면 null) */
  error: string | null
}

/** 칸 하나: 이름표 + 입력칸 + 안내 + 오류. 화면 낭독기가 안내·오류도 함께 읽도록 aria-describedby 로 잇는다
 *  (L7: 내 정보 화면도 같은 칸 모양을 쓰도록 export 만 추가. 동작은 그대로) */
export function Field({ id, label, type, autoComplete, value, onChange, onBlur, inputRef, hint, error }: FieldProps) {
  // 오류가 보일 때는 안내(규칙)를 숨긴다: 오류 문장이 규칙을 다시 말해 주므로 같은 말이 두 번 나오지 않게
  const showHint = hint && !error
  const describedBy = [showHint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        ref={inputRef}
        type={type}
        autoComplete={autoComplete}
        autoCapitalize="none"
        spellCheck={false}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
      />
      {showHint && (
        <small id={`${id}-hint`} className="field-hint">
          {hint}
        </small>
      )}
      {error && (
        <small id={`${id}-error`} className="field-error">
          {error}
        </small>
      )}
    </div>
  )
}
