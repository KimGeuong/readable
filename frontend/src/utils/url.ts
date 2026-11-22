// 링크 안전 검사
// 도서관 홈페이지 주소는 외부 데이터라서 그대로 링크로 만들면 위험할 수 있다.
//   예: 'javascript:alert(1)' 같은 주소는 누르면 코드가 실행됨
// 그래서 https:// 로 시작하는 정상 주소만 링크로 만든다.

export function isSafeHttpsUrl(value: string | null | undefined): boolean {
  if (!value) return false
  try {
    // URL 로 해석해 보고, 프로토콜이 정확히 https: 인지 확인
    return new URL(value).protocol === 'https:'
  } catch {
    return false // 주소 형식이 아니면 링크로 만들지 않음
  }
}
