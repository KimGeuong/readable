// 화면 1: 검색 (읽고 싶은 책 설명)
// 디자인 v2: 가운데 큰 제목 → 둥근 검색 상자 → 예시 문장 칩 → "이렇게 이용해요" 3단계
//
// 바뀌면 안 되는 동작 (작업지시서 2장)
//   - 문장은 최대 500자, 앞뒤 공백 제거, 비어 있으면 버튼 비활성
//   - 결과에서 돌아오면 입력한 문장이 남아 있음 (initial)
// L3 6단계: 장르 드롭다운 삭제 (11/25 회의: 장르는 취향 설문으로 옮김. 서버는 genre 를 계속 받지만 화면은 보내지 않음)
//   → 검색 상자 아래에 "검색어 대신 취향을 골라서 찾기 →" 버튼 (설문 화면으로)
//   (constants/genres.ts 는 지우지 않고 남김, 결정기록 L3 Q9)
// L6-2 2단계: 검색 상자 안 아래 줄 = 왼쪽 "취향 선택"(취향 모달 열기) · 오른쪽 "책 추천받기"
//   골라서 적용했으면 "취향 수정 (n)". 태그 · 버튼 켜짐 조건 · 설문 버튼 정리는 3단계
import { useRef, useState, type FormEvent } from 'react'
import { EXAMPLE_QUERIES } from '../constants/examples.ts'
import type { RecommendRequest } from '../types/api.ts'

interface Props {
  /** 결과 화면에서 "다시 검색"으로 돌아왔을 때 이전 입력을 채워 두기 위한 값 */
  initial: RecommendRequest | null
  onSearch: (request: RecommendRequest) => void
  /** L3: 취향 설문 화면으로 */
  onGoSurvey: () => void
  /** L6-2: 적용한 취향 개수 (셋 합) */
  preferenceCount: number
  /** L6-2: 취향 모달 열기 (opener = 누른 버튼, 모달이 닫히면 여기로 포커스를 돌려줌) */
  onOpenPreferences: (opener: HTMLElement) => void
}

/** "이렇게 이용해요" 3단계 (로그인·내 책장 문구는 넣지 않음, 03은 소장 ≠ 대출 가능이라 "확인하기") */
const STEPS = [
  { no: '01 · DESCRIBE', title: '문장으로 말하기', desc: '읽고 싶은 분위기나 주제를 편하게 한 문장으로 적어요.' },
  { no: '02 · DISCOVER', title: '숨은 책 살펴보기', desc: '인기 목록 밖에 있는, 도서관이 가진 책을 최대 5권 추천해요.' },
  { no: '03 · CHECK', title: '도서관에서 확인하기', desc: '소장 도서관 홈페이지에서 대출 가능 여부를 확인해요.' },
]

