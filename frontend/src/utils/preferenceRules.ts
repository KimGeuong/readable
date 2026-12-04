// 추가 질문 답 · 취향 설문 규칙 (L3). 화면 미리 안내와 가짜 API(mock.ts)가 같이 쓴다.
// ⚠️ 백엔드와 같은 규칙이어야 한다. 서버가 최종으로 검사한다 (화면 검사만 믿지 않음).
//   - 답 · 설문 검사       ↔ backend/app/schemas.py (ClarifyAnswer · AnswerList · Preferences)
//   - 합친 문장            ↔ backend/app/routers/recommend.py (build_recommender_query)
//   L3.2(12/04): 추가 질문 화면을 없앰 → 판단(Mock) · 화면 전용 함수는 지움.
//     답 검사 · 요약은 남김: /api/recommend 의 answers 칸(서버 약속)과 구글 복귀 옛 저장 값이 아직 쓴다
//   L5(11/26): 언어권 · 형식 kdc 규칙 사본은 서버에서 지워져 여기서도 지움
import {
  ANSWER_TEXT_MAX,
  CLARIFY_QUESTIONS,
  groupOf,
  labelOf,
  MAX_QUESTIONS,
  PREFERENCE_GROUPS,
  questionOf,
} from '../constants/preferences.ts'
import type { ClarifyAnswer, PreferenceKey, Preferences } from '../types/api.ts'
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

/**
 * 설문 값이 규칙에 맞는지 (서버 schemas.Preferences 와 같음, L5 → L6)
 *   모르는 묶음 없음(옛 regions · forms · story_types 도 모르는 묶음), 목록 안 값만(분위기 · 주제는 ID), 중복 없음,
 *   L6: 묶음마다 0~3개 (장르 필수 없앰). 생략한 묶음은 빈 목록. "셋 합 1개 이상"은 hasQueryOrPreferences 가 본다
 */
export function isValidPreferences(value: unknown): value is Partial<Preferences> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
  const record = value as Record<string, unknown>
  const keys = PREFERENCE_GROUPS.map((g) => g.key as string)
  if (Object.keys(record).some((k) => !keys.includes(k))) return false
  for (const group of PREFERENCE_GROUPS) {
    const values = record[group.key] ?? []
    if (!Array.isArray(values) || !values.every((v) => typeof v === 'string')) return false
    if (!noDuplicates(values) || !values.every((v) => group.options.includes(v))) return false
    if (values.length > group.max) return false
  }
  return true
}

/** 설문에서 고른 개수 (셋 합). 규칙에 맞는 값만 넣는다 */
function preferenceCount(preferences: Partial<Preferences> | null | undefined): number {
  if (!preferences) return 0
  return PREFERENCE_GROUPS.reduce((n, g) => n + (preferences[g.key]?.length ?? 0), 0)
}

/**
 * L6: 추천 요청에 문장이나 취향이 하나 이상 있는지 (서버 schemas.RecommendRequest 와 같음)
 *   - 문장(query)을 보냈다면 앞뒤 공백을 뺀 1~500자여야 한다 (빈 글자 · 공백만은 "보낸 것"이라 틀림)
 *   - 문장이 없으면 설문을 1개 이상 골라야 한다
 */
export function hasQueryOrPreferences(query: string | null | undefined, preferences: Partial<Preferences> | null | undefined): boolean {
  if (query !== null && query !== undefined) {
    const q = query.trim()
    return q.length > 0 && [...q].length <= QUERY_MAX
  }
  return preferenceCount(preferences) > 0
}
const QUERY_MAX = 500 // 검색 문장 최대 길이 (서버 QueryText 와 같음)

// ---------------------------------------------------------------------------
// 칩 하나 넣기 · 빼기 (L6-2: 설문 화면 · 취향 모달이 같이 씀)
// ---------------------------------------------------------------------------

/**
 * 칩 하나를 누른 결과
 *   - 이미 골랐으면 뺀다. 장르는 뒤 순위가 하나씩 당겨진다 (누른 순서 = 순위)
 *   - 새로 넣는데 그 묶음이 이미 3개면 바꾸지 않고 limited: true (화면은 "…는 3개까지" 안내)
 *   - 장르는 뒤에 붙이고(순위), 분위기 · 주제는 목록 순서를 지킨다 (요약이 항상 같은 순서가 되게)
 */
export function togglePreference(
  preferences: Preferences,
  key: PreferenceKey,
  option: string,
): { next: Preferences; limited: boolean } {
  const group = groupOf(key)
  const on = preferences[key].includes(option)
  if (!on && preferences[key].length >= group.max) return { next: preferences, limited: true }
  if (key === 'genres') {
    const genres = on ? preferences.genres.filter((g) => g !== option) : [...preferences.genres, option]
    return { next: { ...preferences, genres }, limited: false }
  }
  const values = group.options.filter((o) => (o === option ? !on : preferences[key].includes(o)))
  return { next: { ...preferences, [key]: values }, limited: false }
}

// (추가 질문 판단 Mock — nextQuestion · ALREADY_SAID_WORDS 는 L3.2 에서 지움: 화면이 더는 묻지 않음.
//  서버 backend/app/clarifier.py 는 그대로)

// ---------------------------------------------------------------------------
// 합친 문장 — backend/app/routers/recommend.py 의 build_recommender_query 와 같음
// ---------------------------------------------------------------------------

/** 원문 + 건너뛰지 않은 답마다 " / {질문 이름}: {고른 값들}, {직접 입력}" (답이 없으면 원문 그대로)
 *  L6: 고른 값은 ID 로 오므로 화면 글자로 바꿔 넣는다 (서버와 같음, 추천기 안에서만 쓰는 문장) */
export function buildRecommenderQuery(query: string, answers: readonly ClarifyAnswer[]): string {
  const parts = [query]
  for (const answer of answers) {
    if (answer.skipped) continue
    const text = normalizeAnswerText(answer.text)
    const values = [...answer.choices.map(labelOf), ...(text ? [text] : [])]
    parts.push(`${questionOf(answer.question_id).name}: ${values.join(', ')}`)
  }
  return parts.join(' / ')
}

// ---------------------------------------------------------------------------
// 화면 표시용 (서버에는 보내지 않음, L3 5단계)
// ---------------------------------------------------------------------------

/** 답 하나의 값들을 화면 글자로 (고른 것 + 직접 입력). 건너뛰었으면 빈 목록. L6: 고른 ID 는 표시 글자로 */
export function answerValues(answer: ClarifyAnswer): string[] {
  if (answer.skipped) return []
  const text = normalizeAnswerText(answer.text)
  return [...answer.choices.map(labelOf), ...(text ? [text] : [])]
}

/**
 * 결과 화면 위 "추가로 고른 취향" 요약 (작업지시서 5장. L8: "스토리 – …, 소재 – …")
 * 건너뛴 답은 빼고, 남는 것이 없으면 null (요약 줄을 그리지 않음)
 */
export function summarizeAnswers(answers: readonly ClarifyAnswer[]): string | null {
  const parts = answers
    .filter((a) => answerValues(a).length > 0)
    .map((a) => `${questionOf(a.question_id).name} – ${answerValues(a).join(', ')}`)
  return parts.length > 0 ? parts.join(', ') : null
}
// (추가 질문 화면 전용 sameAnswer · stripForbiddenText 는 L3.2 에서 화면과 함께 지움)
