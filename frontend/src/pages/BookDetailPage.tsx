// 화면 3: 책 상세 (책 소개 + 소장 도서관 홈페이지 링크)
// 상태: 로딩 → 성공(책 정보) 또는 실패(오류 안내: 404 책 없음 / 연결 실패 / 서버 오류)
// 디자인 v2: 경로 → [왼쪽 표지 자리 | 오른쪽 제목 · 저자 정보 · 추천 이유 상자] → 아래 두 칸 [책 소개 | 소장 도서관]
//
// 바뀌면 안 되는 동작 (작업지시서 2장)
//   - 제목, 저자 · 출판사 · ISBN, 소개, 소장 도서관 목록
//   - 홈페이지는 https만 링크(새 탭 + noopener noreferrer), 아니면 이름 + "(홈페이지 링크 없음)" → HomepageLink
//   - 소장 도서관이 없으면 "이 책을 가진 도서관이 없어요."
//   - "← 결과로 돌아가기"
//
// 로그인 L1
//   - 제목·정보 줄 아래에 ♡ 내 책장 버튼
//   - 내 책장에서 들어왔으면(from='bookshelf') "← 내 책장으로 돌아가기", 경로는 처음 / 내 책장 / 도서 상세.
//     추천 이유는 결과 화면에서만 넘어오므로 내 책장에서 들어오면 상자가 없다 (기존 동작)
//
// L11.2 추천 반응: ♡ 바로 옆에 별로예요 · 보통이에요 · 좋아요 (components/ReactionButtons.tsx)
//   - ♡ 와 반응 버튼을 한 줄(.detail-actions)로 묶는다. 좁은 화면에서 자리가 모자라면 다음 줄로 내려감
//   - 결과에서 연 상세만 순위(rank 1~5)를 함께 보낸다 (내 서재에서 열면 null)
//
// L11.3 최근 본 책: 책 정보를 "받았을 때"(성공) onViewed 로 알린다 → 앱이 최근 본 목록에 넣음
//   - 없는 책(404) · 연결 실패는 알리지 않음 → 기록되지 않음 (다시 시도해서 성공하면 그때 알림)
//   - 결과 · 내 서재 어디서 열었든 같다 (제목 · 표지는 상세 응답의 값)
//   - 3단계: 최근 본 책 팝업에서 열면(from='recent') "← 이전 화면으로 돌아가기", 경로는 처음 / 이전 화면 / 도서 상세
//     추천 이유 · 반응 순위는 없음 (내 서재에서 연 상세와 같음)
import { useCallback, useEffect, useRef, type ReactNode } from 'react'
import { getBook, getLibraries } from '../api/index.ts'
import { BookCover } from '../components/BookCover.tsx'
import { HomepageLink } from '../components/HomepageLink.tsx'
import { ReactionButtons } from '../components/ReactionButtons.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { SaveButton } from '../components/SaveButton.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { useApi } from '../hooks/useApi.ts'
import type { BookDetail } from '../types/api.ts'
import { toUserMessage } from '../utils/errorMessage.ts'

interface Props {
  isbn13: string
  /** 결과 카드에서 넘겨받은 추천 이유 (상세 API에는 없음). 비었거나 공백뿐이면 상자를 보여 주지 않는다 */
  reason?: string
  /** 들어온 곳으로 (결과 화면 또는 내 책장) */
  onBack: () => void
  /** 검색 화면으로 (경로의 "처음") */
  onGoSearch: () => void
  /** 어디서 들어왔는지 (없으면 결과 화면). L11.3: 'recent' = 최근 본 책 팝업 (돌아갈 곳 = 팝업을 연 화면) */
  from?: 'results' | 'bookshelf' | 'recent'
  /** 내 책장에 담겨 있는지 · 담기/빼기 요청 중인지 · 눌렀을 때 */
  saved: boolean
  saving: boolean
  onToggleSave: (isbn13: string) => void
  /** L11.2: 결과 화면에서 몇 번째로 보였는지 (1~5). 내 서재에서 열었으면 null */
  rank?: number | null
  /** L11.2: 로그인했는지 (반응 버튼: 로그인했으면 내 반응을 불러옴, 아니면 누를 때 로그인 안내) */
  loggedIn: boolean
  /** L11.2: 로그인 전에 반응 버튼을 누름 → 로그인 안내 상자 */
  onReactionLoginRequired: () => void
  /** L11.2: 서버가 401 → 로그인 전 상태로 */
  onSessionExpired: () => void
  /** L11.2: 반응 저장 · 취소 실패 알림 (null = 지우기) */
  onReactionNotice: (text: string | null) => void
  /** L11.3: 책 정보를 받았을 때 (최근 본 책에 기록) */
  onViewed?: (book: BookDetail) => void
}

