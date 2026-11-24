// 화면: 내 책장 (로그인 L1, 와이어프레임 09)
// - 로그인 전: "내 책장을 보려면 로그인이 필요해요" + 로그인 · 회원가입 (성공하면 이 화면으로 돌아옴)
// - 로그인 후: 불러오는 중 / 빈 책장("추천 받으러 가기") / 목록(제목 · 저자 · 출판사, 최근에 담은 순)
// - 불러오는 중에 로그인이 끝나 있었으면(401) 로그인 안 한 것으로 바꾼다 (App 이 화면을 다시 그림)
// ※ 9단계: 목록 보기까지. "상세 보기" · "빼기"는 10단계에서 붙인다.
import { useCallback, useEffect } from 'react'
import { ApiError, getBookshelf } from '../api/index.ts'
import { LoginRequired } from '../components/LoginRequired.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { useApi } from '../hooks/useApi.ts'
import type { BookshelfBook, User } from '../types/api.ts'
import { toUserMessage } from '../utils/errorMessage.ts'

interface Props {
  user: User | null
  onLogin: () => void
  onSignup: () => void
  onGoSearch: () => void
  /** 받아 온 책장 목록을 App 에 알려 준다 (머리말의 권수를 맞추려고) */
  onLoaded: (books: BookshelfBook[]) => void
  /** 서버가 "로그인이 필요해요"(401)라고 함 = 로그인이 끝남 */
  onSessionExpired: () => void
}

export function BookshelfPage({ user, onLogin, onSignup, onGoSearch, onLoaded, onSessionExpired }: Props) {
  return (
    <section>
      <div className="shelf-top">
        <div>
          <p className="section-eyebrow">MY BOOKS · 내 책장</p>
          <h1>내 책장</h1>
          <p className="muted">마음에 들어서 담아 둔 책을 다시 볼 수 있어요.</p>
        </div>
      </div>

      {user ? (
        <ShelfList onGoSearch={onGoSearch} onLoaded={onLoaded} onSessionExpired={onSessionExpired} />
      ) : (
        <LoginRequired
          title="내 책장을 보려면 로그인이 필요해요"
          description="로그인하면 마음에 드는 책을 담아 두고 언제든 다시 볼 수 있어요."
          onLogin={onLogin}
          onSignup={onSignup}
        />
      )}
    </section>
  )
}

/** 로그인했을 때만 그리는 부분 (훅은 조건문 안에서 부를 수 없어서 부품을 나눔) */
function ShelfList({
  onGoSearch,
  onLoaded,
  onSessionExpired,
}: Pick<Props, 'onGoSearch' | 'onLoaded' | 'onSessionExpired'>) {
  const load = useCallback(() => getBookshelf(), [])
  const { state, retry } = useApi(load)

  // 결과를 App 에 알려 주기 (성공 → 권수 맞추기, 401 → 로그아웃 상태로)
  useEffect(() => {
    if (state.status === 'success') onLoaded(state.data.books)
    if (state.status === 'error' && state.error instanceof ApiError && state.error.kind === 'unauthorized') {
      onSessionExpired()
    }
  }, [state, onLoaded, onSessionExpired])

  if (state.status === 'loading') {
    return <LoadingState message="내 책장을 불러오고 있어요…" skeletonCount={3} />
  }

  if (state.status === 'error') {
    return (
      <ErrorState
        message={toUserMessage(state.error, 'bookshelf')}
        onRetry={retry}
        backLabel="검색 화면으로"
        onBack={onGoSearch}
      />
    )
  }

  const books = state.data.books
  if (books.length === 0) {
    return (
      <div className="status status-empty" role="status">
        <div className="state-icon" aria-hidden="true">
          ♡
        </div>
        <h2 className="status-title">아직 담은 책이 없어요</h2>
        <p className="status-desc">추천 결과나 책 상세에서 ♡ 버튼을 누르면 여기에 모여요.</p>
        <div className="status-actions">
          <button type="button" className="primary" onClick={onGoSearch}>
            추천 받으러 가기
          </button>
        </div>
      </div>
    )
  }

  return (
    <>
      <p className="shelf-count">
        담은 책 <strong>{books.length}</strong>권
      </p>
      <ul className="shelf-list">
        {books.map((book) => (
          <li key={book.isbn13} className="shelf-row">
            <span className="shelf-title">{book.title}</span>
            <span className="shelf-meta">{[book.authors, book.publisher].filter(Boolean).join(' · ')}</span>
          </li>
        ))}
      </ul>
    </>
  )
}
