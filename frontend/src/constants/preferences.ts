// 취향 항목 목록 (추가 질문·로딩 L3 → L6 설문 v3 → L8 취향 버튼 30개)
// ⚠️ backend/app/preferences.py 와 같아야 한다 (ID · 표시 글자 하나까지). 바꿀 때는 두 곳을 같이 바꾼다.
//    서버가 이 목록 밖의 값을 받으면 422 로 거절한다. 화면용 새 API는 만들지 않았다 (작업지시서 3-2).
// L8(11/30): PM 취향 버튼 30개 (C:\dev\v4\읽어볼래_취향버튼_30.csv)
//   - 장르 7(GB01~07) · 스토리 11(SB01~11) · 소재 12(MB01~12), 질문마다 0~3개. **버튼 ID로 주고받고** 화면에는 글자
//   - 칸 이름은 그대로 (API 약속): genres = 장르 버튼, moods = 스토리 버튼, topics = 소재 버튼
//   - 검색 상자 태그 · 요약에서는 스토리 · 소재 글자 앞에 항상 질문 이름을 붙인다
//     ("스토리 · 만남·연애·이별" / "소재 · 사랑·연애", 결정기록 L8 ②)
//   - L8.1(12/04, PM 요청): SB02 표시명만 "사랑·연애" → "만남·연애·이별" (ID 그대로). 서버 preferences.py 와 같은 글자
//   - "더보기"는 없앰 (새 목록에 extra 구분이 없음, 결정기록 L8 ⑩)
import type { ClarifyQuestionId, PreferenceKey, Preferences } from '../types/api.ts'

/** 선택지 하나: 보내는 값(버튼 ID) + 화면 글자 */
export interface PreferenceOption {
  value: string
  label: string
}

export interface PreferenceGroup {
  key: PreferenceKey
  /** 화면 제목 (= 모달 탭 이름) */
  title: string
  /** 보내는 값 (버튼 ID), 화면 순서 */
  options: readonly string[]
  /** 최대 개수 (3) */
  max: number
}

const option = (value: string, label: string): PreferenceOption => ({ value, label })

/** 질문 1 장르 7개 (순서 = 원본 display_order). "·"은 가운뎃점(U+00B7) */
export const GENRE_OPTIONS: readonly PreferenceOption[] = [
  option('GB01', '로맨스'),
  option('GB02', '추리·스릴러'),
  option('GB03', '판타지·SF'),
  option('GB04', '역사·시대물'),
  option('GB05', '일반 문학'),
  option('GB06', '에세이'),
  option('GB07', '기타 문학 형식'),
]

/** 질문 2 스토리 11개 */
export const STORY_OPTIONS: readonly PreferenceOption[] = [
  option('SB01', '성장·인생'),
  option('SB02', '만남·연애·이별'), // L8.1: PM 12/04 표시명 변경 (ID 그대로)
  option('SB03', '관계·갈등'),
  option('SB04', '사건·범죄'),
  option('SB05', '판타지·모험'),
  option('SB06', '경험·실화'),
  option('SB07', '따뜻하고 편안한 분위기'),
  option('SB08', '즐겁고 설레는 분위기'),
  option('SB09', '슬프고 감성적인 분위기'),
  option('SB10', '긴장감 있고 어두운 분위기'),
  option('SB11', '비판적 이야기'),
]

/** 질문 3 소재 12개 */
export const MATERIAL_OPTIONS: readonly PreferenceOption[] = [
  option('MB01', '사랑·연애'),
  option('MB02', '가족·인간관계'),
  option('MB03', '자아·심리'),
  option('MB04', '일상·취미·생활'),
  option('MB05', '추리·범죄 소재'),
  option('MB06', '판타지·초자연적 존재'),
  option('MB07', '과학·미래사회'),
  option('MB08', '사회문제·가치관'),
  option('MB09', '역사·시대적 배경'),
  option('MB10', '공간·생활 배경'),
  option('MB11', '인물·직업'),
  option('MB12', '기타 관심 소재'),
]

/** 질문마다 최대 3개 (장르는 고른 순서 = 순위 1·2·3) */
export const GENRE_MAX = 3
export const STORY_MAX = 3
export const MATERIAL_MAX = 3

