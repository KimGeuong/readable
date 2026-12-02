// 화면 2: 추천 결과 Top 5 카드
// 상태: 로딩 → (성공: 카드 / 결과 없음) 또는 (실패: 오류 안내)
// 디자인 v2: 경로(처음 / 추천 결과) → "이런 책은 어떠세요?" + 검색 문장 → 카드 목록
//   ※ "← 다시 검색", 경로의 "처음", "다른 문장으로 검색" 은 모두 같은 동작(onBack: 검색 화면, 이전 입력 유지)
//   ※ L3 6단계: 취향 설문에서 왔으면 "다른 문장으로 검색" 자리에 "취향 다시 고르기"(설문 화면, 고른 것 유지)
//     L6-2 3단계: 설문 화면이 없어져 "취향 다시 고르기" → 홈으로 간 뒤 취향 모달 (고른 것 · 문장 유지, 결정기록 L6-2 ②)
//     L6-2 4단계 (작업지시서 0-2): 결과 위 요약은 있는 것을 모두 — 문장이 있으면 "처음 요청: “…”"(+ 추가로 고른 취향),
//       취향이 있으면 "고른 취향: …". 문장 + 취향이면 두 줄 다. 오른쪽 버튼은 취향이 있으면 "취향 다시 고르기"(지금과 같음)
//     L10: 카드가 뜬 "뒤에" 대출 상태를 따로 조회 (추천은 기다리지 않음). 조회가 실패해도 결과 화면은 그대로이고
//       모든 카드가 "상태 확인 불가". 안내 문구 + 도서관 홈페이지 링크는 카드 목록 아래 한 번만 (카드 전체가 버튼이라 안에 못 넣음)
//   D1 (시안 v12, 김경 결정 12/02): 제목 아래 요약 줄 · 오른쪽 버튼을 "현재 검색 조건" 칸(aside.results-conditions)으로 옮김
//     - 클래스 이름(.results-query · .results-answers · .results-preferences)과 글자는 그대로 → 같은 내용을 두 번 보이지 않음
//     - 우리에게 있는 값만 (시안의 "대상 도서관 · 발굴 대상"은 안 넣음)
//     - 넓은 화면(1100px 이상): 왼쪽 [제목 · 카드] | 오른쪽 [조건 칸]. 좁은 화면: 제목 → 조건 칸 → 카드 (읽는 순서 = 화면 순서)
import { useCallback, useEffect, useState } from 'react'
import { getAvailability, recommend } from '../api/index.ts'
import { BookCard } from '../components/BookCard.tsx'
import { HomepageLink } from '../components/HomepageLink.tsx'
import { EmptyState } from '../components/status/EmptyState.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { countSelected, selectedLabels } from '../constants/preferences.ts'
import { useApi } from '../hooks/useApi.ts'
import type { AvailabilityItem, RecommendRequest, RecommendedBook } from '../types/api.ts'
import { LOAN_LIBRARY, LOAN_NOTE } from '../utils/availability.ts'
import { toUserMessage } from '../utils/errorMessage.ts'
import { summarizeAnswers } from '../utils/preferenceRules.ts'

// L3 로딩 보완 문구 (작업지시서 5장, 그대로 쓰기)
const LOADING_GUIDE = '말씀해 주신 취향에 맞는 책을 살펴보고 있어요. 추천할 책을 찾으면 바로 보여드릴게요.'
const LOADING_SLOW = '조금 더 시간이 걸리고 있어요. 결과가 준비되면 바로 보여드릴게요.'

/** L10: 대출 조회 한 번에 보낼 수 있는 최대 권수 (서버 규칙과 같음) */
const AVAILABILITY_BATCH = 5

/** 어떤 책 목록에 대한 대출 조회 결과인지(key) + 책 번호 → 상태 (없는 책 = 상태 확인 불가) */
interface LoanState {
  key: string
  items: Map<string, AvailabilityItem>
}

/** 대출 상태를 5권씩 나눠 조회. 하나라도 실패하면 전체 실패 → 화면은 모두 "상태 확인 불가" */
async function loadAvailability(isbns: string[]): Promise<AvailabilityItem[]> {
  const batches: string[][] = []
  for (let i = 0; i < isbns.length; i += AVAILABILITY_BATCH) batches.push(isbns.slice(i, i + AVAILABILITY_BATCH))
  return (await Promise.all(batches.map((batch) => getAvailability(batch)))).flat()
}

