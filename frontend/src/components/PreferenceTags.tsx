// 검색 상자 안 "적용한 취향" 태그 (L6-2 3단계, 작업지시서 0-2)
//   장르는 "1순위 · ○○" (순위 순), 분위기 · 주제는 표시 글자 (목록 순서)
//   태그마다 × 버튼: 그 취향 하나만 뺀다. 장르를 빼면 뒤 순위가 당겨진다 (빼는 계산은 부모가 togglePreference 로)
//   하나도 없으면 아무것도 그리지 않는다
import { labelOf } from '../constants/preferences.ts'
import type { PreferenceKey, Preferences } from '../types/api.ts'

interface Props {
  preferences: Preferences
  /** × 를 누름: 어느 묶음의 어느 값인지 */
  onRemove: (key: PreferenceKey, value: string) => void
}

/** 화면에 그릴 태그 목록 (장르 → 분위기 → 주제 순) */
function tagsOf(preferences: Preferences): { key: PreferenceKey; value: string; label: string }[] {
  return [
    ...preferences.genres.map((value, i) => ({ key: 'genres' as const, value, label: `${i + 1}순위 · ${value}` })),
    ...preferences.moods.map((value) => ({ key: 'moods' as const, value, label: labelOf(value) })),
    ...preferences.topics.map((value) => ({ key: 'topics' as const, value, label: labelOf(value) })),
  ]
}

export function PreferenceTags({ preferences, onRemove }: Props) {
  const tags = tagsOf(preferences)
  if (tags.length === 0) return null
  return (
    <ul className="pref-tags" aria-label="적용한 취향">
      {tags.map((tag) => (
        <li key={`${tag.key}:${tag.value}`} className="pref-tag">
          <span>{tag.label}</span>
          {/* 화면 낭독기에는 "○○ 삭제"로 읽힌다 (× 글자는 숨김) */}
          <button type="button" className="pref-tag-remove" aria-label={`${tag.label} 삭제`} onClick={() => onRemove(tag.key, tag.value)}>
            <span aria-hidden="true">×</span>
          </button>
        </li>
      ))}
    </ul>
  )
}
