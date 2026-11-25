// 취향 항목 목록 (추가 질문·로딩 L3, 작업지시서 3-2 · 3-5)
// ⚠️ backend/app/preferences.py 와 같아야 한다 (글자 하나까지). 바꿀 때는 두 곳을 같이 바꾼다.
//    서버가 이 목록 밖의 값을 받으면 422 로 거절한다. 화면용 새 API는 만들지 않았다 (작업지시서 3-2).
import type { ClarifyQuestionId, PreferenceKey, Preferences } from '../types/api.ts'

export interface PreferenceGroup {
  key: PreferenceKey
  /** 화면 제목 */
  title: string
  options: readonly string[]
}

/** 설문 5묶음 (순서 = 화면 순서 01~05). 모두 여러 개 선택 */
export const PREFERENCE_GROUPS: readonly PreferenceGroup[] = [
  { key: 'regions', title: '언어권', options: ['한국문학', '일본문학', '영미문학', '기타 외국문학'] },
  { key: 'forms', title: '형식', options: ['소설', '시', '수필·에세이', '동화'] },
  { key: 'story_types', title: '이야기 유형', options: ['로맨스', '판타지', '추리', '성장', '힐링', '미스터리'] },
  {
    key: 'moods',
    title: '글의 분위기',
    options: [
      '따뜻하고 잔잔한',
      '위로와 공감',
      '몰입감 있는',
      '유쾌하고 가벼운',
      '생각할 거리가 있는',
      '긴장감과 반전',
      '성장과 도전',
      '현실적인 이야기',
    ],
  },
  {
    key: 'topics',
    title: '관심 주제',
    options: ['관계와 사람', '가족', '일상과 휴식', '상처와 회복', '희망과 꿈', '여운이 남는 이야기'],
  },
]

/** 묶음 이름 → 묶음 */
export function groupOf(key: PreferenceKey): PreferenceGroup {
  const group = PREFERENCE_GROUPS.find((g) => g.key === key)
  if (!group) throw new Error(`모르는 설문 묶음: ${key}`)
  return group
}

export interface ClarifyQuestionDef {
  id: ClarifyQuestionId
  /** 추천기에 넘길 합친 문장과 결과 위 요약에 쓰는 짧은 이름 (예: "분위기 – 위로와 공감") */
  name: string
  text: string
  options: readonly string[]
}

/** 추가 질문 (이 순서로 묻는다). 선택지는 위 설문 목록을 그대로 쓴다 */
export const CLARIFY_QUESTIONS: readonly ClarifyQuestionDef[] = [
  { id: 'mood', name: '분위기', text: '어떤 분위기의 책을 읽고 싶나요?', options: groupOf('moods').options },
  { id: 'theme', name: '이야기', text: '어떤 이야기에 관심이 있나요?', options: groupOf('topics').options },
]

export function questionOf(id: ClarifyQuestionId): ClarifyQuestionDef {
  const question = CLARIFY_QUESTIONS.find((q) => q.id === id)
  if (!question) throw new Error(`모르는 질문: ${id}`)
  return question
}

/** 추가 질문은 최대 2번 */
export const MAX_QUESTIONS = 2
/** 직접 입력 최대 글자 수 (앞뒤 공백을 뺀 뒤) */
export const ANSWER_TEXT_MAX = 100

/** 아무것도 고르지 않은 설문 */
export function emptyPreferences(): Preferences {
  return { regions: [], forms: [], story_types: [], moods: [], topics: [] }
}

/** 고른 개수 (모든 묶음 합) */
export function countSelected(preferences: Preferences): number {
  return PREFERENCE_GROUPS.reduce((n, g) => n + preferences[g.key].length, 0)
}

/** 고른 값들을 화면 순서대로 한 줄로 (예: ["한국문학", "소설", "성장"]) */
export function selectedValues(preferences: Preferences): string[] {
  return PREFERENCE_GROUPS.flatMap((g) => g.options.filter((o) => preferences[g.key].includes(o)))
}

/**
 * 설문 → 검색 문장 (작업지시서 3-3): "취향 선택: " + 고른 값들을 ", "로
 *   예) "취향 선택: 한국문학, 소설, 성장, 따뜻하고 잔잔한"
 * 모든 선택지를 다 골라도 500자보다 훨씬 짧아서, 기존 "문장 1~500자" 검사를 바꾸지 않아도 된다.
 */
export function buildSurveyQuery(preferences: Preferences): string {
  return `취향 선택: ${selectedValues(preferences).join(', ')}`
}
