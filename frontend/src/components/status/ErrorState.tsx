// 상태 화면 3: 요청 실패
// role="alert": 화면 낭독기가 바로 읽어준다
// 서버의 자세한 오류 내용은 보여주지 않고, utils/errorMessage.ts 가 만든 사용자용 문장만 보여준다
// 디자인 v2: 가운데 [! 아이콘 상자] → 제목 → 설명 → 버튼 (다시 시도는 canRetry 일 때만)
import type { UserMessage } from '../../utils/errorMessage.ts'

interface Props {
  message: UserMessage
  onRetry: () => void
  /** 다른 길로 빠져나가는 버튼 (예: 다시 검색, 결과로 돌아가기) */
  backLabel: string
  onBack: () => void
}

export function ErrorState({ message, onRetry, backLabel, onBack }: Props) {
  return (
    <div className="status status-error" role="alert">
      <div className="state-icon" aria-hidden="true">
        !
      </div>
      <h2 className="status-title">{message.title}</h2>
      <p className="status-desc">{message.description}</p>
      <div className="status-actions">
        {message.canRetry && (
          <button type="button" className="primary" onClick={onRetry}>
            다시 시도
          </button>
        )}
        <button type="button" className={message.canRetry ? 'secondary' : 'primary'} onClick={onBack}>
          {backLabel}
        </button>
      </div>
    </div>
  )
}
