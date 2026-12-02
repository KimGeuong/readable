// 추천 반응 버튼 3개 (L11.2): 별로예요 / 보통이에요 / 좋아요 — 도서 상세 화면의 ♡ 옆
//
// 규칙 (작업지시서 0장 · 결정기록 L11.2 ③ ④ ⑤)
//   - 회원 전용: 로그인 전에 누르면 저장하지 않고 로그인 안내만 (로그인 뒤 자동으로 이어서 저장하지 않음)
//   - 고른 버튼은 눌린 모양(aria-pressed=true). 같은 버튼을 다시 누르면 취소, 다른 버튼을 누르면 바꿈
//   - 눌린 모양은 서버가 "저장했어요"라고 답한 "뒤에만" 바꾼다
//       → 실패하면 원래 모양이 그대로 남는다 (= 되돌림. 성공처럼 보였다가 사라지는 일이 없음) + 화면 위 알림
//   - 보내는 동안에는 버튼 3개를 모두 잠가서 요청이 겹치지 않게 한다 (♡ 의 busy 와 같은 방식)
//   - 상세가 뜰 때 로그인 상태면 이 책의 내 반응을 불러온다. 불러오기에 실패하면 "고른 것 없음"으로 두고 조용히 넘어감
//   - 반응 기능이 실패해도 상세 화면 · ♡ 는 그대로 (이 컴포넌트 안에서만 처리)
//
// 아이콘: 새 패키지 없이 SVG 를 코드에 직접 (GoogleButton 과 같은 방식). 꾸밈이라 화면 낭독기에서는 숨기고,
//   버튼 이름은 숨긴 글자(visually-hidden)로 "별로예요 · 보통이에요 · 좋아요"라고 읽게 한다
import { useEffect, useRef, useState } from 'react'
import { ApiError, deleteFeedback, getFeedback, putFeedback } from '../api/index.ts'
import type { Reaction } from '../types/api.ts'

interface Props {
  isbn13: string
  /** 결과 화면에서 몇 번째로 보였는지 (1~5). 결과에서 연 상세가 아니면 null */
  rank: number | null
  loggedIn: boolean
  /** 로그인 전에 누름 · 그사이 로그인이 끝남 → 로그인 안내 상자 */
  onLoginRequired: () => void
  /** 서버가 "로그인이 필요해요"(401)라고 함 → 앱 전체를 로그인 전 상태로 */
  onSessionExpired: () => void
  /** 화면 위 알림 (null = 지우기). 실패 알림은 role=alert */
  onNotice: (text: string | null) => void
}

/** 화면 순서: 별로예요 → 보통이에요 → 좋아요 (PM 확정 이름) */
const REACTIONS: { value: Reaction; label: string }[] = [
  { value: 'negative', label: '별로예요' },
  { value: 'neutral', label: '보통이에요' },
  { value: 'positive', label: '좋아요' },
]

/** 엄지 모양 (위로 향한 엄지). 별로예요는 아래로, 보통이에요는 옆으로 돌려서 같은 그림을 쓴다 */
const THUMB_UP = 'M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3'
const ROTATE: Record<Reaction, string | undefined> = {
  positive: undefined,
  neutral: 'rotate(90 12 12)', // 옆으로 누운 엄지 = 보통
  negative: 'translate(0 24) scale(1 -1)', // 아래로 향한 엄지 (위아래만 뒤집음)
}

