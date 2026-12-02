// 저장한 취향 도우미 (L11.4). 취향 모달의 "내 취향" 줄과 가짜 API(mock.ts)가 같이 쓴다.
//
// ⚠️ 거르는 규칙은 서버(backend/app/routers/saved_preferences.py 의 read_saved)와 같다 (결정기록 L11.4 ⑤):
//   묶음마다 지금 그 묶음 목록에 있는 글자 ID 만 · 순서 그대로 · 중복은 한 번만 · 최대 개수까지 → 나머지는 뺀 개수로 셈
//   서버가 이미 걸러서 주지만, 화면도 한 번 더 거른다 (mock 모드 · 화면과 서버의 버튼 목록이 잠깐 다를 때를 막으려고)
import { emptyPreferences, PREFERENCE_GROUPS } from '../constants/preferences.ts'
import type { Preferences } from '../types/api.ts'

/** 저장값을 지금 버튼 목록에 맞게 거른다. 객체가 아니면 빈 취향 (뺀 개수 0) */
export function cleanSavedPreferences(value: unknown): { preferences: Preferences; removed: number } {
  const preferences = emptyPreferences()
  let removed = 0
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return { preferences, removed }
  const record = value as Record<string, unknown>
  for (const group of PREFERENCE_GROUPS) {
    const raw = Array.isArray(record[group.key]) ? (record[group.key] as unknown[]) : []
    const kept: string[] = []
    for (const v of raw) {
      if (typeof v === 'string' && group.options.includes(v) && !kept.includes(v) && kept.length < group.max) kept.push(v)
      else removed += 1
    }
    preferences[group.key] = kept
  }
  return { preferences, removed }
}

/** 두 취향이 같은지 (장르는 순서 = 순위라 순서까지 같아야 같음) */
export function samePreferences(a: Preferences, b: Preferences): boolean {
  return PREFERENCE_GROUPS.every((g) => a[g.key].length === b[g.key].length && a[g.key].every((v, i) => v === b[g.key][i]))
}

/** 저장 시각 → "12월 3일" (이 기기의 시간대). 읽을 수 없는 값이면 null */
export function savedDateText(iso: string | null): string | null {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return `${date.getMonth() + 1}월 ${date.getDate()}일`
}
