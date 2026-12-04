// 화면 1: 검색 (읽고 싶은 책 설명)
// 디자인 v2: 가운데 큰 제목 → 둥근 검색 상자 → 예시 문장 칩 → "이렇게 이용해요" 3단계
// D2 (PM 12/03): 작은 그림 = PM 새 아이콘 SVG, 소개는 한 줄만
// D1 (시안 v12 홈): 작은 책 그림 → "어떤 책을 읽어볼래?" → 한 줄 소개 → 예시 칩(검색 상자 "위"로) → 파란 테두리 검색 상자
// D3 (PM 12/03 "변경되길 원하는 메인 화면"): 예시 칩을 다시 검색 상자 "아래"로 → 아이콘 → 제목 → 소개 → 검색 상자 → 예시 칩
//   입력칸(500자) · 취향 태그 · "취향 선택" · "책 추천받기" · 3단계 안내는 그대로 (시안의 한 줄 입력칸 · 보내기 아이콘은 안 씀)
//
// 바뀌면 안 되는 동작 (작업지시서 2장)
//   - 문장은 최대 500자, 앞뒤 공백 제거, (L6-2: 문장도 취향도 없으면) 버튼 비활성
//   - 결과에서 돌아오면 입력한 문장이 남아 있음 (initial)
// L3 6단계: 장르 드롭다운 삭제 (11/25 회의: 장르는 취향 설문으로 옮김. 서버는 genre 를 계속 받지만 화면은 보내지 않음)
//   (constants/genres.ts 는 지우지 않고 남김, 결정기록 L3 Q9)
// L6-2 (작업지시서 0-1 · 0-2): 설문 페이지 대신 홈 위 취향 모달
//   검색 상자 = [아이콘 + 입력칸] / [적용한 취향 태그] / [왼쪽 "취향 선택"·"취향 수정 (n)" · 오른쪽 "책 추천받기"]
//   "책 추천받기"는 문장(공백 제외 1자 이상) 또는 취향(1개 이상)이 있으면 켜진다
//   요청: 있는 것만 담는다 → { query } / { preferences } / { query, preferences } (추가 질문을 할지는 App 이 정함)
//   3단계에서 "검색어 대신 취향을 골라서 찾기 →" 버튼은 없앴다 (김경 허락분)
// L3.1 (PM 12/04): 입력칸에서 Enter = "책 추천받기"와 같은 제출 · Shift+Enter = 줄바꿈 · 한글 조합 중 Enter 는 무시
//   Ctrl/Alt/Cmd+Enter 는 아무 일도 안 함, 휴대폰 화면 키보드의 Enter 도 제출 (김경 결정 12/04)
//   입력칸 아래 작은 안내 "Enter로 추천받기 · Shift+Enter 줄바꿈" (aria-describedby 로 화면 낭독기도 읽음)
import { useRef, useState, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import { PreferenceTags } from '../components/PreferenceTags.tsx'
import { AI_RECOMMEND_NOTE } from '../constants/notices.ts'
import { countSelected } from '../constants/preferences.ts'
import { EXAMPLE_QUERIES } from '../constants/examples.ts'
import type { PreferenceKey, Preferences, RecommendRequest } from '../types/api.ts'

interface Props {
  /** 결과 화면에서 "다시 검색"으로 돌아왔을 때 이전 입력을 채워 두기 위한 값 (L6-2: 마지막으로 보낸 요청. 문장 없이 보냈으면 빈 칸) */
  initial: RecommendRequest | null
  onSearch: (request: RecommendRequest) => void
  /** L6-2: 적용한 취향 (App 이 들고 있음) */
  preferences: Preferences
  /** L6-2: 태그 × → 그 취향 하나 빼기 */
  onRemovePreference: (key: PreferenceKey, value: string) => void
  /** L6-2: 취향 모달 열기 (opener = 누른 버튼, 모달이 닫히면 여기로 포커스를 돌려줌) */
  onOpenPreferences: (opener: HTMLElement) => void
  /** L6-2: "취향 선택" 버튼 손잡이 (다른 화면에서 모달을 열었을 때 닫히면 여기로 포커스) */
  prefsButtonRef: RefObject<HTMLButtonElement | null>
}

/** "이렇게 이용해요" 3단계 (로그인·내 책장 문구는 넣지 않음, 03은 소장 ≠ 대출 가능이라 "확인하기") */
const STEPS = [
  { no: '01 · DESCRIBE', title: '문장으로 말하기', desc: '읽고 싶은 분위기나 주제를 편하게 한 문장으로 적어요.' },
  { no: '02 · DISCOVER', title: '숨은 책 살펴보기', desc: '인기 목록 밖에 있는, 도서관이 가진 책을 최대 5권 추천해요.' },
  { no: '03 · CHECK', title: '도서관에서 확인하기', desc: '소장 도서관 홈페이지에서 대출 가능 여부를 확인해요.' },
]

export function SearchPage({ initial, onSearch, preferences, onRemovePreference, onOpenPreferences, prefsButtonRef }: Props) {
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
  const preferenceCount = countSelected(preferences)
  // L6-2 (0-1): 문장이나 취향 중 하나라도 있으면 추천받을 수 있다 (서버도 둘 다 없으면 422)
  const canSubmit = trimmed.length > 0 || preferenceCount > 0

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault() // 기본 동작(페이지 새로고침) 막기
    if (!canSubmit) return // 백엔드도 문장 · 취향이 둘 다 없으면 422로 거절하므로 미리 막음
    if (submittedRef.current) return
    submittedRef.current = true
    setSubmitting(true)
    // 있는 것만 담는다: 빈 문장은 보내지 않고(서버 규칙: 보내면 1~500자), 취향 0개면 preferences 칸을 빼서 "문장만"이 된다
    onSearch({
      ...(trimmed ? { query: trimmed } : {}),
      ...(preferenceCount > 0 ? { preferences } : {}),
      top_k: 5,
    })
  }

  /**
   * L3.1: 입력칸에서 Enter → "책 추천받기"를 누른 것과 같은 길로 제출
   *   form.requestSubmit() = 버튼을 누른 것처럼 form 의 submit 을 일으킴 → 위 handleSubmit 이 그대로 불린다 (복사 없음)
   *   빈 입력 · 보내는 중이면 handleSubmit 안의 검사(canSubmit · submittedRef)가 막는다 (버튼이 꺼진 것과 같은 결과)
   */
  function handleQueryKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key !== 'Enter') return
    if (e.shiftKey) return // Shift+Enter → 원래대로 줄바꿈
    if (e.ctrlKey || e.altKey || e.metaKey) return // Ctrl/Alt/Cmd+Enter → 제출하지 않음 (김경 결정 12/04)
    // 한글 조합 중 Enter 는 무시: 조합을 끝내는 Enter 로 제출되면 마지막 글자가 빠지거나 두 번 제출될 수 있다
    //   isComposing = 글자를 조합하는 중이면 true, keyCode 229 = 일부 브라우저(Safari 등)가 조합 중 키에 붙이는 번호
    if (e.nativeEvent.isComposing || e.keyCode === 229) return
    e.preventDefault() // 줄바꿈 막기
    e.currentTarget.form?.requestSubmit()
  }

  /** 태그 × : 하나 빼고 "취향 선택" 버튼으로 포커스 (지운 태그가 사라져 포커스가 길을 잃지 않게) */
  function removePreference(key: PreferenceKey, value: string) {
    onRemovePreference(key, value)
    prefsButtonRef.current?.focus()
  }

  /** 예시 칩: 검색하지 않고 입력칸에 채우기만 한다 (사용자가 고쳐 쓸 수 있게) */
  function fillExample(example: string) {
    setQuery(example)
    queryRef.current?.focus()
  }

  return (
    <section className="home">
      <div className="home-hero">
        {/* D2 (PM 12/03): 제목 위 아이콘 = PM 새 아이콘 SVG 파일. 꾸밈이라 alt="" + 화면 낭독기에서 숨김 */}
        <img className="home-emblem" src="/readable_icon.svg" alt="" aria-hidden="true" width={393} height={266} />
        <h1 className="home-title">어떤 책을 읽어볼래?</h1>
        {/* D2 (PM 12/03): 소개는 이 한 줄만 (두 번째 줄 "책 제목을 몰라도 괜찮아요…"는 뺌) */}
        <p className="home-slogan">잠들어 있던 책에 새로운 독자를 연결하다.</p>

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
                onKeyDown={handleQueryKeyDown}
                aria-describedby="query-hint"
              />
            </div>
            {/* L6-2: 적용한 취향 태그 (없으면 안 그림) */}
            <PreferenceTags preferences={preferences} onRemove={removePreference} />
            <div className="searchbox-tools">
              {/* type="button": 눌러도 검색(제출)하지 않고 모달만 연다. aria-haspopup: 화면 낭독기가 "대화 상자"라고 알려 줌 */}
              <button
                ref={prefsButtonRef}
                type="button"
                className="secondary prefs-open"
                aria-haspopup="dialog"
                onClick={(e) => onOpenPreferences(e.currentTarget)}
              >
                {preferenceCount > 0 ? `취향 수정 (${preferenceCount})` : '취향 선택'}
              </button>
              <button type="submit" className="primary" disabled={!canSubmit || submitting}>
                책 추천받기 <span aria-hidden="true">→</span>
              </button>
            </div>
          </div>
          {/* L3.1: 바뀐 키 동작 안내 (검색 상자 바로 아래 오른쪽, 작은 회색 글씨). 입력칸의 aria-describedby 가 이 줄을 가리킴 */}
          <p id="query-hint" className="searchbox-hint">
            Enter로 추천받기 · Shift+Enter 줄바꿈
          </p>
        </form>

        {/* 예시 문장 칩: type="button" 이라 눌러도 검색(제출)되지 않는다
            D1: 시안처럼 검색 상자 위로 옮겼다가 → D3 (PM 12/03 그림): 다시 검색 상자 "아래"로 (form 밖이라 칩이 제출 버튼 역할을 할 일도 없음) */}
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

      {/* D4 (PM 12/04): AI 추천 안내 (PM 원문 그대로). 자리는 3단계 안내 아래 작은 회색 글씨 (김경 결정 12/04, 검색 상자 · 칩 배치는 그대로) */}
      <p className="ai-note home-ai-note">{AI_RECOMMEND_NOTE}</p>
    </section>
  )
}
