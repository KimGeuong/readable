import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 프록시 (로그인 L1): 화면 서버가 /api 로 시작하는 요청을 백엔드(FastAPI)에 대신 전달한다.
//   브라우저 입장에서는 화면과 API가 "같은 주소"(http://localhost:5173)가 된다
//   → 로그인 쿠키가 그냥 붙고, CORS가 필요 없다. 배포에서는 Nginx가 같은 일을 한다.
//   이 프록시를 쓰려면 frontend/.env 의 VITE_API_BASE_URL 을 / 로 둔다.
//   changeOrigin 을 켜지 않는다: 브라우저가 보낸 Origin(http://localhost:5173)을 그대로 넘겨야
//   백엔드의 요청 출처 검사를 통과한다.
const apiProxy = {
  '/api': { target: 'http://127.0.0.1:8000' },
}

// Vite 설정 (https://vite.dev/config/)
export default defineConfig({
  plugins: [react()],

  // 개발 서버 (npm run dev)
  server: {
    host: 'localhost', // 내 컴퓨터에서만 접속 가능. 외부에 열지 않음 (--host 사용 금지)
    port: 5173, // 백엔드 허용 주소(CORS_ALLOW_ORIGINS = http://localhost:5173)와 맞춤
    strictPort: true, // 5173이 이미 쓰이고 있으면 다른 포트로 바꾸지 말고 에러 (허용 주소가 어긋나지 않게)
    proxy: apiProxy,
  },

  // 빌드 결과 미리보기 서버 (npm run preview)
  //   ⚠️ 4173은 백엔드 허용 주소에 없어서 로그인·책장 POST는 403. 필요하면 backend/.env 의
  //      CORS_ALLOW_ORIGINS 에 http://localhost:4173 을 더한다 (결정기록 11/24 질문 6)
  preview: {
    host: 'localhost',
    port: 4173,
    strictPort: true,
    proxy: apiProxy,
  },
})
