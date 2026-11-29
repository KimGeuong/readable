// 로그인·회원가입 실패 → 화면에 보여 줄 문장 (로그인 L1)
// ⚠️ 서버가 보낸 문장(detail)을 그대로 쓰지 않고, 에러 종류(kind)만 보고 여기서 고른다.
//    (서버 내부 정보가 화면에 나오지 않게 하는 기존 규칙과 같음. utils/errorMessage.ts 참고)
import { ApiError, type ApiErrorKind } from '../api/errors.ts'

const NETWORK = '서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.'
const SERVER = '일시적인 오류가 생겼어요. 잠시 후 다시 시도해 주세요.'

function kindOf(error: unknown): ApiErrorKind {
  return error instanceof ApiError ? error.kind : 'server'
}

/** 로그인 실패 문장 */
export function loginErrorMessage(error: unknown): string {
  switch (kindOf(error)) {
    case 'unauthorized':
      // 아이디가 없는지, 비밀번호가 틀렸는지 알려 주지 않는다 (서버와 같은 문장)
      return '아이디 또는 비밀번호가 틀렸어요'
    case 'too_many':
      return '로그인 시도가 너무 많아요. 10분 뒤에 다시 시도해 주세요.'
    case 'validation':
      return '아이디와 비밀번호를 확인해 주세요'
    case 'network':
    case 'timeout': // L3: 시간 초과가 따로 나뉘어도 로그인 문장은 L2까지와 같게
      return NETWORK
    default:
      return SERVER
  }
}

/** 회원가입 실패: 아이디 칸에 붙일지(field), 폼 전체에 보여 줄지 */
export interface SignupFailure {
  field: 'login_id' | null
  text: string
}

// ---------- L7: 내 정보 화면 (닉네임 · 비밀번호 변경 · 탈퇴) ----------
//   401(로그인이 끝남)은 화면이 따로 처리한다 (로그인 안 한 내 정보 화면으로). 여기서는 그 밖의 실패 문장만

export const NICKNAME_RULE_TEXT = '2~20자로 입력해 주세요 (줄바꿈·보이지 않는 문자는 쓸 수 없어요)'
const WRONG_CURRENT_PASSWORD = '현재 비밀번호가 틀렸어요'
const PASSWORD_LOCKED = '비밀번호를 여러 번 틀렸어요. 10분 뒤에 다시 시도해 주세요.'

/** 공통: 연결 실패 · 시간 초과 · 서버 오류 */
function commonMessage(kind: ApiErrorKind): string {
  return kind === 'network' || kind === 'timeout' ? NETWORK : SERVER
}

/** 닉네임 변경 실패 */
export function nicknameErrorMessage(error: unknown): string {
  const kind = kindOf(error)
  return kind === 'validation' ? NICKNAME_RULE_TEXT : commonMessage(kind)
}

/** 비밀번호 변경 실패 (400 = 현재 비밀번호 틀림. 같은 비밀번호 · 구글 회원은 화면이 미리 막음) */
export function passwordChangeErrorMessage(error: unknown): string {
  const kind = kindOf(error)
  if (kind === 'bad_request') return WRONG_CURRENT_PASSWORD
  if (kind === 'too_many') return PASSWORD_LOCKED
  if (kind === 'validation') return '입력한 내용을 확인해 주세요'
  return commonMessage(kind)
}

/** 탈퇴 실패 (400 = 아이디 회원은 비밀번호 틀림, 구글 회원은 확인 글자 틀림) */
export function withdrawErrorMessage(error: unknown, isGoogleMember: boolean): string {
  const kind = kindOf(error)
  if (kind === 'bad_request') return isGoogleMember ? "'탈퇴'를 정확히 입력해 주세요" : WRONG_CURRENT_PASSWORD
  if (kind === 'too_many') return PASSWORD_LOCKED
  if (kind === 'validation') return '입력한 내용을 확인해 주세요'
  return commonMessage(kind)
}

export function signupErrorMessage(error: unknown): SignupFailure {
  switch (kindOf(error)) {
    case 'conflict':
      return { field: 'login_id', text: '이미 사용 중인 아이디예요' }
    case 'validation':
      return { field: null, text: '입력한 내용을 확인해 주세요' }
    case 'network':
    case 'timeout': // L3: 회원가입 문장도 L2까지와 같게
      return { field: null, text: NETWORK }
    default:
      return { field: null, text: SERVER }
  }
}
