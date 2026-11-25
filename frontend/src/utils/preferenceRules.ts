// 추가 질문 · 취향 설문 규칙 (L3). 화면 미리 안내와 가짜 API(mock.ts)가 같이 쓴다.
// ⚠️ 백엔드와 같은 규칙이어야 한다. 서버가 최종으로 검사한다 (화면 검사만 믿지 않음).
//   - 답 · 설문 검사       ↔ backend/app/schemas.py (ClarifyAnswer · AnswerList · Preferences)
//   - 추가 질문 판단(Mock) ↔ backend/app/clarifier.py (MockClarifier)
//   - 합친 문장            ↔ backend/app/routers/recommend.py (build_recommender_query)
//   - 언어권 · 형식 kdc    ↔ backend/app/literature_rules.py (실데이터 칸이 오면 교체)
import {
  ANSWER_TEXT_MAX,
  CLARIFY_QUESTIONS,
  MAX_QUESTIONS,
  PREFERENCE_GROUPS,
  questionOf,
  type ClarifyQuestionDef,
} from '../constants/preferences.ts'
import type { ClarifyAnswer, Preferences } from '../types/api.ts'
import { charCount, NICKNAME_FORBIDDEN } from './authRules.ts'

const QUESTION_IDS = CLARIFY_QUESTIONS.map((q) => q.id) as string[]

const noDuplicates = (values: readonly unknown[]) => new Set(values).size === values.length

// ---------------------------------------------------------------------------
// 직접 입력
// ---------------------------------------------------------------------------

/** 직접 입력 정리: 앞뒤 공백을 지우고, 비면 null (서버와 같음) */
export function normalizeAnswerText(text: string | null | undefined): string | null {
  const trimmed = (text ?? '').trim()
  return trimmed ? trimmed : null
}

/** 직접 입력이 규칙에 맞는지 (정리한 뒤 1~100자, 줄바꿈·제어·보이지 않는 문자 없음). null 은 "입력 안 함"이라 맞음 */
export function isValidAnswerText(text: string | null | undefined): boolean {
  const value = normalizeAnswerText(text)
  if (value === null) return true
  return charCount(value) <= ANSWER_TEXT_MAX && !NICKNAME_FORBIDDEN.test(value)
}

// ---------------------------------------------------------------------------
// 답 · 설문 검사 (서버 422 규칙과 같음)
// ---------------------------------------------------------------------------

/** 답 하나가 규칙에 맞는지 */
export function isValidAnswer(answer: unknown): answer is ClarifyAnswer {
  if (typeof answer !== 'object' || answer === null) return false
  const { question_id, choices, text, skipped } = answer as Record<string, unknown>
  if (typeof question_id !== 'string' || !QUESTION_IDS.includes(question_id)) return false
  if (!Array.isArray(choices) || !choices.every((c) => typeof c === 'string')) return false
  if (text !== null && text !== undefined && typeof text !== 'string') return false
  if (typeof skipped !== 'boolean') return false
  if (!isValidAnswerText(text as string | null | undefined)) return false

  const options = questionOf(question_id as ClarifyAnswer['question_id']).options
  if (!noDuplicates(choices) || !choices.every((c) => options.includes(c))) return false
  const hasText = normalizeAnswerText(text as string | null | undefined) !== null
  return skipped ? choices.length === 0 && !hasText : choices.length > 0 || hasText
}

/** 답 목록이 규칙에 맞는지 (0~2개, 같은 질문 두 번 금지, 하나하나 규칙) */
export function isValidAnswers(answers: unknown): answers is ClarifyAnswer[] {
  if (!Array.isArray(answers) || answers.length > MAX_QUESTIONS) return false
  if (!answers.every(isValidAnswer)) return false
  return noDuplicates(answers.map((a) => a.question_id))
}

/** 설문 값이 규칙에 맞는지 (모르는 묶음 없음, 목록 안 값만, 중복 없음, 전체 1개 이상). 묶음 생략은 빈 목록 */
export function isValidPreferences(value: unknown): value is Partial<Preferences> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
  const record = value as Record<string, unknown>
  const keys = PREFERENCE_GROUPS.map((g) => g.key as string)
  if (Object.keys(record).some((k) => !keys.includes(k))) return false
  let total = 0
  for (const group of PREFERENCE_GROUPS) {
    const values = record[group.key] ?? []
    if (!Array.isArray(values) || !values.every((v) => typeof v === 'string')) return false
    if (!noDuplicates(values) || !values.every((v) => group.options.includes(v))) return false
    total += values.length
  }
  return total > 0
}

// ---------------------------------------------------------------------------
// 추가 질문 판단 (Mock) — backend/app/clarifier.py 의 MockClarifier 와 같은 규칙
// ---------------------------------------------------------------------------

/** 이 단어가 원문이나 직접 입력에 있으면 "그 질문은 이미 말했다"고 본다 (작업지시서 3-5) */
export const ALREADY_SAID_WORDS: Record<ClarifyQuestionDef['id'], readonly string[]> = {
  mood: ['힐링', '위로', '편안', '따뜻', '잔잔', '긴장', '몰입', '유쾌', '무서', '슬프', '감동', '스릴'],
  theme: ['성장', '우정', '관계', '추리', '미스터리', '사랑', '로맨스', '이별', '일상', '여행', '판타지', '모험', '가족', '역사'],
}

