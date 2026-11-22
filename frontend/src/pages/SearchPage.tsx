// 화면 1: 검색 (읽고 싶은 책 설명 + 장르)
import { useState, type FormEvent } from 'react'
import { GENRE_OPTIONS } from '../constants/genres.ts'
import type { RecommendRequest } from '../types/api.ts'

interface Props {
  /** 결과 화면에서 "다시 검색"으로 돌아왔을 때 이전 입력을 채워 두기 위한 값 */
  initial: RecommendRequest | null
  onSearch: (request: RecommendRequest) => void
}

export function SearchPage({ initial, onSearch }: Props) {
  // 입력칸의 현재 값 (useState: 화면이 기억하는 값. 바뀌면 화면이 다시 그려짐)
  const [query, setQuery] = useState(initial?.query ?? '')
  const [genre, setGenre] = useState(initial?.genre ?? '')

  const trimmed = query.trim()

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault() // 기본 동작(페이지 새로고침) 막기
    if (!trimmed) return // 백엔드도 빈 문장은 422로 거절하므로 미리 막음
    onSearch({
      query: trimmed,
      genre: genre || null, // '' (전체) 이면 장르를 보내지 않음
      top_k: 5,
    })
  }

  return (
    <section>
      <h1>읽어볼래</h1>
      <p className="lead">
        읽고 싶은 책을 문장으로 적어 주세요. 우리 동네 도서관에 있는 <strong>숨은 책</strong> 5권을
        찾아드려요.
      </p>

      <form className="search-form" onSubmit={handleSubmit}>
        <label htmlFor="query">어떤 책을 읽고 싶나요?</label>
        <textarea
          id="query"
          rows={3}
          maxLength={500}
          placeholder="예: 바다가 나오는 따뜻한 모험 이야기"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />

        <label htmlFor="genre">장르</label>
        <select id="genre" value={genre} onChange={(e) => setGenre(e.target.value)}>
          {GENRE_OPTIONS.map((g) => (
            <option key={g.value} value={g.value}>
              {g.label}
            </option>
          ))}
        </select>

        <button type="submit" className="primary" disabled={!trimmed}>
          추천 받기
        </button>
      </form>
    </section>
  )
}
