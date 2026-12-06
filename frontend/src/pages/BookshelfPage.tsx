// 화면: 내 서재 (로그인 L1, 와이어프레임 09. D1: 화면 글자 "내 책장" → "내 서재", 김경 결정 12/02)
// - 로그인 전: "내 서재를 보려면 로그인이 필요해요" + 로그인 · 회원가입 (성공하면 이 화면으로 돌아옴)
// - 로그인 후: 불러오는 중 / 빈 책장("추천 받으러 가기") / 목록(제목 · 저자 · 출판사, 최근에 담은 순)
//     빼기는 그 자리에서 한 번 더 묻는다: "내 서재에서 뺄까요? [빼기] [취소]"
// - 서버가 "로그인이 필요해요"(401)라고 하면 로그인이 끝난 것으로 보고 App 에 알린다
//
// L11.5 (PM 12/04 "변경 후" 그림): 카드 한 장 = [표지][제목 · 저자 · 출판사 · 대출 배지] + 오른쪽 위 ×
//   - 표지~배지 전체가 버튼 하나 (이름 "<제목> 상세 보기", 지금과 같은 onOpenDetail 로 이동). [상세 보기] 글자 버튼은 없앰
//     저자 · 배지는 aria-describedby 로 이름 뒤에 덧붙여 읽힘. 표지 그림은 alt="" (이름과 겹치지 않게)
//   - [빼기] 글자 버튼 → × 아이콘 버튼 (이름 "<제목> 내 서재에서 빼기"). 누르면 지금과 같은 확인 줄
//   - 대출 배지: 목록을 먼저 보여 주고, 대출 조회(GET /api/availability)는 5권씩 "차례로" (useShelfAvailability)
//   - 표지: 서재 응답의 cover_url (서버가 허용 호스트 · https 로 정리). 없거나 불러오기 실패면 기본 표지 (BookCover)
import { useCallback, useEffect, useState } from 'react'
import { ApiError, getAvailability, getBookshelf, removeFromBookshelf } from '../api/index.ts'
import { BookCover } from '../components/BookCover.tsx'
import { LoginRequired } from '../components/LoginRequired.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { useApi } from '../hooks/useApi.ts'
import type { AvailabilityItem, BookshelfBook, User } from '../types/api.ts'
import { chunk, LOAN_BATCH_SIZE, safeStatus, shelfLoanText } from '../utils/availability.ts'
import { toUserMessage } from '../utils/errorMessage.ts'

interface Props {
  user: User | null
  onLogin: () => void
  onSignup: () => void
  onGoSearch: () => void
  /** 상세 보기 (상세에서 돌아가기를 누르면 이 화면으로) */
  onOpenDetail: (isbn13: string) => void
  /** 받아 온 책장 목록을 App 에 알려 준다 (머리말의 권수를 맞추려고) */
  onLoaded: (books: BookshelfBook[]) => void
  /** 한 권을 뺐다 (머리말 권수, 결과 화면의 ♡ 상태를 맞추려고) */
  onRemoved: (isbn13: string) => void
  /** 서버가 "로그인이 필요해요"(401)라고 함 = 로그인이 끝남 */
  onSessionExpired: () => void
}

export function BookshelfPage({ user, onLogin, onSignup, ...rest }: Props) {
  return (
    <section>
      <div className="shelf-top">
        <div>
          <p className="section-eyebrow">MY LIBRARY · 내 서재</p>
          <h1>내 서재</h1>
          {/* D1: 시안 "○○님의 내 서재" 느낌을 설명 줄에 (제목 글자는 그대로). 닉네임은 글자 그대로 표시 */}
          <p className="muted">
            {user ? `${user.nickname}님이 마음에 들어서 담아 둔 책을 다시 볼 수 있어요.` : '마음에 들어서 담아 둔 책을 다시 볼 수 있어요.'}
          </p>
        </div>
      </div>

      {user ? (
        <ShelfList {...rest} />
      ) : (
        <LoginRequired
          title="내 서재를 보려면 로그인이 필요해요"
          description="로그인하면 마음에 드는 책을 담아 두고 언제든 다시 볼 수 있어요."
          onLogin={onLogin}
          onSignup={onSignup}
        />
      )}
    </section>
  )
}

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.kind === 'unauthorized'

/** 어떤 서재 목록(key)에 대한 대출 조회 결과인지 + 책 번호 → 상태 (null = 상태 확인 불가) */
interface ShelfLoanState {
  key: string
  items: ReadonlyMap<string, AvailabilityItem | null>
}