interface DetailData {
  book: BookDetail
  /** 도서관 코드 → 이름 */
  libNames: Record<string, string>
}

async function loadDetail(isbn13: string): Promise<DetailData> {
  // 책 정보와 도서관 목록을 동시에 요청 (Promise.all: 둘 다 끝날 때까지 기다림)
  const [book, libraries] = await Promise.all([
    getBook(isbn13),
    // 도서관 목록은 이름 표시용일 뿐이라, 실패해도 상세 화면은 보여준다 (이름 대신 코드 표시)
    getLibraries().catch(() => []),
  ])
  return { book, libNames: Object.fromEntries(libraries.map((lib) => [lib.lib_code, lib.name])) }
}

export function BookDetailPage({
  isbn13,
  reason,
  onBack,
  onGoSearch,
  from = 'results',
  saved,
  saving,
  onToggleSave,
  rank = null,
  loggedIn,
  onReactionLoginRequired,
  onSessionExpired,
  onReactionNotice,
  onViewed,
}: Props) {
  // isbn13 이 바뀔 때만 새 요청 함수를 만든다 (useCallback)
  const load = useCallback(() => loadDetail(isbn13), [isbn13])
  const { state, retry } = useApi(load)

  // L11.3: 가장 최근 onViewed 를 들고 있는 손잡이 (함수가 바뀔 때마다 다시 기록하지 않게)
  const onViewedRef = useRef(onViewed)
  useEffect(() => {
    onViewedRef.current = onViewed
  })
  // L11.3: 책 정보가 도착한 순간 한 번 → 최근 본 책에 기록 (실패 · 로딩 중에는 기록 안 함)
  const viewedBook = state.status === 'success' ? state.data.book : null
  useEffect(() => {
    if (viewedBook) onViewedRef.current?.(viewedBook)
  }, [viewedBook])
  // 들어온 곳에 맞춘 글자 (결과 화면에서 왔을 때의 글자는 기존 그대로)
  // D1: 화면 글자 "내 책장" → "내 서재" (김경 결정 12/02)
  // L11.3: 최근 본 책에서 왔으면 "이전 화면" (팝업은 어느 화면에서나 열 수 있어서 화면 이름 대신)
  const backPlace = from === 'bookshelf' ? '내 서재' : from === 'recent' ? '이전 화면' : '추천 결과'
  const backLabel = from === 'bookshelf' ? '내 서재로 돌아가기' : from === 'recent' ? '이전 화면으로 돌아가기' : '결과로 돌아가기'

  return (
    <section>
      {/* 위쪽 줄: 돌아가기 + 지금 위치(경로) */}
      <div className="page-top">
        <button type="button" className="link-button" onClick={onBack}>
          ← {backLabel}
        </button>
        <nav className="breadcrumb" aria-label="현재 위치">
          <ol>
            <li>
              <button type="button" className="breadcrumb-link" onClick={onGoSearch}>
                처음
              </button>
            </li>
            <li>
              <button type="button" className="breadcrumb-link" onClick={onBack}>
                {backPlace}
              </button>
            </li>
            <li aria-current="page">도서 상세</li>
          </ol>
        </nav>
      </div>

      {state.status === 'loading' && <LoadingState message="책 정보를 불러오고 있어요…" detailSkeleton />}

      {state.status === 'error' && (
        <ErrorState
          message={toUserMessage(state.error, 'book')}
          onRetry={retry}
          backLabel={backLabel}
          onBack={onBack}
        />
      )}

      {state.status === 'success' && (
        <BookInfo
          {...state.data}
          reason={reason}
          actions={
            // L11.2: ♡ 와 반응 버튼을 한 줄로 (시안 v12 .detail-actions). ♡ 는 기존 그대로
            <div className="detail-actions">
              <SaveButton saved={saved} busy={saving} onClick={() => onToggleSave(isbn13)} className="detail-save" />
              <ReactionButtons
                key={loggedIn ? 'member' : 'guest'} // 로그인 · 로그아웃하면 새로 만들어 내 반응을 다시 불러옴
                isbn13={isbn13}
                rank={from === 'results' ? rank : null}
                loggedIn={loggedIn}
                onLoginRequired={onReactionLoginRequired}
                onSessionExpired={onSessionExpired}
                onNotice={onReactionNotice}
              />
            </div>
          }
        />
      )}
    </section>
  )
}

