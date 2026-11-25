// 화면: 취향 설문 (L3, 작업지시서 3-1 · 3-2 · 3-6 · 5장)
//
//   검색 화면의 "검색어 대신 취향을 골라서 찾기 →" 또는 헤더 "취향으로 찾기" 로 온다
//   5묶음(01~05)에서 끌리는 것을 여러 개 골라 "이 취향으로 추천 보기" → 결과 화면 (추가 질문 없음)
//     요청: { query: "취향 선택: 고른 값들", preferences: 고른 값 } (constants/preferences.ts 의 buildSurveyQuery)
//   아무것도 안 고르면 버튼을 누를 수 없고 "하나 이상 골라 주세요." 안내
//   고른 것은 App 이 들고 있어서 앱이 켜져 있는 동안만 기억한다 (다시 들어와도 체크가 남음, 새로고침하면 사라짐).
//   어디에도 저장하지 않는다 (작업지시서 0장)
import { useRef, useState, type FormEvent } from 'react'
import { countSelected, emptyPreferences, PREFERENCE_GROUPS } from '../constants/preferences.ts'
import type { PreferenceKey, Preferences } from '../types/api.ts'

interface Props {
  value: Preferences
  onChange: (next: Preferences) => void
  /** "이 취향으로 추천 보기" */
  onSubmit: (preferences: Preferences) => void
}

export function SurveyPage({ value, onChange, onSubmit }: Props) {
  // 한 번 제출하면 버튼을 막고 같은 순간의 두 번째 제출도 막는 안전장치 (검색 버튼과 같은 방식)
  //   ⚠️ 지금 흐름에서는 이 코드가 막는 경우가 없다: 첫 제출에서 바로 결과 화면으로 바뀌어 이 화면이 사라지기 때문
  //      (이 코드를 빼고 ui-check 를 돌려도 통과함, 11/26 6단계 확인). 이 화면이 요청을 기다리며 머무는 구조가 되면 필요해진다
  const submittedRef = useRef(false)
  const [submitting, setSubmitting] = useState(false)
  const selected = countSelected(value)
  const hintId = 'survey-hint'

  function toggle(key: PreferenceKey, option: string, options: readonly string[]) {
    const on = value[key].includes(option)
    // 목록 순서를 지키며 넣고 뺀다 (검색 문장·요약이 항상 같은 순서가 되게)
    onChange({ ...value, [key]: options.filter((o) => (o === option ? !on : value[key].includes(o))) })
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (selected === 0 || submittedRef.current) return
    submittedRef.current = true
    setSubmitting(true)
    onSubmit(value)
  }

  return (
    <section className="survey">
      <div className="survey-head">
        <p className="section-eyebrow">TASTE · 취향으로 찾기</p>
        <h1>어떤 책을 찾고 있나요?</h1>
        <p className="survey-desc">끌리는 것을 골라 주세요. 여러 개 골라도 돼요.</p>
      </div>

      <form className="survey-form" onSubmit={handleSubmit}>
        {PREFERENCE_GROUPS.map((group, i) => (
          <fieldset key={group.key} className="survey-group">
            <legend>
              <span className="survey-no">{String(i + 1).padStart(2, '0')}</span> {group.title}
            </legend>
            <div className="choice-chips">
              {group.options.map((option) => (
                <label key={option} className="choice-chip">
                  <input
                    type="checkbox"
                    checked={value[group.key].includes(option)}
                    onChange={() => toggle(group.key, option, group.options)}
                  />
                  <span>{option}</span>
                </label>
              ))}
            </div>
          </fieldset>
        ))}

        {/* 아래 줄: 고른 개수 · 선택 초기화 · 이 취향으로 추천 보기 */}
        <div className="survey-bar">
          <p className="survey-count" aria-live="polite">
            {selected}개 골랐어요
          </p>
          <button
            type="button"
            className="secondary"
            onClick={() => onChange(emptyPreferences())}
            disabled={selected === 0}
          >
            선택 초기화
          </button>
          <button
            type="submit"
            className="primary"
            disabled={selected === 0 || submitting}
            aria-describedby={selected === 0 ? hintId : undefined}
          >
            이 취향으로 추천 보기
          </button>
        </div>
        {selected === 0 && (
          <p id={hintId} className="field-hint survey-hint">
            하나 이상 골라 주세요.
          </p>
        )}
      </form>
    </section>
  )
}