export function SearchPage({ initial, onSearch, onGoSurvey, preferenceCount, onOpenPreferences }: Props) {
  // 입력칸의 현재 값 (useState: 화면이 기억하는 값. 바뀌면 화면이 다시 그려짐)
  const [query, setQuery] = useState(initial?.query ?? '')
  // useRef: 입력칸(textarea) 자체를 가리키는 손잡이. 예시 칩을 누른 뒤 입력칸으로 커서를 옮길 때 사용
  const queryRef = useRef<HTMLTextAreaElement>(null)
  // L3 로딩 보완: 한 번 제출하면 버튼을 막고, 같은 순간의 두 번째 제출도 막는 안전장치 (작업지시서 3-6)
  //   ref 는 그리기를 기다리지 않고 바로 바뀌므로 같은 순간의 두 번째 클릭도 막는다
  //   ⚠️ 지금 흐름에서는 이 코드가 막는 경우가 없다: 첫 제출에서 바로 다른 화면으로 바뀌어 검색 화면이 사라지기 때문
  //      (이 코드를 빼고 ui-check 를 돌려도 통과함, 11/26 확인). 검색 화면이 판단 요청을 기다리며 머무는 구조가 되면 필요해진다
  const submittedRef = useRef(false)
  const [submitting, setSubmitting] = useState(false)

  const trimmed = query.trim()

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault() // 기본 동작(페이지 새로고침) 막기
    if (!trimmed) return // 백엔드도 빈 문장은 422로 거절하므로 미리 막음
    if (submittedRef.current) return
    submittedRef.current = true
    setSubmitting(true)
    onSearch({
      query: trimmed,
      top_k: 5,
    })
  }

  /** 예시 칩: 검색하지 않고 입력칸에 채우기만 한다 (사용자가 고쳐 쓸 수 있게) */
  function fillExample(example: string) {
    setQuery(example)
    queryRef.current?.focus()
  }

  return (
    <section className="home">
      <div className="home-hero">
        <p className="kicker">
          <span aria-hidden="true">✧</span> 읽고 싶은 마음을 한 문장으로
        </p>
        <h1 className="home-title">
          오늘의 기분에 맞는 책,
          <br />
          <span>한 권 발견해 볼래?</span>
        </h1>
        <p className="home-desc">
          책 제목을 몰라도 괜찮아요. 읽고 싶은 이야기의 분위기나 마음을 적어 주세요.
          <br />
          도서관에 있지만 잘 알려지지 않은 <strong>숨은 책</strong>을 최대 5권 찾아 드려요.
        </p>

        <form className="search-form" onSubmit={handleSubmit}>
          {/* 둥근 검색 상자: [아이콘 + 입력칸] / [취향 선택 · 책 추천받기] (L6-2: 버튼 줄을 입력칸 아래로) */}
          <div className="searchbox">
            <div className="searchbox-input">
              <span className="searchbox-icon" aria-hidden="true">
                ⌕
              </span>
              {/* 글자 라벨은 화면에서 숨기지만, 화면 낭독기는 읽어 준다 */}
              <label htmlFor="query" className="visually-hidden">
                어떤 책을 읽고 싶나요?
              </label>
              <textarea
                id="query"
                ref={queryRef}
                rows={2}
                maxLength={500}
                placeholder="예: 지친 마음을 위로해 줄 성장 소설"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <div className="searchbox-tools">
              {/* type="button": 눌러도 검색(제출)하지 않고 모달만 연다. aria-haspopup: 화면 낭독기가 "대화 상자"라고 알려 줌 */}
              <button type="button" className="secondary prefs-open" aria-haspopup="dialog" onClick={(e) => onOpenPreferences(e.currentTarget)}>
                {preferenceCount > 0 ? `취향 수정 (${preferenceCount})` : '취향 선택'}
              </button>
              <button type="submit" className="primary" disabled={!trimmed || submitting}>
                책 추천받기 <span aria-hidden="true">→</span>
              </button>
            </div>
          </div>

        </form>

        {/* L3: 장르 드롭다운 자리에 취향 설문으로 가는 버튼 (type="button" 이라 검색을 시작하지 않음) */}
        <div className="search-options">
          <button type="button" className="secondary survey-entry" onClick={onGoSurvey}>
            검색어 대신 취향을 골라서 찾기 <span aria-hidden="true">→</span>
          </button>
        </div>

        {/* 예시 문장 칩: type="button" 이라 눌러도 검색(제출)되지 않는다 */}
        <div className="example-chips" role="group" aria-labelledby="example-chips-label">
          <span id="example-chips-label" className="example-chips-label">
            이렇게 검색해 보세요
          </span>
          {EXAMPLE_QUERIES.map((example) => (
            <button key={example} type="button" className="chip" onClick={() => fillExample(example)}>
              {example}
            </button>
          ))}
        </div>
      </div>

      <section className="home-steps" aria-labelledby="home-steps-title">
        <h2 id="home-steps-title" className="visually-hidden">
          이렇게 이용해요
        </h2>
        <ol>
          {STEPS.map((step) => (
            <li key={step.no} className="home-step">
              <span className="step-no">{step.no}</span>
              <strong>{step.title}</strong>
              <p>{step.desc}</p>
            </li>
          ))}
        </ol>
      </section>
    </section>
  )
}
