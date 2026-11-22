// 화면 3: 책 상세 (책 소개 + 소장 도서관 홈페이지 링크)
import { useEffect, useState } from 'react'
import { getBook, getLibraries, NotFoundError } from '../api/index.ts'
import { HomepageLink } from '../components/HomepageLink.tsx'
import type { BookDetail } from '../types/api.ts'

interface Props {
  isbn13: string
  onBack: () => void
}

export function BookDetailPage({ isbn13, onBack }: Props) {
  const [book, setBook] = useState<BookDetail | null>(null)
  // 도서관 코드 → 이름 (책 상세 응답에는 lib_code와 홈페이지만 있어서, 이름은 도서관 목록에서 찾음)
  const [libNames, setLibNames] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let ignore = false
    // 책 정보와 도서관 목록을 동시에 요청 (Promise.all: 둘 다 끝날 때까지 기다림)
    Promise.all([getBook(isbn13), getLibraries()])
      .then(([bookRes, libraries]) => {
        if (ignore) return
        setBook(bookRes)
        setLibNames(Object.fromEntries(libraries.map((lib) => [lib.lib_code, lib.name])))
      })
      .catch((err: unknown) => {
        if (ignore) return
        setError(err instanceof NotFoundError ? '책 정보를 찾을 수 없어요.' : '책 정보를 불러오지 못했어요.')
      })
    return () => {
      ignore = true
    }
  }, [isbn13])

  return (
    <section>
      <button type="button" className="link-button" onClick={onBack}>
        ← 결과로 돌아가기
      </button>

      {/* R3에서 로딩 / 실패 화면을 제대로 만들 예정 */}
      {error && <p>{error}</p>}
      {!error && book === null && <p className="muted">불러오는 중…</p>}

      {book && (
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
      )}
    </section>
  )
}
