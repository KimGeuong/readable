// 취향 항목 목록 (추가 질문·로딩 L3, 작업지시서 3-2 · 3-5 → L6 6단계 설문 v3)
// ⚠️ backend/app/preferences.py 와 같아야 한다 (ID · 표시 글자 하나까지). 바꿀 때는 두 곳을 같이 바꾼다.
//    서버가 이 목록 밖의 값을 받으면 422 로 거절한다. 화면용 새 API는 만들지 않았다 (작업지시서 3-2).
// L6(11/29): PM 설문 v3 (survey-v3-lexical-reviewed-rc1)
//   - 분위기 9개 · 주제 16개는 **ID로 주고받고**(예: warm_comforting) 화면에는 표시 글자(label)를 보여 준다
//   - 장르 14개는 지금처럼 이름 그대로 (이름 = 보내는 값 = 표시 글자)
//   - 묶음마다 0~3개. 셋 합 1개 이상이면 추천 보기 (장르가 꼭 있어야 하지 않음)
import type { ClarifyQuestionId, PreferenceKey, Preferences } from '../types/api.ts'

/** 선택지 하나: 보내는 값 + 화면 글자 (+ "더 보기" 쪽 선택지인지, 화면 배치는 L6-2) */
export interface PreferenceOption {
  value: string
  label: string
  extra: boolean
}

export interface PreferenceGroup {
  key: PreferenceKey
  /** 화면 제목 */
  title: string
  /** 보내는 값 (장르는 이름, 분위기 · 주제는 ID), 화면 순서 */
  options: readonly string[]
  /** 최대 개수 (3) */
  max: number
}

/**
 * 세부 장르 14개 (L5 11/26): 실제 CSV detailed_genres 값 그대로, 순서 = 화면 순서.
 * "·"은 가운뎃점(U+00B7), "문학 비평·작법"은 가운데 띄어쓰기 1칸. backend/app/preferences.py GENRES 와 같아야 한다.
 */
export const GENRES: readonly string[] = [
  '로맨스', '판타지·무협', 'SF', '추리·스릴러', '공포·호러', '역사·전쟁', '모험',
  '성장·가족', '일상·힐링', '사회·심리', '동화·그림책', '에세이·기록', '시·희곡', '문학 비평·작법',
]
/** 묶음마다 최대 3개 (장르는 고른 순서 = 순위 1·2·3) */
export const GENRE_MAX = 3
export const MOOD_MAX = 3
export const TOPIC_MAX = 3

const option = (value: string, label: string, extra = false): PreferenceOption => ({ value, label, extra })

/** 분위기 9개 (순서 = 원본 display_order) */
export const MOOD_OPTIONS: readonly PreferenceOption[] = [
  option('warm_comforting', '따뜻하고 위로되는'),
  option('bright_humorous', '밝고 유쾌한'),
  option('calm_lyrical', '잔잔하고 서정적인'),
  option('moving', '감동적이고 뭉클한'),
  option('romantic', '설레고 낭만적인'),
  option('tense_immersive', '긴장감 있고 몰입되는'),
  option('dark_heavy', '어둡고 무거운'),
  option('mysterious_imaginative', '신비롭고 상상력을 자극하는'),
  option('thought_provoking', '생각할 거리를 주는'),
]

/** 관심 주제 16개 (순서 = 원본 display_order, 뒤 4개는 extra = "더 보기" 쪽)
 *  L6-2: 취향 모달에서는 extra 4개를 "더보기"를 눌러야 보이게 한다 (설문 페이지는 지금처럼 모두 보임) */
export const TOPIC_OPTIONS: readonly PreferenceOption[] = [
  option('love_romance', '사랑과 연애'),
  option('family', '가족과 부모·자녀'),
  option('friendship_relationships', '우정과 인간관계'),
  option('growth_identity', '성장과 자아 찾기'),
  option('mind_emotions', '마음과 감정'),
  option('everyday_life', '일상과 삶의 의미'),
  option('loss_mortality', '삶과 죽음·상실'),
  option('work_school_career', '일·학교·진로'),
  option('social_issues', '사회문제와 차별'),
  option('history', '역사와 시대'),
  option('travel_adventure', '여행과 모험'),
  option('nature_animals', '자연과 동물'),
  option('science_future', '과학과 미래', true),
  option('crime_mystery', '범죄와 미스터리', true),
  option('magic_imagination', '마법과 상상의 세계', true),
  option('literature_arts', '문학과 예술', true),
]

