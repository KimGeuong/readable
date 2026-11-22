// 화면(컴포넌트)이 데이터를 받는 유일한 창구
// 화면은 항상 이 파일에서만 import 한다:  import { recommend } from '../api/index.ts'
//
// 지금(R2~R3): 가짜 API(mock.ts)
// R4에서:   아래 줄의 './mock.ts' 를 실제 API 파일(axios 사용)로 바꾸면 끝.
//           함수 이름과 모양, 그리고 실패할 때 ApiError 를 던지는 약속이 같으므로 화면 코드는 고치지 않는다.
export { getBook, getLibraries, recommend } from './mock.ts'
export { ApiError, type ApiErrorKind } from './errors.ts'