function ReactionIcon({ kind, on }: { kind: Reaction; on: boolean }) {
  return (
    <svg className="reaction-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path
        d={THUMB_UP}
        transform={ROTATE[kind]}
        fill={on ? 'currentColor' : 'none'}
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.kind === 'unauthorized'

/** 저장 · 취소 실패 → 알림 문장 (서버 문장을 그대로 쓰지 않음, ♡ 와 같은 말투) */
function reactionErrorText(error: unknown, cancelling: boolean): string {
  const kind = error instanceof ApiError ? error.kind : 'server'
  if (kind === 'network' || kind === 'timeout') return '서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.'
  if (kind === 'not_found') return '책 정보를 찾을 수 없어서 반응을 남기지 못했어요.'
  return cancelling ? '반응을 취소하지 못했어요. 잠시 후 다시 시도해 주세요.' : '반응을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.'
}

/** 서버 규칙(1~5 정수)에 맞을 때만 순위를 보낸다 (아니면 null) */
const validRank = (rank: number | null) => (rank !== null && Number.isInteger(rank) && rank >= 1 && rank <= 5 ? rank : null)

/**
 * ⚠️ 부르는 쪽은 key 에 로그인 상태를 넣어서, 로그인 · 로그아웃할 때마다 이 컴포넌트를 새로 만든다
 *   (예: key={loggedIn ? 'member' : 'guest'}). 그래서 다른 회원의 반응이 잠깐이라도 남아 보이지 않는다.
 *   상세 화면은 책마다 새로 만들어지므로(App 의 key={isbn13}) 책이 바뀌어도 처음부터 시작
 */
export function ReactionButtons({ isbn13, rank, loggedIn, onLoginRequired, onSessionExpired, onNotice }: Props) {
  const [reaction, setReaction] = useState<Reaction | null>(null) // 서버에 저장된 내 반응 (모르거나 없으면 null)
  const [loading, setLoading] = useState(loggedIn) // 내 반응 불러오는 중 (회원이면 처음부터 불러옴)
  const [sending, setSending] = useState(false) // 저장 · 취소 보내는 중
  // 화면이 다시 그려지기 전에 두 번 눌러도 한 번만 보내도록 바로 바뀌는 표시 (state 는 다음 그리기 때 바뀜)
  const sendingRef = useRef(false)
  // 이 버튼들이 아직 화면에 있는지 → 다른 책 · 다른 로그인 상태로 바뀐 뒤 도착한 늦은 답은 버린다
  const aliveRef = useRef(false)

  // 상세가 뜰 때: 로그인했으면 이 책의 내 반응을 불러온다 (값은 응답이 온 뒤에만 넣음)
  useEffect(() => {
    aliveRef.current = true
    let alive = true
    if (loggedIn) {
      getFeedback(isbn13)
        .then(
          (res) => {
            if (alive) setReaction(res.reaction)
          },
          (err) => {
            // 불러오기 실패는 조용히 "고른 것 없음" (상세 · ♡ 는 그대로). 로그인이 끝났으면 앱에 알림
            if (alive && isUnauthorized(err)) onSessionExpired()
          },
        )
        .finally(() => {
          if (alive) setLoading(false)
        })
    }
    return () => {
      alive = false
      aliveRef.current = false
    }
  }, [isbn13, loggedIn, onSessionExpired])

  async function choose(value: Reaction) {
    if (sendingRef.current || loading) return
    onNotice(null)
    if (!loggedIn) {
      onLoginRequired() // 저장하지 않음
      return
    }
    const cancelling = reaction === value // 같은 버튼을 다시 누름 = 취소
    sendingRef.current = true
    setSending(true)
    try {
      let next: Reaction | null = null
      if (cancelling) {
        await deleteFeedback(isbn13)
      } else {
        next = (await putFeedback(isbn13, { reaction: value, displayed_rank: validRank(rank) })).reaction
      }
      // 서버가 성공했다고 답한 "뒤에만" 눌린 모양을 바꾼다 (실패하면 여기까지 오지 않아 원래 모양 그대로)
      if (aliveRef.current) setReaction(next)
    } catch (err) {
      if (!aliveRef.current) return // 이미 다른 책 · 다른 로그인 상태 → 알리지 않음
      if (isUnauthorized(err)) {
        onSessionExpired()
        onLoginRequired()
        return
      }
      onNotice(reactionErrorText(err, cancelling))
    } finally {
      sendingRef.current = false
      setSending(false)
    }
  }

  const locked = loading || sending
  return (
    <div className="reaction-group" role="group" aria-label="이 책 평가" aria-busy={locked}>
      {REACTIONS.map(({ value, label }) => {
        const on = reaction === value
        return (
          <button
            key={value}
            type="button"
            className={`reaction-button reaction-${value}${on ? ' is-on' : ''}`}
            aria-pressed={on}
            disabled={locked}
            title={label}
            onClick={() => void choose(value)}
          >
            <ReactionIcon kind={value} on={on} />
            <span className="visually-hidden">{label}</span>
          </button>
        )
      })}
    </div>
  )
}
