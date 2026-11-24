// .env 의 VITE_ 값들이 어떤 타입인지 TypeScript에게 알려주는 파일
// (여기에 적어 두면 import.meta.env.VITE_API_BASE_URL 을 쓸 때 자동완성과 오타 검사가 됨)

interface ImportMetaEnv {
  /** 백엔드(FastAPI) 주소. 기본 '/' (화면과 같은 주소, 프록시·Nginx). 예전 방식: http://127.0.0.1:8000 */
  readonly VITE_API_BASE_URL?: string
  /** 'real' = 실제 백엔드, 'mock' = 가짜 데이터 (없으면 real) */
  readonly VITE_API_MODE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
