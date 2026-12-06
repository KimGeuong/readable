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
//   L11.1 (같은 취향으로 다른 책 보기, 결정기록 L11.1 ④⑥): 카드 아래 "같은 취향으로 다른 책 보기 (남은 n번)"
//     - 누르면 새 책들로 바꾸고 맨 위로 + "n번째 추천" (순위 번호는 매번 1부터, 대출 줄은 새 책으로 다시 조회)
//     - 더 볼 책이 없으면(남은 0) 2번째부터는 "이번 취향으로 찾을 수 있는 책을 모두 보여 드렸어요" + "다른 취향으로 검색"
//     - 기억이 없으면(404) 오류 화면이 아니라 "처음부터 다시 검색해 주세요" (카드는 그대로)
//     - 상세에 갔다 오면 2번째부터는 그 회차를 그대로 (initialRound, App 이 들고 다님). 1번째는 지금처럼 다시 요청
//     - search_id 는 화면 메모리(state)에만 (저장소 · 주소에 넣지 않음)
//   L12 (브라우저 뒤로가기): 보이는 회차를 onRoundShown 으로 App 에 알림 → 뒤로/앞으로로 돌아오면 initialRound 로 그대로 (추천 요청 0번)
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, getAvailability, recommend, recommendMore } from '../api/index.ts'
import { BookCard } from '../components/BookCard.tsx'
import { EmptyState } from '../components/status/EmptyState.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { AI_RECOMMEND_NOTE } from '../constants/notices.ts'
import { countSelected, selectedLabels } from '../constants/preferences.ts'
import { useApi } from '../hooks/useApi.ts'
import type { AvailabilityItem, RecommendRequest, RecommendResponse, RecommendedBook } from '../types/api.ts'
import { toUserMessage } from '../utils/errorMessage.ts'
import { summarizeAnswers } from '../utils/preferenceRules.ts'

// L3 로딩 보완 문구 (작업지시서 5장, 그대로 쓰기)
const LOADING_GUIDE = '말씀해 주신 취향에 맞는 책을 살펴보고 있어요. 추천할 책을 찾으면 바로 보여드릴게요.'
const LOADING_SLOW = '조금 더 시간이 걸리고 있어요. 결과가 준비되면 바로 보여드릴게요.'

/** L10: 대출 조회 한 번에 보낼 수 있는 최대 권수 (서버 규칙과 같음) */
const AVAILABILITY_BATCH = 5

// L11.1 화면 문구 (결정기록 L11.1 ④)
const MORE_DONE = '이번 취향으로 찾을 수 있는 책을 모두 보여 드렸어요.'
const MORE_EXPIRED = '처음부터 다시 검색해 주세요.'
const MORE_EXPIRED_TIP = '추천 기록이 사라졌어요. 같은 조건으로 다시 검색하면 처음부터 볼 수 있어요.'

/** L11.1: 지금 보이는 회차 (상세에 갔다 와도 그대로 보이게 App 이 들고 다님) */
export interface ResultsRound {
  books: RecommendedBook[]
  /** 다음 요청에 보낼 값 (더 볼 책이 없으면 null) */
  searchId: string | null
  /** 남은 횟수 (0 이면 버튼 숨김) */
  roundsLeft: number
  /** 1 = 첫 추천, 2 = 첫 번째 "다른 책 보기" … */
  round: number
}

/** 응답 → 회차 (옛 서버 응답엔 두 칸이 없을 수 있음 → 다시 보기 없음) */
function toRound(data: RecommendResponse, round: number): ResultsRound {
  return { books: data.books, searchId: data.search_id ?? null, roundsLeft: data.rounds_left ?? 0, round }
}

