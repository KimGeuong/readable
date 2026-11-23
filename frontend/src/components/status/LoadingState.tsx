// 상태 화면 1: 로딩 (기다리는 동안)
// role="status" + aria-live="polite": 화면 낭독기가 "추천 책을 찾고 있어요"를 읽어준다
// 디자인 v2: 가운데 [스피너 + 문구] → 아래에 회색 자리표시(스켈레톤)
//   - 결과 화면: 카드 모양(표지 + 글줄 3개)을 skeletonCount 개
//   - 상세 화면: 상세 모양(표지 + 제목·정보 줄 + 아래 두 칸) 1개  ← 디자인 v2에서 새로 추가
// 회색 자리표시는 꾸밈이라 화면 낭독기에서 숨긴다 (aria-hidden)

interface Props {
  message: string
  /** 카드 모양의 회색 자리표시를 몇 개 보여줄지 (0이면 안 보임) */
  skeletonCount?: number
  /** true 면 상세 화면 모양의 회색 자리표시를 보여줌 */
  detailSkeleton?: boolean
}

export function LoadingState({ message, skeletonCount = 0, detailSkeleton = false }: Props) {
  return (
    <div className="status status-loading" role="status" aria-live="polite">
      <div className="status-head">
        <span className="spinner" aria-hidden="true" />
        <p className="status-title">{message}</p>
      </div>

      {skeletonCount > 0 && (
        <ul className="skeleton-list" aria-hidden="true">
          {Array.from({ length: skeletonCount }, (_, i) => (
            <li key={i} className="skeleton-card">
              <span className="skeleton skeleton-cover" />
              <span className="skeleton-copy">
                <span className="skeleton skeleton-line" style={{ width: '65%' }} />
                <span className="skeleton skeleton-line" style={{ width: '95%' }} />
                <span className="skeleton skeleton-line" style={{ width: '80%' }} />
              </span>
            </li>
          ))}
        </ul>
      )}

      {detailSkeleton && (
        <div className="skeleton-detail" aria-hidden="true">
          <div className="skeleton-detail-top">
            <span className="skeleton skeleton-detail-cover" />
            <span className="skeleton-copy">
              <span className="skeleton skeleton-line" style={{ width: '40%' }} />
              <span className="skeleton skeleton-line tall" style={{ width: '75%' }} />
              <span className="skeleton skeleton-line" style={{ width: '55%' }} />
              <span className="skeleton skeleton-line block" />
            </span>
          </div>
          <div className="skeleton-detail-split">
            <span className="skeleton skeleton-box" />
            <span className="skeleton skeleton-box" />
          </div>
        </div>
      )}
    </div>
  )
}
