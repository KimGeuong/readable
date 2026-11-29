// 화면 2: 추천 결과 Top 5 카드
// 상태: 로딩 → (성공: 카드 / 결과 없음) 또는 (실패: 오류 안내)
// 디자인 v2: 경로(처음 / 추천 결과) → "이런 책은 어떠세요?" + 검색 문장 → 카드 목록
//   ※ "← 다시 검색", 경로의 "처음", "다른 문장으로 검색" 은 모두 같은 동작(onBack: 검색 화면, 이전 입력 유지)
//   ※ L3 6단계: 취향 설문에서 왔으면 "다른 문장으로 검색" 자리에 "취향 다시 고르기"(설문 화면, 고른 것 유지)
//     L6-2 3단계: 설문 화면이 없어져 "취향 다시 고르기" → 홈으로 간 뒤 취향 모달 (고른 것 · 문장 유지, 결정기록 L6-2 ②)
//     L6-2 4단계 (작업지시서 0-2): 결과 위 요약은 있는 것을 모두 — 문장이 있으면 "처음 요청: “…”"(+ 추가로 고른 취향),
//       취향이 있으면 "고른 취향: …". 문장 + 취향이면 두 줄 다. 오른쪽 버튼은 취향이 있으면 "취향 다시 고르기"(지금과 같음)
import { useCallback } from 'react'
import { recommend } from '../api/index.ts'
import { BookCard } from '../components/BookCard.tsx'
import { EmptyState } from '../components/status/EmptyState.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { countSelected, selectedLabels } from '../constants/preferences.ts'
import { useApi } from '../hooks/useApi.ts'
import type { RecommendRequest } from '../types/api.ts'
import { toUserMessage } from '../utils/errorMessage.ts'
import { summarizeAnswers } from '../utils/preferenceRules.ts'

// L3 로딩 보완 문구 (작업지시서 5장, 그대로 쓰기)
const LOADING_GUIDE = '말씀해 주신 취향에 맞는 책을 살펴보고 있어요. 추천할 책을 찾으면 바로 보여드릴게요.'
const LOADING_SLOW = '조금 더 시간이 걸리고 있어요. 결과가 준비되면 바로 보여드릴게요.'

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

      {/* 제목 + 검색 문장 다시 보여 주기 + 오른쪽 "다른 문장으로 검색" (← 다시 검색과 같은 동작) */}
      <div className="results-intro">
        <div>
          <p className="section-eyebrow">FOR YOU · 책 추천</p>
          <h1>이런 책은 어떠세요?</h1>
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
        </div>
        {hasPreferences ? (
          <button type="button" className="secondary" onClick={onReselectPreferences}>
            취향 다시 고르기
          </button>
        ) : (
          <button type="button" className="secondary" onClick={onBack}>
            <span aria-hidden="true">⌕ </span>다른 문장으로 검색
          </button>
        )}
      </div>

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
            />
          ))}
        </ol>
      )}
    </section>
  )
}
