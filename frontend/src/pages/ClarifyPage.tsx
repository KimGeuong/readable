// 화면: 추가 질문 (L3, 작업지시서 3-1 · 3-6 · 5장). 문장 검색에서만 나온다
//
// 흐름
//   화면이 열리면 → 서버에 "질문을 더 할까요?"(POST /api/preferences/clarify, answers: [])
//     ├ 아니요 → 바로 결과 화면 (onDone)
//     └ 예     → 추가 질문 1 → [다음 / 잘 모르겠어요] → 서버에 다시 물어봄 → (아니요 → 결과) / (예 → 추가 질문 2 → 결과)
//   어느 질문에서든 "지금 바로 추천받기" → 지금까지의 답으로 결과 화면
//   "이전": 앞 질문으로 (답 유지). 앞 답을 바꾸고 다음을 누르면 그 뒤 답은 지우고 서버에 다시 물어봄
//           첫 질문에서 이전 → 검색 화면 (문장은 그대로 남음)
//   판단 요청 실패 → 안내 + "다시 시도" + "질문 없이 추천받기"
//
// 판단하는 동안: 같은 화면에 머물고 버튼을 막는다 (두 번 눌러도 요청은 한 번)
// 답은 화면이 켜져 있는 동안만 기억하고 어디에도 저장하지 않는다 (작업지시서 0장)
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { clarify } from '../api/index.ts'
import { ANSWER_TEXT_MAX, labelOf, MAX_QUESTIONS } from '../constants/preferences.ts'
import type { ClarifyAnswer, ClarifyQuestion } from '../types/api.ts'
import { charCount } from '../utils/authRules.ts'
import {
  normalizeAnswerText,
  sameAnswer,
  stripForbiddenText,
  summarizeAnswers,
} from '../utils/preferenceRules.ts'

// 작업지시서 5장 문구 (그대로 쓰기)
const TEXT_DESC = '조금 더 알려 주시면 더 잘 맞는 책을 찾을 수 있어요.'
const TEXT_INPUT_LABEL = '원하는 답이 없다면 직접 적어 주세요 (선택, 100자까지)'
const TEXT_EMPTY_NEXT = '하나를 고르거나 직접 적어 주세요. 잘 모르겠으면 "잘 모르겠어요"를 눌러 주세요.'
const TEXT_FAILED = '질문을 불러오지 못했어요. 다시 시도하거나 질문 없이 추천받을 수 있어요.'

/** 질문 하나에 대해 지금 화면에서 고르는 중인 값 (아직 서버에 보내지 않음) */
interface Draft {
  choices: string[]
  text: string
}
const emptyDraft = (): Draft => ({ choices: [], text: '' })

type Status = 'judging' | 'ready' | 'error'

interface Props {
  /** 처음 검색 문장 (앞뒤 공백을 뺀 것) */
  query: string
  /** 결과 화면으로: 지금까지의 답 */
  onDone: (answers: ClarifyAnswer[]) => void
  /** 검색 화면으로 (첫 질문에서 이전) */
  onBackToSearch: () => void
}

