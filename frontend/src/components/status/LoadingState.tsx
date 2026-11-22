// 상태 화면 1: 로딩 (기다리는 동안)
// role="status": 화면 낭독기가 "추천 책을 찾고 있어요"를 읽어준다

interface Props {
  message: string
  /** 카드 모양의 회색 자리표시를 몇 개 보여줄지 (0이면 안 보임) */
  skeletonCount?: number
}

export function LoadingState({ message, skeletonCount = 0 }: Props) {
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
              <span className="skeleton-line wide" />
              <span className="skeleton-line" />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
