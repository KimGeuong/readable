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
