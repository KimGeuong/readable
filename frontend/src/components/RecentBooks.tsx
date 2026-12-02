// 최근 본 책 (L11.3 3단계): 화면 오른쪽 아래 둥근 버튼 + 목록 팝업
//
//   버튼: 권수 배지 (0권이면 배지 없음, 버튼은 보임 — 김경 확인 12/03). 저장소를 못 쓰는 브라우저면 부모가 아예 그리지 않음
//   팝업: 표지 · 제목 (최근순). 항목을 누르면 팝업을 닫고 그 책 상세로
//         0권이면 "최근 본 책이 없어요". 표지가 없거나 못 불러오면 기본 표지(BookCover)
//         "전체 삭제" → 같은 자리에서 한 번 더 묻기 ("모두 지우기" · "취소"). window.confirm 은 쓰지 않음
//
// 접근성: 취향 모달(PreferenceModal)과 같은 HTML 기본 <dialog> + showModal()
//   - Esc · 바깥(어두운 배경) 클릭 · × 로 닫힘. 닫히면 둥근 버튼으로 포커스를 돌려준다
//   - 버튼 이름은 "최근 본 책 3권" / "최근 본 책 없음" (화면 낭독기가 권수까지 읽음)
//   - 열려 있는 동안 뒤 화면 스크롤을 막는다 (body.modal-open, 취향 모달과 같음)
//
// 글자는 React 글자 그대로만 넣는다 (저장 값을 HTML 로 해석하지 않음)
import { useEffect, useRef, useState, type MouseEvent, type PointerEvent } from 'react'
import type { RecentBook } from '../utils/recentBooks.ts'
import { BookCover } from './BookCover.tsx'

interface Props {
  /** 최근 본 책 (최근순) */
  books: RecentBook[]
  /** 팝업을 열기 직전: 저장소에서 다시 읽기 (다른 탭에서 바뀌었을 수 있음) */
  onRefresh: () => void
  /** 항목을 누름 → 그 책 상세로 */
  onOpenBook: (isbn13: string) => void
  /** "모두 지우기"까지 누름 */
  onClearAll: () => void
}

export function RecentBooks({ books, onRefresh, onOpenBook, onClearAll }: Props) {
  const [open, setOpen] = useState(false)
  const fabRef = useRef<HTMLButtonElement>(null)
  const count = books.length

  return (
    <>
      <button
        ref={fabRef}
        type="button"
        className="recent-fab"
        aria-label={count > 0 ? `최근 본 책 ${count}권` : '최근 본 책 없음'}
        aria-haspopup="dialog"
        aria-expanded={open}
        title="최근 본 책"
        onClick={() => {
          onRefresh()
          setOpen(true)
        }}
      >
        {/* 책 두 권이 겹친 그림 (꾸밈이라 낭독기는 건너뜀. 이름은 aria-label) */}
        <svg className="recent-fab-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <path d="M5 4h9a2 2 0 0 1 2 2v13H7a2 2 0 0 1-2-2V4z" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
          <path d="M16 7h1a2 2 0 0 1 2 2v11H9" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
          <path d="M8 8h5M8 11h5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
        {count > 0 && (
          <span className="recent-badge" aria-hidden="true">
            {count}
          </span>
        )}
      </button>

      {open && (
        <RecentDialog
          books={books}
          onClose={() => setOpen(false)}
          onOpenBook={onOpenBook}
          onClearAll={onClearAll}
          returnFocus={() => fabRef.current}
        />
      )}
    </>
  )
}