/** "다른 책 보기" 요청 상태: 대기 · 불러오는 중 · 기억 없음 · 그 밖의 실패 */
type MoreState = { status: 'idle' } | { status: 'loading' } | { status: 'expired' } | { status: 'error'; error: unknown }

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
  /** 카드 선택: 책 번호 + 그 책의 추천 이유 + (L11.1) 2번째 회차부터는 지금 회차 (돌아오면 그대로 보이게)
   *  + (L11.2) 이번 회차에서 몇 번째 카드였는지 (1~5, 상세의 반응 버튼이 함께 저장) */
  onSelect: (isbn13: string, reason: string, round: ResultsRound | null, rank: number) => void
  /** L11.1: 상세에서 돌아왔을 때 보여 줄 회차 (있으면 다시 요청하지 않음)
   *  L12: 브라우저 뒤로/앞으로로 돌아왔을 때도 이 값으로 그대로 보여 줌 (1번째 회차 포함) */
  initialRound?: ResultsRound | null
  /** L12: 지금 보이는 회차가 정해질 때마다 알림 → App 이 그 기록 칸의 메모리에 저장 (뒤로가기로 돌아오면 다시 요청 안 함) */
  onRoundShown?: (round: ResultsRound) => void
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
  initialRound = null,
  onRoundShown,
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
  // L11.1: "다른 책 보기"로 바뀐 회차 (상세에서 돌아왔으면 그 회차로 시작). null 이면 첫 추천 응답을 그대로 보여 줌
  const [moreRound, setMoreRound] = useState<ResultsRound | null>(initialRound)
  const [more, setMore] = useState<MoreState>({ status: 'idle' })
  const roundLabelRef = useRef<HTMLParagraphElement>(null)
  // "다른 책 보기"로 새 회차를 받았을 때만 true → 새 목록이 그려진 "뒤에"(useEffect) 맨 위로 + 포커스
  const focusNewRound = useRef(false)
  useEffect(() => {
    if (!focusNewRound.current) return
    focusNewRound.current = false
    window.scrollTo({ top: 0 })
    roundLabelRef.current?.focus({ preventScroll: true })
  }, [moreRound])
  // request 가 바뀔 때만 새 요청 함수를 만든다 (useCallback)
  //   L11.1: 상세에서 돌아온 회차가 있으면 추천을 다시 부르지 않는다 (같은 결과를 그대로)
  const load = useCallback(
    () => (initialRound ? Promise.resolve<RecommendResponse>({ books: initialRound.books }) : recommend(request)),
    [request, initialRound],
  )
  const { state, retry } = useApi(load)
  // 지금 보이는 회차: "다른 책 보기" 결과가 있으면 그것, 아니면 첫 추천
  const current: ResultsRound | null = moreRound ?? (state.status === 'success' ? toRound(state.data, 1) : null)
  // L10: 추천 결과가 도착한 뒤에만 대출 상태 조회 (결과가 없거나 실패면 조회하지 않음)
  //   L11.1: 회차가 바뀌면 책 번호 목록(key)이 바뀌어 새 책들로 다시 조회
  const availabilityOf = useAvailability(current ? current.books : null)

  // L12: 지금 보이는 회차를 App 에 알림 (첫 추천이 도착했을 때 · "다른 책 보기"로 바뀌었을 때)
  //   알림 함수는 손잡이(ref)로 들고 있다 → App 이 그릴 때마다 함수가 새로 만들어져도 이 effect 가 다시 돌지 않게
  //   로딩 중 · 실패면 알리지 않음 → 메모리에 없음 → 뒤로가기로 돌아오면 검색 화면 (작업지시서 1-4)
  const onRoundShownRef = useRef(onRoundShown)
  useEffect(() => {
    onRoundShownRef.current = onRoundShown
  })
  useEffect(() => {
    const shown = moreRound ?? (state.status === 'success' ? toRound(state.data, 1) : null)
    if (shown) onRoundShownRef.current?.(shown)
  }, [moreRound, state])

  /** L11.1: 같은 취향으로 다른 책 보기 — 서버가 기억한 후보에서 다음 책들 (AI 를 다시 부르지 않음) */
  async function showMore() {
    if (!current?.searchId || more.status === 'loading') return // 두 번 눌러도 한 번만
    setMore({ status: 'loading' })
    try {
      const data = await recommendMore(current.searchId)
      // 새 책들로 바뀌면 맨 위로 + "n번째 추천"으로 포커스 (키보드 · 낭독기 사용자도 새 목록 처음부터)
      //   위 useEffect 가 그린 뒤에 한다 (그리기 전에 하면 "n번째 추천" 글자가 아직 없을 수 있음)
      focusNewRound.current = true
      setMoreRound(toRound(data, current.round + 1))
      setMore({ status: 'idle' })
    } catch (error) {
      // 기억 없음(404) · 모양 다름(422)은 오류 화면이 아니라 "처음부터 다시 검색" 안내
      if (error instanceof ApiError && (error.kind === 'not_found' || error.kind === 'validation')) {
        setMore({ status: 'expired' })
        return
      }
      if (import.meta.env.DEV) console.error('[다른 책 보기 실패]', error)
      setMore({ status: 'error', error })
    }
  }
  // 다른 취향으로 검색: 취향으로 찾았으면 취향 다시 고르기, 아니면 검색 화면 (다른 버튼과 같은 동작)
  const searchOther = hasPreferences ? onReselectPreferences : onBack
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
          {/* L11.1: 상세에서 돌아온 회차(current)가 있으면 로딩 · 오류 화면 없이 바로 그 회차 */}
          {!current && state.status === 'loading' && (
            <LoadingState
              message="추천 책을 찾고 있어요…"
              skeletonCount={request.top_k ?? 5}
              description={LOADING_GUIDE}
              progressBar
              slowNotice={LOADING_SLOW}
            />
          )}

          {!current && state.status === 'error' && (
            <ErrorState
              message={toUserMessage(state.error, 'recommend')}
              onRetry={retry}
              backLabel="검색 화면으로"
              onBack={onBack}
            />
          )}

          {current?.round === 1 && current.books.length === 0 && (
            <EmptyState
              hasGenre={Boolean(request.genre)}
              onSearchAgain={onBack}
              onSearchAllGenres={onSearchAllGenres}
              onReselectPreferences={hasPreferences ? onReselectPreferences : undefined}
            />
          )}

          {current && current.books.length > 0 && (
            <>
              {/* L11.1: 2번째부터 "n번째 추천" (새 목록으로 바뀌면 여기로 포커스 → 낭독기가 읽음) */}
              {current.round > 1 && (
                <p className="results-round" ref={roundLabelRef} tabIndex={-1}>
                  {current.round}번째 추천
                </p>
              )}
              <ol className="card-list">
                {current.books.map((book, i) => (
                  <BookCard
                    key={book.isbn13}
                    book={book}
                    rank={i + 1}
                    onSelect={(isbn13, reason, rank) => onSelect(isbn13, reason, current.round > 1 ? current : null, rank)}
                    saved={savedIsbns.has(book.isbn13)}
                    saving={savingIsbns.has(book.isbn13)}
                    onToggleSave={onToggleSave}
                    availability={availabilityOf(book.isbn13)}
                  />
                ))}
              </ol>
              {/* L10: 카드 밖에 한 번만 (카드 전체가 버튼이라 링크를 안에 넣을 수 없음)
                  D4 (PM 12/04): 대출 안내 · 마포중앙도서관 링크는 꼬리말로 옮기고, 이 자리는 AI 추천 안내 (PM 원문 그대로) */}
              <p className="ai-note">{AI_RECOMMEND_NOTE}</p>
            </>
          )}

          {/* L11.1: 같은 취향으로 다른 책 보기 — 버튼 / 다 봄 / 기억 없음 (카드 목록 아래, 시안 "더 보기" 자리) */}
          {current && more.status === 'expired' && (
            <div className="results-more" role="status">
              <p className="results-more-title">{MORE_EXPIRED}</p>
              <p className="results-more-tip">{MORE_EXPIRED_TIP}</p>
              <button type="button" className="secondary" onClick={onBack}>
                다시 검색
              </button>
            </div>
          )}
          {current && more.status !== 'expired' && current.searchId && current.roundsLeft > 0 && (
            <div className="results-more">
              <button
                type="button"
                className="secondary results-more-button"
                onClick={showMore}
                disabled={more.status === 'loading'}
                aria-busy={more.status === 'loading'}
              >
                {more.status === 'loading'
                  ? '다른 책을 찾고 있어요…'
                  : `같은 취향으로 다른 책 보기 (남은 ${current.roundsLeft}번)`}
              </button>
              {more.status === 'error' && (
                <p className="results-more-error" role="alert">
                  {toUserMessage(more.error, 'recommend').title} 버튼을 다시 눌러 주세요.
                </p>
              )}
            </div>
          )}
          {current && more.status !== 'expired' && current.round > 1 && !(current.searchId && current.roundsLeft > 0) && (
            <div className="results-more" role="status">
              <p className="results-more-title">{MORE_DONE}</p>
              <button type="button" className="secondary" onClick={searchOther}>
                다른 취향으로 검색
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
