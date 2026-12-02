// 취향 선택 모달 (L6-2, 작업지시서 0-2). 홈 화면 위에 뜨는 팝업
//
//   탭 3개(L8: 장르 7 · 스토리 11 · 소재 12 버튼), 탭마다 0~3개. 4번째는 안 골라지고 탭 아래 안내
//   장르만 누른 순서 = 1 · 2 · 3순위 표시. L8: "더보기" 없음 (모든 버튼이 보임, 결정기록 L8 ⑩)
//   아래: 고른 취향 요약(검색 상자 태그와 같은 글자: "1순위 · ○○" · "스토리 · ○○" · "소재 · ○○") · 선택 초기화 · "취향 적용하기 (n)"
//
//   이 화면은 "고르는 중인 값(draft)"만 들고 있다. "취향 적용하기"를 눌러야 부모(App)에 넘긴다.
//     × · Esc · 바깥 클릭 = 적용 안 한 변경은 버림 (부모의 값은 그대로)
//   부모는 열려 있을 때만 이 컴포넌트를 그린다 → 열 때마다 draft 가 적용된 값에서 새로 시작한다
//
// 접근성: HTML 기본 <dialog> + showModal()
//   - 뒤 화면은 누를 수 없고(inert) 포커스가 모달 안에 머문다. Esc 는 브라우저가 처리해 close 이벤트를 보낸다
//   - 열리면 첫 탭에 포커스, 닫히면 연 버튼으로 포커스를 돌려준다
//   - 탭은 ←/→/Home/End 로 옮긴다 (선택된 탭만 Tab 키로 들어감)
//   - 열린 동안 뒤 화면 스크롤을 막는다 (body.modal-open, 김경 허락 L6-2 ③)
//
// L11.4: 요약과 맨 아래 버튼 사이에 "내 취향" 줄 (저장 · 불러오기 · 지우기, components/SavedPreferences.tsx)
//   불러오기는 draft 만 바꾼다 → 적용은 여전히 "취향 적용하기"만, × · Esc 면 원래대로. 검색 문장은 이 모달 밖이라 건드릴 수 없음
import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type PointerEvent } from 'react'
import {
  countSelected,
  emptyPreferences,
  GENRE_MAX,
  labelOf,
  LIMIT_NOTICE,
  PREFERENCE_GROUPS,
  preferenceTags,
} from '../constants/preferences.ts'
import type { PreferenceKey, Preferences } from '../types/api.ts'
import { togglePreference } from '../utils/preferenceRules.ts'
import { SavedPreferences } from './SavedPreferences.tsx'

interface Props {
  /** 지금 적용된 취향 (모달을 열 때 이 값에서 시작) */
  value: Preferences
  /** "취향 적용하기": 고른 값을 넘긴다 (그다음 모달이 닫힘 → onClose) */
  onApply: (next: Preferences) => void
  /** 모달이 닫힘 (적용 · × · Esc · 바깥 클릭 모두) */
  onClose: () => void
  /** 닫힌 뒤 포커스를 돌려줄 곳을 **닫힐 때** 알려 주는 함수 (보통 모달을 연 버튼). 없거나 null 이면 열 때 포커스가 있던 곳
   *  ⚠️ "지금 포커스가 있는 곳"만 믿으면 안 된다: Safari 는 버튼을 마우스로 눌러도 그 버튼에 포커스를 주지 않음
   *  L6-2 3단계: 함수로 받는 이유 — 결과 화면 "취향 다시 고르기"로 열면 그 버튼은 홈으로 오며 사라지므로, 닫힐 때 다시 골라야 함 */
  getReturnFocus?: () => HTMLElement | null
  /** L11.4: 로그인했는지 (비회원은 "내 취향" 줄에 안내 한 줄만) */
  loggedIn: boolean
  /** L11.4: 저장한 취향 요청에서 401 → 앱 전체를 로그인 전 상태로 */
  onSessionExpired: () => void
}

