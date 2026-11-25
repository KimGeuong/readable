// 회원가입 입력 규칙 (로그인 L1, 작업지시서 3-1)
// ⚠️ backend/app/schemas.py 의 SignupRequest 와 같은 규칙이어야 한다. 서버가 최종으로 검사하고,
//    화면은 이 규칙으로 "미리" 안내만 한다 (9단계). 가짜 API(mock.ts)도 이 규칙으로 422를 흉내 낸다.

export const LOGIN_ID_MIN = 4
export const LOGIN_ID_MAX = 20
export const PASSWORD_MIN = 8
export const PASSWORD_MAX = 64
export const NICKNAME_MIN = 2
export const NICKNAME_MAX = 20

/**
 * 글자 수 (파이썬 len() 과 같은 방식)
 * JavaScript 의 'abc'.length 는 이모지 '🙂' 를 2로 센다. 파이썬은 1로 센다.
 * [...text] 로 나누면 한 글자씩(코드 포인트) 나뉘어 파이썬과 같아진다.
 */
export function charCount(text: string): number {
  return [...text].length
}

/** 아이디: 영어 소문자 a-z 와 숫자 0-9 만, 4~20자 (처음부터 끝까지 전체 일치) */
export function isValidLoginId(loginId: string): boolean {
  return /^[a-z0-9]{4,20}$/.test(loginId)
}

/** 비밀번호: 8~64자. 앞뒤 공백을 지우지 않고 그대로 센다 */
export function isValidPassword(password: string): boolean {
  const n = charCount(password)
  return n >= PASSWORD_MIN && n <= PASSWORD_MAX
}

// 닉네임에 쓸 수 없는 문자 (백엔드 NICKNAME_FORBIDDEN_CATEGORIES 와 같음)
//   \p{Cc} 제어 문자(줄바꿈·탭) / \p{Cf} 보이지 않는 서식 문자(폭 없는 공백, 글자 방향 뒤집기)
//   \p{Zl} \p{Zp} 줄 나눔·문단 나눔 문자
//   L3: 추가 질문의 직접 입력도 같은 규칙을 쓴다 (utils/preferenceRules.ts) → 내보내기만 추가
export const NICKNAME_FORBIDDEN = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u

/** 닉네임: 앞뒤 공백을 지운 뒤 2~20자, 쓸 수 없는 문자 없음 */
export function isValidNickname(nickname: string): boolean {
  const trimmed = nickname.trim()
  const n = charCount(trimmed)
  return n >= NICKNAME_MIN && n <= NICKNAME_MAX && !NICKNAME_FORBIDDEN.test(trimmed)
}