function BookInfo({ book, libNames, reason, actions }: DetailData & { reason?: string; actions: ReactNode }) {
  // 추천 이유가 없거나 공백뿐이면 "이 책을 추천한 이유" 상자를 숨긴다 (앞뒤 공백을 지운 뒤 판단)
  const shownReason = reason?.trim()

  return (
    <article>
      <div className="detail-grid">
        {/* 표지: L9.1 서버가 준 표지 주소가 있으면 이미지, 없거나 실패하면 지금의 회색 상자 */}
        <BookCover url={book.cover_url} title={book.title} className="detail-cover" as="div">
          <span className="detail-cover-icon">▤</span>
          <span>표지 이미지 없음</span>
        </BookCover>

        <div className="detail-main">
          <p className="section-eyebrow">BOOK DETAIL · 도서 정보</p>
          <h1 className="detail-title">{book.title}</h1>
          <p className="detail-meta">
            {book.authors} · {book.publisher} · ISBN {book.isbn13}
          </p>

          {/* 추천 이유 강조 상자: 결과 화면에서 온 reason 이 공백을 지워도 남아 있을 때만 (글자 그대로 표시)
              D1 (시안 v12): 파란 왼쪽 줄 상자. ♡ 버튼은 시안처럼 이유 상자 "아래"로 옮김 */}
          {shownReason && (
            <div className="detail-reason">
              <strong>이 책을 추천한 이유</strong>
              <p>{shownReason}</p>
            </div>
          )}

          {/* 로그인 L1: ♡ 내 서재 (D1: 이유 상자 아래, 상세에서는 글자도 보이는 버튼)
              L11.2: 같은 줄에 반응 버튼 3개 */}
          {actions}
        </div>
      </div>

      {/* 아래 두 칸: 책 소개 | 소장 도서관 */}
      <div className="detail-split">
        <section className="detail-box" aria-labelledby="detail-description-title">
          <h2 id="detail-description-title">책 소개</h2>
          {book.description ? (
            <p>{book.description}</p>
          ) : (
            <p className="muted">등록된 책 소개가 없어요.</p>
          )}
        </section>

        <section className="detail-box" aria-labelledby="detail-holdings-title">
          <h2 id="detail-holdings-title">소장 도서관</h2>
          {book.holdings.length === 0 ? (
            <p className="muted">이 책을 가진 도서관이 없어요.</p>
          ) : (
            <ul className="holding-list">
              {book.holdings.map((h) => (
                <li key={h.lib_code}>
                  <HomepageLink url={h.homepage} label={libNames[h.lib_code] ?? h.lib_code} />
                </li>
              ))}
            </ul>
          )}
          <p className="detail-note">소장 정보는 대출 가능 여부를 뜻하지 않아요. 도서관 홈페이지에서 확인해 주세요.</p>
        </section>
      </div>
    </article>
  )
}