function RecentDialog({
  books,
  onClose,
  onOpenBook,
  onClearAll,
  returnFocus,
}: Omit<Props, 'onRefresh'> & { onClose: () => void; returnFocus: () => HTMLElement | null }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const firstItemRef = useRef<HTMLButtonElement>(null)
  const clearRef = useRef<HTMLButtonElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  // 가장 최근 returnFocus 를 들고 있는 손잡이 (닫힐 때 부름)
  const returnFocusRef = useRef(returnFocus)
  useEffect(() => {
    returnFocusRef.current = returnFocus
  })
  // "전체 삭제"를 한 번 누른 상태 (한 번 더 묻는 중)
  const [confirming, setConfirming] = useState(false)
  // 바깥(어두운 배경)에서 누르기 시작했는지 (안에서 끌다가 밖에서 떼면 닫지 않으려고, 취향 모달과 같음)
  const backdropDownRef = useRef(false)

  // 열기: 모달로 띄우고, 뒤 화면 스크롤을 막고, 첫 항목(없으면 ×)에 포커스
  //   닫힐 때(컴포넌트가 사라질 때): 스크롤을 풀고 둥근 버튼으로 포커스를 돌려준다
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (!dialog.open) dialog.showModal()
    document.body.classList.add('modal-open')
    ;(firstItemRef.current ?? closeRef.current)?.focus()
    return () => {
      document.body.classList.remove('modal-open')
      returnFocusRef.current()?.focus()
    }
  }, [])

  const close = () => dialogRef.current?.close()

  function isBackdrop(e: MouseEvent<HTMLDialogElement> | PointerEvent<HTMLDialogElement>) {
    if (e.target !== e.currentTarget) return false
    const r = e.currentTarget.getBoundingClientRect()
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
  }

  function askClear() {
    setConfirming(true)
    // 다음 그림에서 "취소" 버튼이 생기면 그리로 포커스 (실수로 Enter 를 두 번 눌러도 지워지지 않게)
    requestAnimationFrame(() => cancelRef.current?.focus())
  }

  function cancelClear() {
    setConfirming(false)
    requestAnimationFrame(() => clearRef.current?.focus())
  }

  function clearAll() {
    onClearAll()
    setConfirming(false)
    requestAnimationFrame(() => closeRef.current?.focus()) // 목록이 사라지므로 × 로
  }

  return (
    <dialog
      ref={dialogRef}
      className="recent-modal"
      aria-labelledby="recent-modal-title"
      onClose={onClose}
      onPointerDown={(e) => {
        backdropDownRef.current = isBackdrop(e)
      }}
      onClick={(e) => {
        if (backdropDownRef.current && isBackdrop(e)) close()
        backdropDownRef.current = false
      }}
    >
      <div className="recent-modal-head">
        <div>
          <p className="section-eyebrow">RECENT · 최근 본 책</p>
          <h2 id="recent-modal-title">최근 본 책</h2>
        </div>
        <button ref={closeRef} type="button" className="recent-modal-close" aria-label="최근 본 책 닫기" onClick={close}>
          <span aria-hidden="true">×</span>
        </button>
      </div>

      <div className="recent-modal-body">
        {books.length === 0 ? (
          <p className="recent-empty">최근 본 책이 없어요</p>
        ) : (
          <ul className="recent-list" aria-label="최근 본 책 목록 (최근순)">
            {books.map((book, i) => (
              <li key={book.isbn13}>
                <button
                  ref={i === 0 ? firstItemRef : undefined}
                  type="button"
                  className="recent-item"
                  aria-label={`${book.title} 상세 보기`}
                  onClick={() => {
                    close()
                    onOpenBook(book.isbn13)
                  }}
                >
                  <BookCover url={book.cover_url} title={book.title} className="recent-cover">
                    <span>▤</span>
                  </BookCover>
                  <span className="recent-title">{book.title}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="recent-note">최근 본 책은 이 브라우저에만 저장돼요. 로그아웃하면 지워져요.</p>
      </div>

      {books.length > 0 && (
        <div className="recent-modal-footer">
          {confirming ? (
            <>
              <p className="recent-confirm" role="status">
                최근 본 책을 모두 지울까요?
              </p>
              <div className="recent-confirm-buttons">
                <button ref={cancelRef} type="button" className="secondary" onClick={cancelClear}>
                  취소
                </button>
                <button type="button" className="primary recent-clear-confirm" onClick={clearAll}>
                  모두 지우기
                </button>
              </div>
            </>
          ) : (
            <button ref={clearRef} type="button" className="secondary recent-clear" onClick={askClear}>
              전체 삭제
            </button>
          )}
        </div>
      )}
    </dialog>
  )
}