/** L6-2: "더보기" 쪽(extra) 선택지인지 (지금은 관심 주제 뒤 4개만) */
const EXTRA_VALUES: ReadonlySet<string> = new Set([...MOOD_OPTIONS, ...TOPIC_OPTIONS].filter((o) => o.extra).map((o) => o.value))
export function isExtraOption(value: string): boolean {
  return EXTRA_VALUES.has(value)
}

/** ID → 화면 글자 (분위기 · 주제). 장르 이름이나 모르는 값은 그대로 돌려준다 */
const LABELS: ReadonlyMap<string, string> = new Map([...MOOD_OPTIONS, ...TOPIC_OPTIONS].map((o) => [o.value, o.label]))
export function labelOf(value: string): string {
  return LABELS.get(value) ?? value
}

/**
 * 설문 3묶음 (순서 = 화면 순서 01~03, L5에서 언어권 · 형식 삭제)
 *   genres: 0~3개, 고른 순서 = 순위 / moods · topics: 0~3개 (ID) / 셋 합 1개 이상
 */
export const PREFERENCE_GROUPS: readonly PreferenceGroup[] = [
  { key: 'genres', title: '세부 장르', options: GENRES, max: GENRE_MAX },
  { key: 'moods', title: '글의 분위기', options: MOOD_OPTIONS.map((o) => o.value), max: MOOD_MAX },
  { key: 'topics', title: '관심 주제', options: TOPIC_OPTIONS.map((o) => o.value), max: TOPIC_MAX },
]

/** 4번째를 눌렀을 때 그 묶음 아래 안내 (장르 문구는 L5 그대로). L6-2: 설문 화면 · 취향 모달이 같이 씀 */
export const LIMIT_NOTICE: Record<PreferenceKey, string> = {
  genres: `장르는 ${GENRE_MAX}개까지 고를 수 있어요`,
  moods: `분위기는 ${MOOD_MAX}개까지 고를 수 있어요`,
  topics: `주제는 ${TOPIC_MAX}개까지 고를 수 있어요`,
}

/** 묶음 이름 → 묶음 */
export function groupOf(key: PreferenceKey): PreferenceGroup {
  const group = PREFERENCE_GROUPS.find((g) => g.key === key)
  if (!group) throw new Error(`모르는 설문 묶음: ${key}`)
  return group
}

export interface ClarifyQuestionDef {
  id: ClarifyQuestionId
  /** 추천기에 넘길 합친 문장과 결과 위 요약에 쓰는 짧은 이름 (예: "분위기 – 따뜻하고 위로되는") */
  name: string
  text: string
  /** 선택지 ID (L6: 설문과 같은 새 ID. 화면에는 labelOf 로 글자를 보여 줌) */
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
  return { genres: [], moods: [], topics: [] }
}

/** 고른 개수 (모든 묶음 합) */
export function countSelected(preferences: Preferences): number {
  return PREFERENCE_GROUPS.reduce((n, g) => n + preferences[g.key].length, 0)
}

/**
 * 고른 값들을 화면 글자 한 줄로: 장르는 **순위 순서**(고른 순서), 분위기 · 주제는 화면 순서
 *   예) ["성장·가족", "로맨스", "따뜻하고 위로되는"]
 * L6: 예전 "취향 선택: …" 검색 문장(buildSurveyQuery)은 없앴다 — 설문은 문장 없이 preferences 만 보낸다
 */
export function selectedLabels(preferences: Preferences): string[] {
  return PREFERENCE_GROUPS.flatMap((g) =>
    g.key === 'genres' ? [...preferences.genres] : g.options.filter((o) => preferences[g.key].includes(o)).map(labelOf),
  )
}