/** 화면에 보일 요약 글자: 검색 상자 태그와 같은 글자 (장르 "1순위 · ○○", 스토리 · 소재는 질문 이름 붙임, L8 ②) */
function summaryOf(preferences: Preferences): string[] {
  return preferenceTags(preferences).map((tag) => tag.label)
}

export function PreferenceModal({ value, onApply, onClose, getReturnFocus, loggedIn, onSessionExpired }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([])
  // 열 때 포커스가 있던 곳 (getReturnFocus 가 없을 때만 씀). 처음 그릴 때 한 번만 기억한다
  const [focusedAtOpen] = useState(() => (document.activeElement instanceof HTMLElement ? document.activeElement : null))
  // 가장 최근 getReturnFocus 를 들고 있는 손잡이 (effect 를 다시 돌리지 않고 닫힐 때 부르려고)
  const getReturnFocusRef = useRef(getReturnFocus)
  useEffect(() => {
    getReturnFocusRef.current = getReturnFocus
  })
  const [draft, setDraft] = useState<Preferences>(value)
  const [active, setActive] = useState(0) // 지금 탭 번호
  const [limitHit, setLimitHit] = useState<PreferenceKey | null>(null) // 4번째를 눌렀던 묶음
  // 바깥(어두운 배경)에서 누르기 시작했는지. 안에서 끌다가 밖에서 손을 떼면 닫지 않으려고
  const backdropDownRef = useRef(false)

  // 열기: 모달로 띄우고, 뒤 화면 스크롤을 막고, 첫 탭에 포커스
  //   개발 모드(StrictMode)에서는 이 effect 가 두 번 돌 수 있어 이미 열려 있으면 다시 열지 않는다
  //   닫힐 때(컴포넌트가 사라질 때): 스크롤을 풀고 연 버튼으로 포커스를 돌려준다
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (!dialog.open) dialog.showModal()
    document.body.classList.add('modal-open')
    tabRefs.current[0]?.focus()
    return () => {
      document.body.classList.remove('modal-open')
      ;(getReturnFocusRef.current?.() ?? focusedAtOpen)?.focus()
    }
  }, [focusedAtOpen])

  /** 닫기 (dialog 가 close 이벤트를 보내면 부모의 onClose 가 불린다) */
  const close = () => dialogRef.current?.close()

  const group = PREFERENCE_GROUPS[active]
  const selected = countSelected(draft)
  const options = group.options
  const summary = summaryOf(draft)

  function toggleChip(key: PreferenceKey, option: string) {
    const { next, limited } = togglePreference(draft, key, option)
    setLimitHit(limited ? key : null) // 4번째면 안 골라지고 안내만
    if (!limited) setDraft(next)
  }

  /** 탭에서 방향키: ←/→ 는 옆 탭(끝에서 반대쪽 끝으로), Home/End 는 처음/마지막 */
  function handleTabKey(e: KeyboardEvent<HTMLButtonElement>) {
    const n = PREFERENCE_GROUPS.length
    const keys: Record<string, number> = { ArrowRight: (active + 1) % n, ArrowLeft: (active + n - 1) % n, Home: 0, End: n - 1 }
    if (!(e.key in keys)) return
    e.preventDefault()
    const next = keys[e.key]
    setActive(next)
    tabRefs.current[next]?.focus()
  }

  /** 누른 점이 모달 상자 바깥(어두운 배경)인지. 배경을 누르면 dialog 자신이 눌린 것으로 온다 */
  function isBackdrop(e: MouseEvent<HTMLDialogElement> | PointerEvent<HTMLDialogElement>) {
    if (e.target !== e.currentTarget) return false
    const r = e.currentTarget.getBoundingClientRect()
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
  }

  return (
    <dialog
      ref={dialogRef}
      className="pref-modal"
      aria-labelledby="pref-modal-title"
      aria-describedby="pref-modal-desc"
      onClose={onClose}
      onPointerDown={(e) => {
        backdropDownRef.current = isBackdrop(e)
      }}
      onClick={(e) => {
        if (backdropDownRef.current && isBackdrop(e)) close()
        backdropDownRef.current = false
      }}
    >
      <div className="pref-modal-head">
        <div>
          <p className="section-eyebrow">TASTE · 취향으로 찾기</p>
          <h2 id="pref-modal-title">어떤 책을 찾고 있나요?</h2>
          <p id="pref-modal-desc" className="pref-modal-desc">
            끌리는 것을 골라 주세요. 여러 개 골라도 돼요.
          </p>
        </div>
        <button type="button" className="pref-modal-close" aria-label="취향 선택 닫기" onClick={close}>
          <span aria-hidden="true">×</span>
        </button>
      </div>

      <div className="pref-tabs" role="tablist" aria-label="취향 묶음">
        {PREFERENCE_GROUPS.map((g, i) => {
          const count = draft[g.key].length
          return (
            <button
              key={g.key}
              ref={(el) => {
                tabRefs.current[i] = el
              }}
              type="button"
              role="tab"
              id={`pref-tab-${g.key}`}
              className="pref-tab"
              aria-selected={i === active}
              aria-controls="pref-panel"
              tabIndex={i === active ? 0 : -1}
              onClick={() => setActive(i)}
              onKeyDown={handleTabKey}
            >
              <span className="pref-tab-name">{g.title}</span>
              {count > 0 && (
                <span className="pref-tab-count">
                  {' '}
                  {count}
                  <span className="visually-hidden">개 고름</span>
                </span>
              )}
            </button>
          )
        })}
      </div>

      <div className="pref-modal-body">
        <div id="pref-panel" className="pref-panel" role="tabpanel" aria-labelledby={`pref-tab-${group.key}`} data-group={group.key}>
          {group.key === 'genres' && (
            <p className="field-hint pref-help">{GENRE_MAX}개까지, 누른 순서대로 1순위 · 2순위 · 3순위가 돼요.</p>
          )}
          <div className="choice-chips">
            {options.map((option) => {
              const rank = group.key === 'genres' ? draft.genres.indexOf(option) + 1 : 0
              return (
                <label key={option} className="choice-chip">
                  <input
                    type="checkbox"
                    checked={draft[group.key].includes(option)}
                    onChange={() => toggleChip(group.key, option)}
                  />
                  <span>{labelOf(option)}</span>
                  {rank > 0 && <span className="choice-rank">{rank}순위</span>}
                </label>
              )
            })}
          </div>
          {/* 화면 낭독기도 읽도록 늘 있는 상자 안에서 글만 바꾼다 (설문 화면과 같은 방식) */}
          <p className="field-hint pref-limit" role="status" aria-live="polite" data-group={group.key}>
            {limitHit === group.key ? LIMIT_NOTICE[group.key] : ''}
          </p>
        </div>

        <div className="pref-summary">
          <p className="pref-summary-count" aria-live="polite">
            {selected}개 골랐어요
          </p>
          {summary.length > 0 && (
            <ul className="pref-summary-list" aria-label="고른 취향">
              {summary.map((text) => (
                <li key={text}>{text}</li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* L11.4: 내 취향 저장 · 불러오기 · 지우기. 로그인 상태가 바뀌면 새로 만들어 남의 값이 남지 않게 */}
      <SavedPreferences
        key={loggedIn ? 'member' : 'guest'}
        loggedIn={loggedIn}
        draft={draft}
        onLoad={(next) => {
          setLimitHit(null)
          setDraft(next)
        }}
        onSessionExpired={onSessionExpired}
      />

      <div className="pref-modal-footer">
        <button
          type="button"
          className="secondary"
          disabled={selected === 0}
          onClick={() => {
            setLimitHit(null)
            setDraft(emptyPreferences())
          }}
        >
          선택 초기화
        </button>
        <button
          type="button"
          className="primary"
          onClick={() => {
            onApply(draft)
            close()
          }}
        >
          취향 적용하기 ({selected})
        </button>
      </div>
    </dialog>
  )
}