/** 버튼 ID → 화면 글자. 모르는 값은 그대로 돌려준다 */
const LABELS: ReadonlyMap<string, string> = new Map(
  [...GENRE_OPTIONS, ...STORY_OPTIONS, ...MATERIAL_OPTIONS].map((o) => [o.value, o.label]),
)
export function labelOf(value: string): string {
  return LABELS.get(value) ?? value
}

/** 설문 3묶음 (순서 = 모달 탭 순서). 칸 이름(genres · moods · topics)은 API 약속이라 그대로 */
export const PREFERENCE_GROUPS: readonly PreferenceGroup[] = [
  { key: 'genres', title: '장르', options: GENRE_OPTIONS.map((o) => o.value), max: GENRE_MAX },
  { key: 'moods', title: '스토리', options: STORY_OPTIONS.map((o) => o.value), max: STORY_MAX },
  { key: 'topics', title: '소재', options: MATERIAL_OPTIONS.map((o) => o.value), max: MATERIAL_MAX },
]

/** 4번째를 눌렀을 때 그 탭 아래 안내 (서버 422 문구와 같은 말: "장르는 · 스토리는 · 소재는 3개까지") */
export const LIMIT_NOTICE: Record<PreferenceKey, string> = {
  genres: `장르는 ${GENRE_MAX}개까지 고를 수 있어요`,
  moods: `스토리는 ${STORY_MAX}개까지 고를 수 있어요`,
  topics: `소재는 ${MATERIAL_MAX}개까지 고를 수 있어요`,
}

/** 묶음 이름 → 묶음 */
export function groupOf(key: PreferenceKey): PreferenceGroup {
  const group = PREFERENCE_GROUPS.find((g) => g.key === key)
  if (!group) throw new Error(`모르는 설문 묶음: ${key}`)
  return group
}

/**
 * 고른 값 하나를 태그 · 요약 글자로 (결정기록 L8 ②)
 *   장르: "1순위 · 로맨스" (rank = 0부터의 순위) / 스토리 · 소재: "스토리 · 만남·연애·이별", "소재 · 사랑·연애"
 */
export function tagLabel(key: PreferenceKey, value: string, rank: number): string {
  return key === 'genres' ? `${rank + 1}순위 · ${labelOf(value)}` : `${groupOf(key).title} · ${labelOf(value)}`
}

/** 검색 상자 태그 · 모달 요약에 그릴 목록 (장르 순위 순 → 스토리 → 소재, 각각 고른 값의 순서) */
export function preferenceTags(preferences: Preferences): { key: PreferenceKey; value: string; label: string }[] {
  return PREFERENCE_GROUPS.flatMap((g) => preferences[g.key].map((value, i) => ({ key: g.key, value, label: tagLabel(g.key, value, i) })))
}

export interface ClarifyQuestionDef {
  id: ClarifyQuestionId
  /** 추천기에 넘길 합친 문장과 결과 위 요약에 쓰는 짧은 이름 (예: "스토리 – 성장·인생") */
  name: string
  text: string
  /** 선택지 ID (설문의 스토리 · 소재 버튼과 같은 목록. 화면에는 labelOf 로 글자를 보여 줌) */
  options: readonly string[]
}

/** 추가 질문 (이 순서로 묻는다). id 는 API 약속이라 mood · theme 그대로 (서버 preferences.py 와 같음) */
export const CLARIFY_QUESTIONS: readonly ClarifyQuestionDef[] = [
  { id: 'mood', name: '스토리', text: '어떤 이야기를 읽고 싶나요?', options: groupOf('moods').options },
  { id: 'theme', name: '소재', text: '어떤 소재에 관심이 있나요?', options: groupOf('topics').options },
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
 * 결과 위 "고른 취향: …" 한 줄용 글자: 장르는 **순위 순서**로 글자만, 스토리 · 소재는 화면 순서로 질문 이름을 붙여
 *   예) ["일반 문학", "로맨스", "스토리 · 만남·연애·이별", "소재 · 사랑·연애"]
 *   (장르는 L6-2 그대로 순위 표시 없이, 스토리 · 소재는 L8 ② 질문 이름 붙이기)
 */
export function selectedLabels(preferences: Preferences): string[] {
  return PREFERENCE_GROUPS.flatMap((g) =>
    g.key === 'genres'
      ? preferences.genres.map(labelOf)
      : g.options.filter((o) => preferences[g.key].includes(o)).map((o) => tagLabel(g.key, o, 0)),
  )
}
