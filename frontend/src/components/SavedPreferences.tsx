// 취향 모달 안 "내 취향" 줄 (L11.4): 내 취향 저장 · 저장한 취향 불러오기 · 저장한 취향 지우기
//
// 규칙 (작업지시서 0장 · 결정기록 L11.4 ③ ④ ⑤)
//   - 회원 전용: 비회원은 버튼 없이 "로그인하면 취향을 저장할 수 있어요" 한 줄 (추천은 그대로)
//   - 모달을 열 때 회원이면 저장한 취향을 한 번 확인한다 (그동안 불러오기 · 지우기 · 저장 잠금)
//   - 저장: 지금 모달에서 고른 것(draft)을 묻지 않고 덮어쓴다. 0개면 버튼 꺼짐
//   - 불러오기: 모달 안 선택(draft)만 바꾼다. 실제 적용은 "취향 적용하기"를 눌러야 함. 검색 문장은 건드리지 않음
//       지금 고른 게 있고 저장한 것과 다르면 한 번 묻는다 (김경 선택)
//   - 지우기: 한 번 더 묻는다 (포커스는 "취소"로)
//   - 상태 줄은 서버가 "성공했어요"라고 답한 "뒤에만" 바꾼다 → 실패하면 그대로 + 실패 안내 (성공처럼 보이지 않음)
//   - 보내는 동안 버튼을 모두 잠근다. 모달이 닫힌 뒤 도착한 늦은 답은 버린다
//   - 브라우저에는 아무것도 저장하지 않는다 (그래서 로그아웃 · 탈퇴 때 지울 것도 없음)
//
// 안내는 이 줄 안에 띄운다 (모달이 화면 위 알림을 가리기 때문)
import { useEffect, useRef, useState } from 'react'
import { ApiError, deleteSavedPreferences, getSavedPreferences, putSavedPreferences } from '../api/index.ts'
import { countSelected } from '../constants/preferences.ts'
import type { Preferences, SavedPreferencesResponse } from '../types/api.ts'
import { cleanSavedPreferences, samePreferences, savedDateText } from '../utils/savedPreferences.ts'

interface Props {
  loggedIn: boolean
  /** 지금 모달에서 고르는 중인 값 */
  draft: Preferences
  /** 불러오기: 모달 안 선택을 이 값으로 바꾼다 (적용은 아직) */
  onLoad: (next: Preferences) => void
  /** 서버가 "로그인이 필요해요"(401)라고 함 → 앱 전체를 로그인 전 상태로 (이 줄은 비회원 안내로 바뀜) */
  onSessionExpired: () => void
}

/** 서버에 저장된 내 취향 (화면에서 한 번 더 거른 값) */
interface Saved {
  preferences: Preferences
  updatedAt: string | null
  /** 지금은 없는 버튼이라 뺀 개수 (서버가 뺀 것 + 화면이 뺀 것) */
  removed: number
}

type Message = { text: string; tone: 'info' | 'error' }

const LOAD_HINT = "'취향 적용하기'를 눌러야 적용돼요."

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.kind === 'unauthorized'

/** 실패 → 안내 문장 (서버 문장을 그대로 쓰지 않음) */
function errorText(error: unknown, action: '저장하지' | '지우지'): string {
  const kind = error instanceof ApiError ? error.kind : 'server'
  if (kind === 'network' || kind === 'timeout') return '서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.'
  return `취향을 ${action} 못했어요. 잠시 후 다시 시도해 주세요.`
}

/** 서버 응답 → 화면 값 (없으면 null) */
function toSaved(res: SavedPreferencesResponse): Saved | null {
  if (res.preferences === null) return null
  const { preferences, removed } = cleanSavedPreferences(res.preferences)
  return { preferences, updatedAt: res.updated_at, removed: res.removed_count + removed }
}

