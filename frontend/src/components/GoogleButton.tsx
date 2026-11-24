// 구글 로그인 버튼 (L2, 작업지시서 3-6)
// [── 또는 ──] → [G 구글로 계속하기] → 작은 안내 "구글 계정의 고유 번호와 이름만 받아요…"
//
// - 이 부품은 /api/auth/google/enabled 가 true 일 때만 화면에 넣는다 (누를 수 없는 버튼을 만들지 않음).
// - 진짜 링크(<a href>)라서 누르면 브라우저가 서버의 start 주소로 이동한다 → 서버가 구글 화면으로 보냄.
//   (axios 로 부르지 않는 이유: 구글 로그인 화면은 페이지 이동으로만 갈 수 있음)
// - 이동 직전에 onBeforeLeave 로 "돌아갈 화면·담으려던 책"을 저장한다 (utils/googleReturn.ts).
// - G 마크는 구글 로그인 버튼 안내에 맞춘 네 가지 색 G 를 SVG 로 직접 그림 (외부 이미지를 불러오지 않음).
import { googleStartUrl } from '../api/index.ts'

interface Props {
  /** "로그인 상태 유지" 체크 값 (회원가입 화면은 체크가 없어서 false) */
  remember: boolean
  onBeforeLeave: () => void
}

export function GoogleButton({ remember, onBeforeLeave }: Props) {
  return (
    <div className="google-login">
      <p className="auth-divider">
        <span>또는</span>
      </p>
      <a className="google-button" href={googleStartUrl(remember)} onClick={onBeforeLeave}>
        <GoogleMark />
        <span>구글로 계속하기</span>
      </a>
      <p className="google-notice">구글 계정의 고유 번호와 이름만 받아요. 이메일은 저장하지 않아요.</p>
    </div>
  )
}

/** 구글 G 마크 (장식이라 화면 낭독기는 읽지 않음: 버튼 글자 "구글로 계속하기"로 충분) */
function GoogleMark() {
  return (
    <svg className="google-mark" viewBox="0 0 48 48" width="18" height="18" aria-hidden="true" focusable="false">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  )
}