/** L10: 결과 책들의 대출 상태. 반환값: 책 번호 → undefined(조회 중) / null(상태 확인 불가) / 상태 */
function useAvailability(books: RecommendedBook[] | null) {
  const [loan, setLoan] = useState<LoanState | null>(null)
  const isbns = books?.map((b) => b.isbn13) ?? []
  const key = isbns.join(',')

  useEffect(() => {
    if (!key) return
    let ignore = false // 다른 검색으로 바뀐 뒤 늦게 온 결과는 버림
    loadAvailability(key.split(',')).then(
      (items) => {
        if (!ignore) setLoan({ key, items: new Map(items.map((item) => [item.isbn13, item])) })
      },
      (error: unknown) => {
        // 실패해도 결과 화면 오류로 만들지 않음. 원인은 개발 중에만 콘솔에 (화면에는 "상태 확인 불가"만)
        if (import.meta.env.DEV) console.error('[대출 상태 조회 실패]', error)
        if (!ignore) setLoan({ key, items: new Map() })
      },
    )
    return () => {
      ignore = true
    }
  }, [key])

  return (isbn13: string): AvailabilityItem | null | undefined =>
    loan?.key === key ? (loan.items.get(isbn13) ?? null) : undefined
}

interface Props {
  request: RecommendRequest
  /** 카드 선택: 책 번호 + 그 책의 추천 이유 */
  onSelect: (isbn13: string, reason: string) => void
  /** 검색 화면으로 (이전 입력 유지) */
  onBack: () => void
  /** 같은 문장으로 장르만 '전체'로 바꿔 다시 검색 */
  onSearchAllGenres: () => void
  /** L3: 취향 다시 고르기 (L6-2: 홈 + 취향 모달, 고른 것은 그대로) */
  onReselectPreferences: () => void
  // ---- 로그인 L1: ♡ 내 책장 ----
  /** 내 책장에 담긴 책 번호들 */
  savedIsbns: ReadonlySet<string>
  /** 담기·빼기 요청 중인 책 번호들 */
  savingIsbns: ReadonlySet<string>
  onToggleSave: (isbn13: string) => void
}

