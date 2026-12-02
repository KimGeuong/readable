// ♡ 내 서재 담기 버튼 (로그인 L1. D1: "내 책장" → "내 서재", 김경 결정 12/02)
// - 담겨 있지 않으면 "♡ 내 서재에 담기", 담겨 있으면 "♥ 내 서재에 담김"
// - aria-pressed: 켜고 끄는 버튼이라는 뜻 (화면 낭독기가 "눌림 / 안 눌림"으로 읽음). 다시 누르면 내 서재에서 빠짐
// - 처리 중(busy)에는 잠시 누를 수 없게 해서 두 번 요청되지 않게 한다
// - 하트 모양은 꾸밈이라 화면 낭독기에서 숨긴다
// ⚠️ 결과 카드에서는 카드 버튼 "안"이 아니라 "옆"(같은 li 안의 형제)에 둔다. 버튼 안에 버튼은 HTML 규칙 위반

interface Props {
  saved: boolean
  busy: boolean
  onClick: () => void
  /** 놓이는 곳에 맞춘 모양 (예: 'card-save', 'detail-save') */
  className?: string
}

export function SaveButton({ saved, busy, onClick, className = '' }: Props) {
  return (
    <button
      type="button"
      className={`save-button ${saved ? 'is-saved' : ''} ${className}`.trim()}
      aria-pressed={saved}
      disabled={busy}
      onClick={onClick}
    >
      <span className="save-icon" aria-hidden="true">
        {saved ? '♥' : '♡'}
      </span>{' '}
      <span className="save-label">{saved ? '내 서재에 담김' : '내 서재에 담기'}</span>
    </button>
  )
}
