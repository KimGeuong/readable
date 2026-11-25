// 상태 화면 1: 로딩 (기다리는 동안)
// role="status" + aria-live="polite": 화면 낭독기가 "추천 책을 찾고 있어요"를 읽어준다
// 디자인 v2: 가운데 [스피너 + 문구] → 아래에 회색 자리표시(스켈레톤)
//   - 결과 화면: 카드 모양(표지 + 글줄 3개)을 skeletonCount 개
//   - 상세 화면: 상세 모양(표지 + 제목·정보 줄 + 아래 두 칸) 1개  ← 디자인 v2에서 새로 추가
// 회색 자리표시는 꾸밈이라 화면 낭독기에서 숨긴다 (aria-hidden)
//
// L3(로딩 보완, 작업지시서 3-6)에서 추가 — 쓰는 화면만 켠다 (지금은 추천 결과 화면만. 상세 로딩은 그대로)
//   - description: 스피너 아래 안내 문장
//   - progressBar: 움직이는 로딩바 (진행률 없음 = 몇 % 인지 모르므로 숫자를 보이지 않음). 꾸밈이라 aria-hidden
//   - slowNotice: SLOW_NOTICE_MS(5초)가 지나도 아직 기다리는 중이면 덧붙이는 안내.
//       같은 role="status" 상자 안에 나타나서 화면 낭독기가 읽어 준다. 오류가 아니다 (10초 제한은 그대로)
//       로딩 화면이 새로 나타날 때마다(다시 시도 포함) 처음부터 다시 잰다
import { useEffect, useState } from 'react'

/** 지연 안내를 보여 줄 때까지 기다리는 시간 (작업지시서 3-6: 5초, 상수 하나) */
export const SLOW_NOTICE_MS = 5_000

interface Props {
  message: string
  /** 카드 모양의 회색 자리표시를 몇 개 보여줄지 (0이면 안 보임) */
  skeletonCount?: number
  /** true 면 상세 화면 모양의 회색 자리표시를 보여줌 */
  detailSkeleton?: boolean
  /** L3: 스피너 아래 안내 문장 (없으면 안 보임) */
  description?: string
  /** L3: 움직이는 로딩바를 보일지 */
  progressBar?: boolean
  /** L3: 5초가 지나도 기다리는 중이면 덧붙일 문장 (없으면 안 보임) */
  slowNotice?: string
}

export function LoadingState({
  message,
  skeletonCount = 0,
  detailSkeleton = false,
  description,
  progressBar = false,
  slowNotice,
}: Props) {
  const [slow, setSlow] = useState(false)

  useEffect(() => {
    if (!slowNotice) return
    const timer = setTimeout(() => setSlow(true), SLOW_NOTICE_MS)
    return () => clearTimeout(timer) // 응답이 와서 로딩 화면이 사라지면 타이머도 끔
  }, [slowNotice])

  return (
    <div className="status status-loading" role="status" aria-live="polite">
      <div className="status-head">
        <span className="spinner" aria-hidden="true" />
        <p className="status-title">{message}</p>
      </div>

      {progressBar && (
        <div className="loading-bar" aria-hidden="true">
          <span className="loading-bar-fill" />
        </div>
      )}

      {description && <p className="status-desc loading-desc">{description}</p>}
      {slowNotice && slow && <p className="status-desc loading-slow">{slowNotice}</p>}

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