/**
 * 다음에 물을 질문 (없으면 null)
 *   아직 답하지도 · 건너뛰지도 않았고, 원문 + 직접 입력에 그 질문의 단어가 없는 질문 중 첫 번째.
 *   답이 이미 2개면 항상 null. 고른 선택지의 글자는 보지 않는다 (결정기록 11/25 L3 Q5)
 */
export function nextQuestion(query: string, answers: readonly ClarifyAnswer[]): ClarifyQuestionDef | null {
  if (answers.length >= MAX_QUESTIONS) return null
  const done = new Set(answers.map((a) => a.question_id))
  const said = [query, ...answers.map((a) => normalizeAnswerText(a.text) ?? '')].join(' ')
  for (const question of CLARIFY_QUESTIONS) {
    if (done.has(question.id)) continue
    if (ALREADY_SAID_WORDS[question.id].some((word) => said.includes(word))) continue
    return question
  }
  return null
}

// ---------------------------------------------------------------------------
// 합친 문장 — backend/app/routers/recommend.py 의 build_recommender_query 와 같음
// ---------------------------------------------------------------------------

/** 원문 + 건너뛰지 않은 답마다 " / {질문 이름}: {고른 값들}, {직접 입력}" (답이 없으면 원문 그대로) */
export function buildRecommenderQuery(query: string, answers: readonly ClarifyAnswer[]): string {
  const parts = [query]
  for (const answer of answers) {
    if (answer.skipped) continue
    const text = normalizeAnswerText(answer.text)
    const values = [...answer.choices, ...(text ? [text] : [])]
    parts.push(`${questionOf(answer.question_id).name}: ${values.join(', ')}`)
  }
  return parts.join(' / ')
}

// ---------------------------------------------------------------------------
// 화면 표시용 (서버에는 보내지 않음, L3 5단계)
// ---------------------------------------------------------------------------

/** 답 하나의 값들 (고른 것 + 직접 입력). 건너뛰었으면 빈 목록 */
export function answerValues(answer: ClarifyAnswer): string[] {
  if (answer.skipped) return []
  const text = normalizeAnswerText(answer.text)
  return [...answer.choices, ...(text ? [text] : [])]
}

/**
 * 결과 화면 위 "추가로 고른 취향" 요약 (작업지시서 5장: "분위기 – …, 이야기 – …")
 * 건너뛴 답은 빼고, 남는 것이 없으면 null (요약 줄을 그리지 않음)
 */
export function summarizeAnswers(answers: readonly ClarifyAnswer[]): string | null {
  const parts = answers
    .filter((a) => answerValues(a).length > 0)
    .map((a) => `${questionOf(a.question_id).name} – ${answerValues(a).join(', ')}`)
  return parts.length > 0 ? parts.join(', ') : null
}

/** 두 답이 같은지 (이전으로 돌아갔다가 바꾸지 않고 다음을 눌렀는지 볼 때) */
export function sameAnswer(a: ClarifyAnswer | undefined, b: ClarifyAnswer | undefined): boolean {
  if (!a || !b) return false
  return (
    a.question_id === b.question_id &&
    a.skipped === b.skipped &&
    normalizeAnswerText(a.text) === normalizeAnswerText(b.text) &&
    a.choices.length === b.choices.length &&
    a.choices.every((c, i) => c === b.choices[i])
  )
}

/** 직접 입력에서 쓸 수 없는 문자(줄바꿈·제어·보이지 않는 서식 문자)를 지운다 (입력하는 동안) */
export function stripForbiddenText(text: string): string {
  return text.replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/gu, '')
}

// ---------------------------------------------------------------------------
// [임시] 언어권 · 형식 kdc 규칙 — backend/app/literature_rules.py 와 같음 (가짜 API용)
// ---------------------------------------------------------------------------

/** 언어권·형식을 골랐을 때 추천기에서 받아 올 후보 수 */
export const CANDIDATE_LIMIT = 50

const REGION_BY_DIGIT: Record<string, string> = { '1': '한국문학', '3': '일본문학', '4': '영미문학' }
const FORM_BY_DIGIT: Record<string, string> = { '1': '시', '3': '소설', '4': '수필·에세이' }

/** kdc → 언어권 (문학이 아니거나 모르면 null). 둘째 자리가 그 밖의 숫자면 기타 외국문학 */
export function regionOf(kdc: string | null | undefined): string | null {
  const k = (kdc ?? '').trim()
  const digit = k[1] ?? ''
  if (!k.startsWith('8') || !/^[0-9]$/.test(digit)) return null
  return REGION_BY_DIGIT[digit] ?? '기타 외국문학'
}

/** kdc → 형식 (문학이 아니거나 모르면 null). 813.8 로 시작하면 동화 */
export function formOf(kdc: string | null | undefined): string | null {
  const k = (kdc ?? '').trim()
  if (!k.startsWith('8')) return null
  if (k.startsWith('813.8')) return '동화'
  return FORM_BY_DIGIT[k[2] ?? ''] ?? null
}

/** 고른 언어권·형식에 맞는 책인지 (같은 묶음 안 OR, 묶음끼리 AND, 빈 묶음은 조건 없음, 문학만) */
export function matchesLiterature(kdc: string | null | undefined, regions: readonly string[], forms: readonly string[]): boolean {
  if (!(kdc ?? '').trim().startsWith('8')) return false
  if (regions.length > 0 && !regions.includes(regionOf(kdc) ?? '')) return false
  if (forms.length > 0 && !forms.includes(formOf(kdc) ?? '')) return false
  return true
}