export function ClarifyPage({ query, onDone, onBackToSearch }: Props) {
  const [questions, setQuestions] = useState<ClarifyQuestion[]>([]) // 지금까지 받은 질문 (순서대로)
  const [drafts, setDrafts] = useState<Draft[]>([]) // 질문마다 고르는 중인 값
  const [committed, setCommitted] = useState<ClarifyAnswer[]>([]) // 마지막으로 서버에 보내서 질문을 받은 답들
  const [index, setIndex] = useState(0) // 지금 보고 있는 질문 번호 (0부터)
  const [maxQuestions, setMaxQuestions] = useState(MAX_QUESTIONS)
  const [status, setStatus] = useState<Status>('judging')
  const [pending, setPending] = useState<ClarifyAnswer[]>([]) // 판단 요청에 보낸 답 (실패했을 때 다시 시도·질문 없이 추천에 씀)
  const [showEmptyHint, setShowEmptyHint] = useState(false)

  // 판단 요청 중인지: state 는 다음 그리기 때 바뀌므로, 같은 순간의 두 번째 클릭은 ref 로 막는다
  const judgingRef = useRef(false)
  // 요청 번호: 화면을 떠나거나 새로 요청하면 늦게 온 응답은 버린다 (useApi 의 ignore 와 같은 뜻)
  const requestIdRef = useRef(0)
  const titleRef = useRef<HTMLHeadingElement>(null)
  // 부모가 그릴 때마다 새 함수를 줘도 판단을 다시 시작하지 않게, 가장 최근 onDone 을 손잡이에 둔다
  const onDoneRef = useRef(onDone)
  useEffect(() => {
    onDoneRef.current = onDone
  })

  /** 서버에 판단 요청만 보낸다 (응답이 오면 화면 상태를 바꿈). answers = 지금까지의 답 (그 개수가 다음 질문 번호) */
  const sendJudge = useCallback(
    (answers: ClarifyAnswer[]) => {
      const id = ++requestIdRef.current
      judgingRef.current = true
      clarify({ query, answers }).then(
        (res) => {
          if (id !== requestIdRef.current) return
          judgingRef.current = false
          if (!res.needs_clarification || !res.question) {
            onDoneRef.current(answers)
            return
          }
          const question = res.question
          const at = answers.length
          setQuestions((prev) => [...prev.slice(0, at), question])
          setDrafts((prev) => [...prev.slice(0, at), emptyDraft()])
          setCommitted(answers)
          setMaxQuestions(res.max_questions)
          setIndex(at)
          setStatus('ready')
        },
        (error: unknown) => {
          if (id !== requestIdRef.current) return
          if (import.meta.env.DEV) console.error('[API 요청 실패]', error)
          judgingRef.current = false
          setStatus('error')
        },
      )
    },
    [query],
  )

  /** 버튼을 눌러 판단을 다시 묻는다: "판단 중"으로 바꾸고 요청 */
  function judge(answers: ClarifyAnswer[]) {
    setStatus('judging')
    setPending(answers)
    setShowEmptyHint(false)
    sendJudge(answers)
  }

  // 화면이 열리면 처음 판단 (답 없음). 처음 상태가 이미 "판단 중"이라 요청만 보낸다
  useEffect(() => {
    sendJudge([])
    return () => {
      requestIdRef.current += 1 // 떠나면 늦게 온 응답은 버림
      judgingRef.current = false
    }
  }, [sendJudge])

  const question = questions[index]
  const draft = drafts[index] ?? emptyDraft()
  const judging = status === 'judging'

  // 새 질문이 보이면 질문 제목으로 초점을 옮긴다 (화면 낭독기가 새 질문을 읽게)
  useEffect(() => {
    if (status === 'ready') titleRef.current?.focus()
  }, [status, index, question?.id])

  function updateDraft(change: Partial<Draft>) {
    setShowEmptyHint(false)
    setDrafts((prev) => prev.map((d, i) => (i === index ? { ...d, ...change } : d)))
  }

  function toggleChoice(option: string) {
    if (!question) return
    const on = draft.choices.includes(option)
    // 선택지 순서를 지키며 넣고 뺀다 (요약·합친 문장이 항상 같은 순서가 되게)
    const next = question.options.filter((o) => (o === option ? !on : draft.choices.includes(o)))
    updateDraft({ choices: next })
  }

  /** 답 하나를 내고 다음으로 */
  function submitAnswer(answer: ClarifyAnswer) {
    if (judgingRef.current) return // 판단 요청 중에는 다시 보내지 않음
    const answers = [...committed.slice(0, index), answer]
    // 이전으로 돌아왔다가 바꾸지 않고 다음 → 이미 받은 다음 질문으로 (서버에 다시 묻지 않음, 뒤 답 유지)
    if (questions[index + 1] && sameAnswer(committed[index], answer)) {
      setIndex(index + 1)
      return
    }
    // 최대 2번이면 더 묻지 않고 결과로 (서버도 항상 "그만"이라고 답함)
    if (answers.length >= maxQuestions) {
      onDone(answers)
      return
    }
    judge(answers) // 앞 답이 바뀌었으면 그 뒤 질문·답은 judge 가 지운다
  }

  function handleNext(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!question || judgingRef.current) return
    const text = normalizeAnswerText(draft.text)
    if (draft.choices.length === 0 && text === null) {
      setShowEmptyHint(true)
      return
    }
    submitAnswer({ question_id: question.id, choices: draft.choices, text, skipped: false })
  }

  function handleSkip() {
    if (!question || judgingRef.current) return
    updateDraft(emptyDraft()) // 건너뛰면 고르던 것은 비운다 (돌아와도 빈 칸)
    submitAnswer({ question_id: question.id, choices: [], text: null, skipped: true })
  }

  function handleNow() {
    if (judgingRef.current) return
    onDone(committed.slice(0, index)) // 지금 질문 앞까지의 답
  }

  function handlePrev() {
    if (judgingRef.current) return
    setShowEmptyHint(false)
    if (index === 0) onBackToSearch()
    else setIndex(index - 1)
  }

  const previousSummary = summarizeAnswers(committed.slice(0, index))
  const isLast = index + 1 >= maxQuestions
  const textId = `clarify-text-${index}`

  return (
    <section className="clarify">
      <div className="clarify-head">
        <p className="section-eyebrow">
          {question ? `추가 질문 ${index + 1} / 최대 ${maxQuestions}` : '추가 질문'}
        </p>
        <p className="clarify-query">
          처음 요청: “<strong>{query}</strong>”
        </p>
        {question && previousSummary && <p className="clarify-query">고른 답: {previousSummary}</p>}
      </div>

      {/* 판단 중 안내: 같은 상자 안에서 글자만 바뀌어 화면 낭독기가 읽어 준다 */}
      <div className="clarify-status" role="status" aria-live="polite">
        {judging && (
          <span className="clarify-judging">
            <span className="spinner spinner-small" aria-hidden="true" /> 잠시만요, 확인하고 있어요…
          </span>
        )}
      </div>

      {status === 'error' && (
        <div className="clarify-error" role="alert">
          <p>{TEXT_FAILED}</p>
          <div className="clarify-actions">
            <button type="button" className="primary" onClick={() => judge(pending)}>
              다시 시도
            </button>
            <button type="button" className="secondary" onClick={() => onDone(pending)}>
              질문 없이 추천받기
            </button>
          </div>
        </div>
      )}

      {question && status !== 'error' && (
        <form className="clarify-question" onSubmit={handleNext} aria-busy={judging}>
          <h1 ref={titleRef} tabIndex={-1} className="clarify-title">
            {question.text}
          </h1>
          <p className="clarify-desc">{TEXT_DESC}</p>

          <fieldset className="clarify-choices" disabled={judging}>
            <legend>
              고를 수 있는 답 <span className="muted">(여러 개 골라도 돼요)</span>
            </legend>
            <div className="choice-chips">
              {question.options.map((option) => (
                <label key={option} className="choice-chip">
                  <input
                    type="checkbox"
                    checked={draft.choices.includes(option)}
                    onChange={() => toggleChoice(option)}
                  />
                  {/* L6: 서버는 선택지 ID 를 주고 받는다 → 화면에는 표시 글자 */}
                  <span>{labelOf(option)}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="field clarify-text">
            <label htmlFor={textId}>{TEXT_INPUT_LABEL}</label>
            <input
              id={textId}
              type="text"
              maxLength={ANSWER_TEXT_MAX}
              value={draft.text}
              disabled={judging}
              aria-describedby={`${textId}-count`}
              onChange={(e) => updateDraft({ text: stripForbiddenText(e.target.value) })}
            />
            <span id={`${textId}-count`} className="field-hint clarify-count">
              {charCount(draft.text)} / {ANSWER_TEXT_MAX}자
            </span>
          </div>

          {showEmptyHint && (
            <p className="auth-error clarify-hint" role="alert">
              {TEXT_EMPTY_NEXT}
            </p>
          )}

          <div className="clarify-actions">
            <button type="submit" className="primary" disabled={judging}>
              {isLast ? '책 추천받기' : '다음'}
            </button>
            <button type="button" className="secondary" disabled={judging} onClick={handleSkip}>
              잘 모르겠어요 / 상관없어요
            </button>
            <button type="button" className="secondary" disabled={judging} onClick={handleNow}>
              지금 바로 추천받기
            </button>
          </div>
          <button type="button" className="link-button clarify-prev" disabled={judging} onClick={handlePrev}>
            ← 이전
          </button>
        </form>
      )}
    </section>
  )
}
