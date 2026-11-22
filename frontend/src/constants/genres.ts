// 장르 선택지
// 백엔드 추천 규칙(backend/app/recommender.py 의 GENRE_TO_KDC)과 같은 KDC 대분류 10개.
// 화면에는 이름을 보여주고, 백엔드에는 KDC 앞자리 숫자(value)를 보낸다.
//   → 백엔드는 숫자를 받으면 books.kdc 가 그 숫자로 시작하는 책만 추천한다.
// KDC(한국십진분류): 우리나라 도서관이 책을 주제별로 0~9 번호로 나누는 방법

export interface GenreOption {
  /** 백엔드로 보낼 값. '' 이면 장르를 보내지 않음(전체) */
  value: string
  /** 화면에 보일 이름 */
  label: string
}

export const GENRE_OPTIONS: GenreOption[] = [
  { value: '', label: '전체 (장르 상관없음)' },
  { value: '0', label: '총류 (백과사전·컴퓨터 등)' },
  { value: '1', label: '철학 (심리학·윤리 등)' },
  { value: '2', label: '종교' },
  { value: '3', label: '사회과학 (경제·정치·교육 등)' },
  { value: '4', label: '자연과학 (수학·물리·생물 등)' },
  { value: '5', label: '기술과학 (의학·공학·요리 등)' },
  { value: '6', label: '예술 (미술·음악·스포츠 등)' },
  { value: '7', label: '언어' },
  { value: '8', label: '문학 (소설·시·에세이 등)' },
  { value: '9', label: '역사 (역사·지리·전기 등)' },
]

/** '8' → '문학 (소설·시·에세이 등)'. 모르는 값이면 그대로 */
export function genreLabel(value: string | null | undefined): string {
  if (!value) return GENRE_OPTIONS[0].label
  return GENRE_OPTIONS.find((g) => g.value === value)?.label ?? value
}
