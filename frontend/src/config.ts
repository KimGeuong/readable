// 앱 설정을 한곳에 모은 파일
// 화면 코드는 import.meta.env 를 직접 읽지 않고, 여기서 꺼낸 값만 사용한다.

const raw = import.meta.env.VITE_API_BASE_URL

if (!raw) {
  // .env 를 만들지 않았거나 이름을 틀렸을 때 바로 알 수 있게
  throw new Error(
    'VITE_API_BASE_URL 이 설정되지 않았습니다. frontend/.env.example 을 복사해 .env 를 만드세요.',
  )
}

/** 백엔드 주소 (끝의 / 는 제거해서 저장) */
export const API_BASE_URL = raw.replace(/\/+$/, '')