export function SavedPreferences({ loggedIn, draft, onLoad, onSessionExpired }: Props) {
  const [loading, setLoading] = useState(loggedIn) // 저장한 취향 확인 중 (회원이면 처음부터)
  const [loadFailed, setLoadFailed] = useState(false)
  const [saved, setSaved] = useState<Saved | null>(null)
  const [sending, setSending] = useState(false)
  const [confirm, setConfirm] = useState<'load' | 'delete' | null>(null)
  const [message, setMessage] = useState<Message | null>(null)
  // 화면이 다시 그려지기 전에 두 번 눌러도 한 번만 보내도록 바로 바뀌는 표시
  const sendingRef = useRef(false)
  // 아직 모달이 열려 있는지 → 닫힌 뒤 도착한 늦은 답은 버린다
  const aliveRef = useRef(false)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const saveRef = useRef<HTMLButtonElement>(null)
  const loadRef = useRef<HTMLButtonElement>(null)
  const deleteRef = useRef<HTMLButtonElement>(null)
  const messageRef = useRef<HTMLParagraphElement>(null)
  // 예약해 둔 "포커스 돌려주기" (새로 예약하면 앞의 것은 취소 → 늦게 실행돼 "취소" 버튼의 포커스를 빼앗지 않게)
  const focusFrameRef = useRef(0)

  // 모달을 열 때: 회원이면 저장한 취향을 확인한다 (값은 응답이 온 뒤에만 넣음)
  useEffect(() => {
    aliveRef.current = true
    let alive = true
    if (loggedIn) {
      getSavedPreferences()
        .then(
          (res) => {
            if (alive) setSaved(toSaved(res))
          },
          (err) => {
            if (!alive) return
            if (isUnauthorized(err)) {
              onSessionExpired()
              return
            }
            setLoadFailed(true)
            setMessage({ text: '저장한 취향을 확인하지 못했어요.', tone: 'error' })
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
  }, [loggedIn, onSessionExpired])

  // 묻기 시작하면 "취소"로 포커스 (Enter 를 두 번 눌러도 실행되지 않게). 앞에서 예약한 포커스 돌려주기는 취소
  useEffect(() => {
    if (!confirm) return
    cancelAnimationFrame(focusFrameRef.current)
    cancelRef.current?.focus()
  }, [confirm])

  // 닫힐 때 예약해 둔 포커스 돌려주기도 취소
  useEffect(() => () => cancelAnimationFrame(focusFrameRef.current), [])

  if (!loggedIn) {
    return (
      <div className="pref-saved">
        <p className="pref-saved-guest">로그인하면 취향을 저장할 수 있어요</p>
      </div>
    )
  }

  /** 다음 그리기 뒤 포커스 돌려주기. 그 버튼이 꺼져 있으면 안내 문장으로 (포커스가 모달 밖으로 사라지지 않게)
   *  그 버튼이 화면에 없으면(그사이 "한 번 더 묻기"가 열림 등) 아무것도 하지 않는다 */
  function refocus(ref: { current: HTMLButtonElement | null }) {
    cancelAnimationFrame(focusFrameRef.current)
    focusFrameRef.current = requestAnimationFrame(() => {
      const el = ref.current
      if (!aliveRef.current || !el) return
      if (!el.disabled) el.focus()
      else messageRef.current?.focus()
    })
  }

  /** 보내기 공통: 잠금 → 보내기 → (성공했을 때만) 반영 → 잠금 풀기 */
  async function send(task: () => Promise<void>, onError: (err: unknown) => void) {
    if (sendingRef.current) return
    sendingRef.current = true
    setSending(true)
    setMessage(null)
    try {
      await task()
    } catch (err) {
      if (!aliveRef.current) return
      if (isUnauthorized(err)) {
        onSessionExpired()
        return
      }
      onError(err)
    } finally {
      sendingRef.current = false
      if (aliveRef.current) setSending(false)
    }
  }

  async function save() {
    await send(
      async () => {
        const res = await putSavedPreferences(draft)
        if (!aliveRef.current) return
        // 서버가 저장했다고 답한 "뒤에만" 상태 줄을 바꾼다
        setSaved(toSaved(res))
        setLoadFailed(false)
        setMessage({ text: '취향을 저장했어요.', tone: 'info' })
      },
      (err) => setMessage({ text: errorText(err, '저장하지'), tone: 'error' }),
    )
    refocus(saveRef)
  }

  /** 불러오기 버튼 */
  function askLoad() {
    if (!saved) return
    setMessage(null)
    if (countSelected(saved.preferences) === 0) {
      setMessage({ text: '불러올 수 있는 취향이 없어요. 지금은 없는 버튼만 저장돼 있었어요.', tone: 'error' })
      return
    }
    // 지금 고른 게 있고 저장한 것과 다를 때만 한 번 묻는다 (결정기록 L11.4 ④)
    if (countSelected(draft) > 0 && !samePreferences(draft, saved.preferences)) {
      setConfirm('load')
      return
    }
    load()
  }

  function load() {
    if (!saved) return
    setConfirm(null)
    onLoad(saved.preferences) // 모달 안 선택만 바뀜 (검색 문장 · 적용된 취향은 그대로)
    setMessage({
      text:
        saved.removed > 0
          ? `지금은 없는 버튼 ${saved.removed}개는 빼고 불러왔어요. ${LOAD_HINT}`
          : `저장한 취향을 불러왔어요. ${LOAD_HINT}`,
      tone: 'info',
    })
    refocus(loadRef)
  }

  async function remove() {
    setConfirm(null)
    await send(
      async () => {
        await deleteSavedPreferences()
        if (!aliveRef.current) return
        setSaved(null)
        setMessage({ text: '저장한 취향을 지웠어요.', tone: 'info' })
      },
      (err) => setMessage({ text: errorText(err, '지우지'), tone: 'error' }),
    )
    refocus(deleteRef) // 지웠으면 지우기 버튼이 꺼지므로 안내 문장 "저장한 취향을 지웠어요"로
  }

  function cancelConfirm() {
    const back = confirm === 'load' ? loadRef : deleteRef
    setConfirm(null)
    refocus(back)
  }

  const locked = loading || sending
  const date = saved ? savedDateText(saved.updatedAt) : null
  let stateText = ''
  if (loading) stateText = '저장한 취향을 확인하는 중…'
  else if (saved) stateText = date ? `${date}에 저장했어요` : '저장한 취향이 있어요'
  else if (!loadFailed) stateText = '저장한 취향이 없어요'

  return (
    <div className="pref-saved" aria-busy={locked}>
      <div className="pref-saved-row">
        <p className="pref-saved-title">내 취향</p>
        <p className="pref-saved-state">{stateText}</p>
        {confirm ? (
          <div className="pref-saved-confirm" role="group" aria-label="한 번 더 확인">
            <p className="pref-saved-question">
              {confirm === 'load' ? '지금 고른 것을 저장한 취향으로 바꿀까요?' : '저장한 취향을 지울까요?'}
            </p>
            <div className="pref-saved-buttons">
              <button ref={cancelRef} type="button" className="secondary" onClick={cancelConfirm}>
                취소
              </button>
              <button
                type="button"
                className="primary pref-saved-confirm-yes"
                onClick={() => (confirm === 'load' ? load() : void remove())}
              >
                {confirm === 'load' ? '바꾸기' : '지우기'}
              </button>
            </div>
          </div>
        ) : (
          <div className="pref-saved-buttons">
            <button
              ref={saveRef}
              type="button"
              className="secondary pref-saved-save"
              disabled={locked || countSelected(draft) === 0}
              onClick={() => void save()}
            >
              내 취향 저장
            </button>
            <button
              ref={loadRef}
              type="button"
              className="secondary pref-saved-load"
              aria-label="저장한 취향 불러오기"
              disabled={locked || !saved}
              onClick={askLoad}
            >
              불러오기
            </button>
            <button
              ref={deleteRef}
              type="button"
              className="secondary pref-saved-delete"
              aria-label="저장한 취향 지우기"
              disabled={locked || !saved}
              onClick={() => {
                setMessage(null)
                setConfirm('delete')
              }}
            >
              지우기
            </button>
          </div>
        )}
      </div>
      {/* 화면 낭독기도 읽도록 늘 있는 상자 안에서 글만 바꾼다 */}
      <p
        ref={messageRef}
        tabIndex={-1}
        className={`pref-saved-message${message?.tone === 'error' ? ' error' : ''}`}
        role="status"
        aria-live="polite"
      >
        {message?.text ?? ''}
      </p>
    </div>
  )
}
