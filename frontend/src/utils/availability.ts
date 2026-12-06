// L10: 대출 상태 → 카드에 보일 글자 (순수 함수, 화면 코드와 ui-check 가 같은 규칙을 보게)
//
// - 문구는 PM 노션 그대로: 대출 가능 (조회 기준) / 대출 불가 (조회 기준) / 소장 확인 필요 / 상태 확인 불가
// - "실시간"이라고 쓰지 않는다 (정보나루 loanAvailable 은 전날 기준)
// - 시각은 한국 시간 "12월 2일 10:05" 모양 (점(.)이 없는 모양 → 화면에 0.xx 점수처럼 보이는 숫자가 생기지 않게)
// - 실패 · 모르는 값은 모두 "상태 확인 불가" (실패를 "대출 불가"로 보이지 않게)
import type { AvailabilityItem, AvailabilityStatus } from '../types/api.ts'

export const LOAN_LOADING_TEXT = '대출 상태 확인 중…'

export const LOAN_STATUS_LABELS: Record<AvailabilityStatus, string> = {
  available: '대출 가능 (조회 기준)',
  unavailable: '대출 불가 (조회 기준)',
  check_holding: '소장 확인 필요',
  unknown: '상태 확인 불가',
}

/** 대출 상태를 받아 올 도서관 (정보나루 libCode 111467) + 공식 홈페이지 (김경 확인 12/02) */
export const LOAN_LIBRARY = {
  name: '마포중앙도서관',
  homepage: 'https://mplib.mapo.go.kr/mcl/index.do',
}

// (L10 의 결과 카드 아래 안내 LOAN_NOTE 는 D4 4단계에서 없앰: 그 자리는 AI 추천 안내, 대출 안내는 꼬리말 문구로 — constants/notices.ts)

const KST_OFFSET_MS = 9 * 60 * 60 * 1000 // 한국 시간 = UTC + 9시간 (서머타임 없음)

/** "2026-12-02T01:05:00Z" → "12월 2일 10:05" (한국 시간). 읽을 수 없는 값이면 null */
export function formatKst(iso: string | null): string | null {
  if (!iso) return null
  const time = Date.parse(iso)
  if (Number.isNaN(time)) return null
  const kst = new Date(time + KST_OFFSET_MS) // 브라우저 시간대와 상관없이 UTC 값으로 읽어 한국 시간을 만든다
  const hh = String(kst.getUTCHours()).padStart(2, '0')
  const mm = String(kst.getUTCMinutes()).padStart(2, '0')
  return `${kst.getUTCMonth() + 1}월 ${kst.getUTCDate()}일 ${hh}:${mm}`
}

const KNOWN: AvailabilityStatus[] = ['available', 'unavailable', 'check_holding', 'unknown']

/** 서버가 모르는 상태 글자를 보내도 "상태 확인 불가"로 (화면이 깨지거나 엉뚱한 문구가 나오지 않게) */
export function safeStatus(item: AvailabilityItem | null | undefined): AvailabilityStatus {
  return item && KNOWN.includes(item.status) ? item.status : 'unknown'
}

/** 카드 한 줄 글자. undefined = 아직 조회 중
 *  조회 시각은 "대출 가능 · 대출 불가"(조회 기준 문구)에만 붙임. 소장 확인 필요 · 상태 확인 불가는 문구만 (결정기록 L10 ⑥) */
export function loanText(item: AvailabilityItem | null | undefined): string {
  if (item === undefined) return LOAN_LOADING_TEXT
  const status = safeStatus(item)
  const label = LOAN_STATUS_LABELS[status]
  if ((status !== 'available' && status !== 'unavailable') || !item) return label
  const at = formatKst(item.checked_at)
  if (!at) return label
  return `${label} · ${at}${item.stale ? ' (이전 조회)' : ''}`
}

// ---------------------------------------------------------------------------
// L11.5: 나만의 도서관(서재) 카드의 대출 배지
// ---------------------------------------------------------------------------

/** 대출 조회 API 한 번에 물을 수 있는 최대 권수 (서버 app/availability.py 의 MAX_ISBNS 와 같은 값) */
export const LOAN_BATCH_SIZE = 5

/** 서재 배지 글자: PM 요청(12/04)대로 짧게. "대출 가능" · "대출 불가"만 줄이고, 그 밖은 결과 카드와 같은 문구
 *  undefined = 아직 조회 중 → "대출 상태 확인 중…" */
export function shelfLoanText(item: AvailabilityItem | null | undefined): string {
  if (item === undefined) return LOAN_LOADING_TEXT
  const status = safeStatus(item)
  if (status === 'available') return '대출 가능'
  if (status === 'unavailable') return '대출 불가'
  return LOAN_STATUS_LABELS[status]
}

/** 목록을 size 개씩 자른다: [a,b,c,d,e,f,g] → [[a..e],[f,g]] (서재 대출 조회를 5권씩 나눠 부를 때) */
export function chunk<T>(list: readonly T[], size: number): T[][] {
  const out: T[][] = []
  for (let i = 0; i < list.length; i += size) out.push(list.slice(i, i + size))
  return out
}
