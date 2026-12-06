// 책 표지 (L9.1): 결과 카드 · 도서 상세가 같이 쓴다
// - 서버가 준 표지 주소(cover_url)가 있으면 지금 표지 상자 "안에" 이미지를 채운다 → 상자 크기·자리는 그대로
// - 주소가 없거나(null) · https 가 아니거나 · 불러오기 실패(onError)면 → 지금의 기본 표지(children) 그대로
// - 서버(app/covers.py)가 이미 https · 허용 호스트로 정리하지만, 화면에서도 https 인지 한 번 더 본다 (isSafeHttpsUrl)
//
// 이미지 속성
//   loading="lazy"              : 화면에 보일 때쯤 불러온다 (아래쪽 카드는 나중에)
//   referrerPolicy="no-referrer": 표지 서버에 "어느 사이트에서 왔는지"(우리 주소)를 보내지 않는다
//   alt="<제목> 표지"            : 화면 낭독기가 읽는 글자
//   (L11.5) decorative 이면 alt="" : 버튼 이름("<제목> 상세 보기")이 따로 있는 카드 안에서 표지 글자가 이름에 끼지 않게
import { useState, type ReactNode } from 'react'
import { isSafeHttpsUrl } from '../utils/url.ts'

interface Props {
  /** 서버가 준 표지 주소 (없으면 null · undefined) */
  url?: string | null
  /** 책 제목 (alt 글자에 씀) */
  title: string
  /** 지금 표지 상자의 클래스 (예: 'card-cover cover-tone-1', 'detail-cover') — 크기는 이 클래스가 정한다 */
  className: string
  /** 상자 태그: 카드는 버튼 안이라 span, 상세는 div */
  as?: 'span' | 'div'
  /** L11.5: 꾸밈 그림으로 둘지 (true 면 alt="", 기본은 "<제목> 표지") */
  decorative?: boolean
  /** 기본 표지 안의 내용 (▤ 아이콘 등). 이미지가 없을 때만 보인다 */
  children: ReactNode
}

export function BookCover({ url, ...rest }: Props) {
  const src = isSafeHttpsUrl(url) ? url! : null
  // key: 주소가 바뀌면 "실패했음" 기억을 새로 시작한다 (다른 책의 실패가 남지 않게)
  return <CoverBox key={src ?? ''} src={src} {...rest} />
}

function CoverBox({ src, title, className, as: Tag = 'span', decorative = false, children }: Omit<Props, 'url'> & { src: string | null }) {
  const [failed, setFailed] = useState(false)

  if (src && !failed) {
    return (
      <Tag className={`${className} cover-has-image`}>
        <img
          className="cover-image"
          src={src}
          alt={decorative ? '' : `${title} 표지`}
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
        />
      </Tag>
    )
  }

  // 기본 표지: 지금 모양 그대로 (장식이라 화면 낭독기는 건너뜀)
  return (
    <Tag className={className} aria-hidden="true">
      {children}
    </Tag>
  )
}
