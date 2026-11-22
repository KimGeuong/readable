import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Vite 설정 (https://vite.dev/config/)
export default defineConfig({
  plugins: [react()],

  // 개발 서버 (npm run dev)
  server: {
    host: 'localhost', // 내 컴퓨터에서만 접속 가능. 외부에 열지 않음 (--host 사용 금지)
    port: 5173, // 백엔드 CORS 허용 주소(http://localhost:5173)와 맞춤
    strictPort: true, // 5173이 이미 쓰이고 있으면 다른 포트로 바꾸지 말고 에러 (CORS가 어긋나지 않게)
  },

  // 빌드 결과 미리보기 서버 (npm run preview)
  preview: {
    host: 'localhost',
    port: 4173,
    strictPort: true,
  },
})
