// 모든 화면 아래에 보이는 꼬리말(푸터)
// D1 (시안 v12): 어두운 띠 모양만 시안에서 가져옴. 글자는 우리 서비스 문구 그대로
//   도서관 링크(개인정보처리방침 · 서비스문의 · 찾아오시는길 · 사이트맵) · 주소 · 전화는 넣지 않음
//   (도서관 공식 사이트로 오해하지 않게, 김경 결정 12/02)
// D2 (PM 12/03): 로고에 쓴 폰트의 출처 표기 한 줄 (폰트 라이선스가 출처 표기를 요청함)
// D4 (PM 12/04 "AI 윤리 안내 문구"): 가운데 줄 = 운영 주체 안내("공식 서비스가 아닙니다") + 마포중앙도서관 홈페이지 링크 1개
//   12/02 결정은 이렇게 바꿈: 링크는 공식 홈페이지 1개만, 바로 앞 문장이 "공식 서비스가 아님"을 밝힘 (김경 결정 12/04)
//   링크는 기존 HomepageLink 그대로 (https 주소만 · 새 탭 · noopener noreferrer · 낭독기에 "새 탭에서 열림")
//   주소는 L10 상수 LOAN_LIBRARY 를 다시 씀 (주소를 복사하지 않음)
import { FOOTER_SERVICE_NOTE } from '../constants/notices.ts'
import { LOAN_LIBRARY } from '../utils/availability.ts'
import { HomepageLink } from './HomepageLink.tsx'

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <p>© 읽어볼래 · 취향으로 발견하는 도서 추천</p>
      <p className="site-footer-notice">
        {FOOTER_SERVICE_NOTE} <HomepageLink url={LOAN_LIBRARY.homepage} label={LOAN_LIBRARY.name} />
      </p>
      <p className="site-footer-font">본 서비스에는 ㈜여기어때컴퍼니가 제공한 &apos;여기어때 잘난체 2&apos;이 적용되어 있습니다.</p>
    </footer>
  )
}
