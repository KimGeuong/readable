// R1: 프로젝트가 잘 만들어졌는지 확인하는 임시 첫 화면
// R2에서 검색 → 결과 → 상세 화면으로 바뀔 예정
import { API_BASE_URL } from './config'

function App() {
  return (
    <main className="container">
      <h1>읽어볼래</h1>
      <p>우리 동네 도서관에 있는 숨은 책을 찾아드려요.</p>
      <p className="muted">
        (R1 확인용) 연결할 백엔드 주소: <code>{API_BASE_URL}</code>
      </p>
    </main>
  )
}

export default App
