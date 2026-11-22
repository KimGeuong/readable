// 도서관 홈페이지 링크 (안전한 주소만)
// - https:// 로 시작하는 주소만 링크로 만든다
// - 새 탭으로 연다 (target="_blank")
// - rel="noopener noreferrer": 새 탭의 사이트가 원래 탭(우리 앱)을 조작하거나
//   어디서 왔는지 알아내지 못하게 막는다 (새 탭 링크의 기본 보안 설정)
import { isSafeHttpsUrl } from '../utils/url.ts'

interface Props {
  url: string
  /** 링크 글자 (예: 도서관 이름) */
  label: string
}

export function HomepageLink({ url, label }: Props) {
  if (!isSafeHttpsUrl(url)) {
    // 안전하지 않거나 비어 있는 주소 → 링크 없이 이름만
    return (
      <span>
        {label} <span className="muted">(홈페이지 링크 없음)</span>
      </span>
    )
  }
  return (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {label} 홈페이지
      <span aria-hidden="true"> ↗</span>
      <span className="visually-hidden"> (새 탭에서 열림)</span>
    </a>
  )
}