/** L11.5: 서재 책들의 대출 상태. 반환값: 책 번호 → undefined(조회 중) / null(상태 확인 불가) / 상태
 *
 * - 서버가 받은 목록(books)의 책 번호로 "한 번만" 조회. 빼기로 화면 목록이 줄어도 다시 부르지 않는다
 * - 5권씩 나눠 "앞 묶음이 끝나면 다음 묶음" (결과 화면처럼 한꺼번에 보내지 않음 → 서버 · 정보나루 부담을 고르게)
 * - 묶음이 올 때마다 그 책들의 배지를 바꾼다. 실패한 묶음만 "상태 확인 불가", 다음 묶음은 계속
 * - 화면을 떠나면 다음 묶음을 보내지 않는다 (이미 보낸 하나는 서버에서 끝나고, 결과는 버림)
 */
function useShelfAvailability(books: BookshelfBook[] | null) {
  const [loan, setLoan] = useState<ShelfLoanState | null>(null)
  const key = books?.map((b) => b.isbn13).join(',') ?? ''

  useEffect(() => {
    if (!key) return
    let stopped = false
    const items = new Map<string, AvailabilityItem | null>()

    async function run() {
      for (const batch of chunk(key.split(','), LOAN_BATCH_SIZE)) {
        if (stopped) return
        let got: AvailabilityItem[] = []
        try {
          got = await getAvailability(batch)
        } catch (error) {
          // 실패해도 목록 · 빼기는 그대로. 원인은 개발 중에만 콘솔에 (화면에는 "상태 확인 불가"만)
          if (import.meta.env.DEV) console.error('[서재 대출 상태 조회 실패]', error)
        }
        if (stopped) return
        const byIsbn = new Map(got.map((item) => [item.isbn13, item]))
        for (const isbn13 of batch) items.set(isbn13, byIsbn.get(isbn13) ?? null)
        setLoan({ key, items: new Map(items) })
      }
    }

    // 바로 부르지 않고 한 박자 뒤에: 개발 모드(StrictMode)는 화면을 붙였다 뗐다 한 번 더 하므로,
    // 그 사이에 첫 묶음이 두 번 나가지 않게 (떼어질 때 clearTimeout 으로 취소)
    const timer = setTimeout(() => void run(), 0)
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [key])

  return (isbn13: string): AvailabilityItem | null | undefined =>
    loan?.key === key && loan.items.has(isbn13) ? loan.items.get(isbn13) : undefined
}

/** 로그인했을 때만 그리는 부분 (훅은 조건문 안에서 부를 수 없어서 부품을 나눔) */
function ShelfList({
  onGoSearch,
  onOpenDetail,
  onLoaded,
  onRemoved,
  onSessionExpired,
}: Omit<Props, 'user' | 'onLogin' | 'onSignup'>) {
  const load = useCallback(() => getBookshelf(), [])
  const { state, retry } = useApi(load)

  const [removed, setRemoved] = useState<ReadonlySet<string>>(new Set()) // 이 화면에서 뺀 책 (목록에서 숨김)
  const [confirming, setConfirming] = useState<string | null>(null) // "뺄까요?"를 묻는 중인 책
  const [removing, setRemoving] = useState<string | null>(null) // 빼는 요청 중인 책
  const [rowError, setRowError] = useState<{ isbn13: string; text: string } | null>(null)
  const [announce, setAnnounce] = useState('') // 화면 낭독기용 안내 ("○○을 뺐어요")
  // L11.5: 대출 상태 (서버가 준 목록 기준 → 뺀 책이 있어도 다시 부르지 않음)
  const availabilityOf = useShelfAvailability(state.status === 'success' ? state.data.books : null)

  // 결과를 App 에 알려 주기 (성공 → 권수 맞추기, 401 → 로그아웃 상태로)
  useEffect(() => {
    if (state.status === 'success') onLoaded(state.data.books)
    if (state.status === 'error' && isUnauthorized(state.error)) onSessionExpired()
  }, [state, onLoaded, onSessionExpired])

  async function remove(book: BookshelfBook) {
    setRemoving(book.isbn13)
    setRowError(null)
    try {
      await removeFromBookshelf(book.isbn13)
      setRemoved((prev) => new Set(prev).add(book.isbn13))
      setConfirming(null)
      setAnnounce(`「${book.title}」을(를) 내 서재에서 뺐어요.`)
      onRemoved(book.isbn13)
    } catch (err) {
      if (isUnauthorized(err)) {
        onSessionExpired()
        return
      }
      setRowError({ isbn13: book.isbn13, text: '빼지 못했어요. 잠시 후 다시 시도해 주세요.' })
    } finally {
      setRemoving(null)
    }
  }

  /** "취소": 묻는 상자를 닫고, 그 줄의 × (빼기) 버튼으로 커서를 돌려놓는다 */
  function cancel(isbn13: string) {
    setConfirming(null)
    requestAnimationFrame(() => document.getElementById(`shelf-remove-${isbn13}`)?.focus())
  }

  if (state.status === 'loading') {
    return <LoadingState message="내 서재를 불러오고 있어요…" skeletonCount={3} />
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

  const books = state.data.books.filter((b) => !removed.has(b.isbn13))

  return (
    <>
      {/* 화면 낭독기에게만 읽어 주는 안내 (뺀 뒤 목록에서 줄이 사라진 것을 알 수 있게) */}
      <p className="visually-hidden" role="status">
        {announce}
      </p>

      {books.length === 0 ? (
        // D1: 시안 .empty-shelf — 점선 상자 (shelf-empty 클래스만 더함, 문구 · 버튼 그대로)
        <div className="status status-empty shelf-empty">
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
      ) : (
        <>
          <p className="shelf-count">
            담은 책 <strong>{books.length}</strong>권
          </p>
          <ul className="shelf-list">
            {books.map((book) => {
              const availability = availabilityOf(book.isbn13)
              return (
              <li key={book.isbn13} className="shelf-row">
                {/* L11.5: 표지 · 제목 · 저자 · 배지 전체가 상세로 가는 버튼 하나 (결과 카드와 같은 방식) */}
                <button
                  type="button"
                  className="shelf-open"
                  aria-label={`${book.title} 상세 보기`}
                  aria-describedby={`shelf-meta-${book.isbn13} shelf-loan-${book.isbn13}`}
                  onClick={() => onOpenDetail(book.isbn13)}
                >
                  {/* 서버가 정리한 표지 주소(cover_url). 없거나 실패하면 기본 표지. 그림은 alt="" (버튼 이름과 겹치지 않게) */}
                  <BookCover url={book.cover_url} title={book.title} className="shelf-cover" decorative>
                    <span>▤</span>
                  </BookCover>
                  <span className="shelf-body">
                    <span className="shelf-title">{book.title}</span>
                    <span className="shelf-meta" id={`shelf-meta-${book.isbn13}`}>
                      {[book.authors, book.publisher].filter(Boolean).join(' · ')}
                    </span>
                    {/* 결과 카드와 같은 알약 배지 (.card-loan): "대출 가능"만 초록, 나머지는 회색 */}
                    <span
                      className="card-loan shelf-loan"
                      id={`shelf-loan-${book.isbn13}`}
                      data-status={availability === undefined ? 'loading' : safeStatus(availability)}
                    >
                      {shelfLoanText(availability)}
                    </span>
                  </span>
                </button>

                {confirming === book.isbn13 ? (
                  // 그 자리에서 한 번 더 묻기 (실수로 누른 것을 되돌릴 수 있게)
                  <div className="shelf-confirm" role="group" aria-label={`「${book.title}」 빼기 확인`}>
                    <span>내 서재에서 뺄까요?</span>
                    <button
                      type="button"
                      className="primary shelf-confirm-yes"
                      onClick={() => remove(book)}
                      disabled={removing === book.isbn13}
                    >
                      {removing === book.isbn13 ? '빼는 중…' : '빼기'}
                    </button>
                    {/* autoFocus: 실수로 빼지 않게 "취소"에 먼저 커서 */}
                    <button type="button" className="secondary" onClick={() => cancel(book.isbn13)} autoFocus>
                      취소
                    </button>
                  </div>
                ) : (
                  // L11.5: 카드 오른쪽 위 × (글자 없는 아이콘이라 이름을 aria-label 로). 누르면 위의 확인 줄
                  <button
                    type="button"
                    id={`shelf-remove-${book.isbn13}`}
                    className="shelf-remove"
                    aria-label={`${book.title} 내 서재에서 빼기`}
                    onClick={() => {
                      setRowError(null)
                      setConfirming(book.isbn13)
                    }}
                  >
                    <span aria-hidden="true">×</span>
                  </button>
                )}

                {rowError?.isbn13 === book.isbn13 && (
                  <p className="field-error" role="alert">
                    {rowError.text}
                  </p>
                )}
              </li>
              )
            })}
          </ul>
        </>
      )}
    </>
  )
}
