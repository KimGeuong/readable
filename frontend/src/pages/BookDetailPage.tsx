// 화면 3: 책 상세 (책 소개 + 소장 도서관 홈페이지 링크)
// 상태: 로딩 → 성공(책 정보) 또는 실패(오류 안내: 404 책 없음 / 연결 실패 / 서버 오류)
import { useCallback } from 'react'
import { getBook, getLibraries } from '../api/index.ts'
import { HomepageLink } from '../components/HomepageLink.tsx'
import { ErrorState } from '../components/status/ErrorState.tsx'
import { LoadingState } from '../components/status/LoadingState.tsx'
import { useApi } from '../hooks/useApi.ts'
import type { BookDetail } from '../types/api.ts'
import { toUserMessage } from '../utils/errorMessage.ts'

interface Props {
  isbn13: string
  onBack: () => void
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

export function BookDetailPage({ isbn13, onBack }: Props) {
  // isbn13 이 바뀔 때만 새 요청 함수를 만든다 (useCallback)
  const load = useCallback(() => loadDetail(isbn13), [isbn13])
  const { state, retry } = useApi(load)

  return (
    <section>
      <button type="button" className="link-button" onClick={onBack}>
        ← 결과로 돌아가기
      </button>

      {state.status === 'loading' && <LoadingState message="책 정보를 불러오고 있어요…" />}

      {state.status === 'error' && (
        <ErrorState
          message={toUserMessage(state.error, 'book')}
          onRetry={retry}
          backLabel="결과로 돌아가기"
          onBack={onBack}
        />
      )}

      {state.status === 'success' && <BookInfo {...state.data} />}
    </section>
  )
}

function BookInfo({ book, libNames }: DetailData) {
  return (
    <article>
      <h1>{book.title}</h1>
      <p className="muted">
        {book.authors} · {book.publisher} · ISBN {book.isbn13}
      </p>
      <p>{book.description}</p>

      <h2>소장 도서관</h2>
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
    </article>
  )
}