export function ResultsPage({
  request,
  onSelect,
  onBack,
  onSearchAllGenres,
  onReselectPreferences,
  savedIsbns,
  savingIsbns,
  onToggleSave,
}: Props) {
  // L6-2: 문장 · 취향을 각각 보냈는지 (L3 의 fromSurvey 를 둘로 나눔: 이제 둘 다 보낼 수 있음)
  //   검색 화면은 취향이 0개면 preferences 칸을 빼고 보낸다. 구글 복귀 등으로 빈 묶음만 와도 "취향 없음"으로 본다
  const query = request.query?.trim() ?? ''
  const hasQuery = query.length > 0
  const hasPreferences = request.preferences != null && countSelected(request.preferences) > 0
  // request 가 바뀔 때만 새 요청 함수를 만든다 (useCallback)
  const load = useCallback(() => recommend(request), [request])
  const { state, retry } = useApi(load)
  // L10: 추천 결과가 도착한 뒤에만 대출 상태 조회 (결과가 없거나 실패면 조회하지 않음)
  const availabilityOf = useAvailability(state.status === 'success' ? state.data.books : null)
  // L3: 추가 질문에서 고른 답 요약 (건너뛴 답은 빼고, 없으면 줄을 그리지 않음)
  const answersSummary = summarizeAnswers(request.answers ?? [])

  return (
    <section>
      {/* 위쪽 줄: 돌아가기 + 지금 위치(경로) */}
      <div className="page-top">
        <button type="button" className="link-button" onClick={onBack}>
          ← 다시 검색
        </button>
        <nav className="breadcrumb" aria-label="현재 위치">
          <ol>
            <li>
              <button type="button" className="breadcrumb-link" onClick={onBack}>
                처음
              </button>
            </li>
            <li aria-current="page">추천 결과</li>
          </ol>
        </nav>
      </div>

      {/* D1: [제목] [현재 검색 조건] [카드·상태] 세 칸. 넓은 화면에서는 조건 칸이 오른쪽 세로로 (CSS grid) */}
      <div className="results-layout">
        {/* 제목 (D1: 요약 줄 · 버튼은 아래 "현재 검색 조건" 칸으로) */}
        <div className="results-intro">
          <p className="section-eyebrow">FOR YOU · 책 추천</p>
          <h1>이런 책은 어떠세요?</h1>
          <p className="results-lead">대출 횟수가 적다고 책의 이야기까지 가벼운 건 아니에요.</p>
        </div>

        {/* D1: 현재 검색 조건 칸 (aside = 본문 옆 보조 정보. 화면 낭독기는 "현재 검색 조건" 영역으로 읽음) */}
        <aside className="results-conditions" aria-labelledby="results-conditions-title">
          <h2 id="results-conditions-title" className="results-conditions-title">
            현재 검색 조건
          </h2>
          {/* L3 (작업지시서 3-6): 문장 검색이면 "처음 요청: “…”" + 추가로 고른 취향, 설문이면 "고른 취향: …"
              6단계에서 장르 드롭다운을 없애며 "· 장르" 표시도 뺌
              L6-2 4단계: 둘 중 하나가 아니라 있는 것을 모두 보여 준다 (문장 + 취향이면 두 줄) */}
          {hasQuery && (
            <p className="results-query">
              처음 요청: “<strong>{query}</strong>”
            </p>
          )}
          {answersSummary && <p className="results-query results-answers">추가로 고른 취향: {answersSummary}</p>}
          {hasPreferences && request.preferences && (
            <p className="results-query results-preferences">
              고른 취향: <strong>{selectedLabels(request.preferences).join(', ')}</strong>
            </p>
          )}
          {/* 취향이 있으면 "취향 다시 고르기", 없으면 "다른 문장으로 검색"(← 다시 검색과 같은 동작) */}
          {hasPreferences ? (
            <button type="button" className="secondary" onClick={onReselectPreferences}>
              취향 다시 고르기
            </button>
          ) : (
            <button type="button" className="secondary" onClick={onBack}>
              <span aria-hidden="true">⌕ </span>다른 문장으로 검색
            </button>
          )}
        </aside>

        {/* 카드 목록 또는 상태 화면 (로딩 · 실패 · 결과 없음) */}
        <div className="results-body">
          {state.status === 'loading' && (
            <LoadingState
              message="추천 책을 찾고 있어요…"
              skeletonCount={request.top_k ?? 5}
              description={LOADING_GUIDE}
              progressBar
              slowNotice={LOADING_SLOW}
            />
          )}

          {state.status === 'error' && (
            <ErrorState
              message={toUserMessage(state.error, 'recommend')}
              onRetry={retry}
              backLabel="검색 화면으로"
              onBack={onBack}
            />
          )}

          {state.status === 'success' && state.data.books.length === 0 && (
            <EmptyState
              hasGenre={Boolean(request.genre)}
              onSearchAgain={onBack}
              onSearchAllGenres={onSearchAllGenres}
              onReselectPreferences={hasPreferences ? onReselectPreferences : undefined}
            />
          )}

          {state.status === 'success' && state.data.books.length > 0 && (
            <>
              <ol className="card-list">
                {state.data.books.map((book, i) => (
                  <BookCard
                    key={book.isbn13}
                    book={book}
                    rank={i + 1}
                    onSelect={onSelect}
                    saved={savedIsbns.has(book.isbn13)}
                    saving={savingIsbns.has(book.isbn13)}
                    onToggleSave={onToggleSave}
                    availability={availabilityOf(book.isbn13)}
                  />
                ))}
              </ol>
              {/* L10: 카드 밖에 한 번만 (카드 전체가 버튼이라 링크를 안에 넣을 수 없음) */}
              <p className="loan-note">
                {LOAN_NOTE} <HomepageLink url={LOAN_LIBRARY.homepage} label={LOAN_LIBRARY.name} />
              </p>
            </>
          )}
        </div>
      </div>
    </section>
  )
}
